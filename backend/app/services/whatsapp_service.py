"""WhatsApp Cloud API (Meta Graph) channel.

Per-workspace credentials are stored in the Integration row (provider='whatsapp'):
  - access_token  → the system-user / permanent access token
  - metadata_     → {phone_number_id, waba_id, app_secret, default_template, default_lang}

WhatsApp rules we respect (this is why it's "our way", not spray):
  - Business-INITIATED messages (first touch, or >24h since the lead's last inbound)
    MUST use an approved TEMPLATE. Free-form text is only allowed inside the 24-hour
    "customer service window" after the lead messages you.
  - We track the lead's last inbound time to decide template-vs-text automatically.
  - Opt-out ("STOP"/"UNSUBSCRIBE") is honoured and recorded.

Single webhook endpoint serves all workspaces; inbound payloads carry the
phone_number_id, which we use to find the right workspace.
"""
import hashlib
import hmac
import json
import logging
import uuid
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Integration, Lead, Message, MessageStatus, MessageChannel, Activity

logger = logging.getLogger(__name__)

GRAPH = "https://graph.facebook.com"
CS_WINDOW = timedelta(hours=24)  # WhatsApp customer-service window
OPT_OUT_WORDS = {"stop", "unsubscribe", "opt out", "opt-out", "band karo", "mat bhejo"}


class WhatsAppService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ---------- connection ----------

    async def get_integration(self, workspace_id: str) -> Integration | None:
        return (await self.db.execute(
            select(Integration).where(
                Integration.workspace_id == uuid.UUID(workspace_id),
                Integration.provider == "whatsapp",
            )
        )).scalar_one_or_none()

    async def connect(self, workspace_id: str, *, access_token: str, phone_number_id: str,
                      waba_id: str | None = None, app_secret: str | None = None,
                      default_template: str | None = None,
                      default_lang: str = "en") -> dict:
        meta = {
            "phone_number_id": phone_number_id,
            "waba_id": waba_id,
            "app_secret": app_secret,
            "default_template": default_template,
            "default_lang": default_lang,
        }
        integ = await self.get_integration(workspace_id)
        if integ:
            integ.access_token = access_token
            integ.metadata_ = {**(integ.metadata_ or {}), **meta}
        else:
            integ = Integration(
                id=uuid.uuid4(),
                workspace_id=uuid.UUID(workspace_id),
                provider="whatsapp",
                access_token=access_token,
                metadata_=meta,
            )
            self.db.add(integ)
        await self.db.commit()
        return {"connected": True, "phone_number_id": phone_number_id}

    async def get_status(self, workspace_id: str) -> dict:
        integ = await self.get_integration(workspace_id)
        if not integ:
            return {"connected": False}
        m = integ.metadata_ or {}
        return {
            "connected": True,
            "phone_number_id": m.get("phone_number_id"),
            "waba_id": m.get("waba_id"),
            "default_template": m.get("default_template"),
            "default_lang": m.get("default_lang", "en"),
            "has_app_secret": bool(m.get("app_secret")),
        }

    # ---------- sending ----------

    async def send_message_record(self, message_id: str, workspace_id: str) -> bool:
        """Send an approved Message of channel=whatsapp to its lead."""
        msg = (await self.db.execute(
            select(Message).where(Message.id == uuid.UUID(message_id))
        )).scalar_one_or_none()
        if not msg:
            return False
        lead = (await self.db.execute(select(Lead).where(Lead.id == msg.lead_id))).scalar_one_or_none()
        if not lead or not lead.phone:
            logger.warning(f"WhatsApp send skipped: lead missing phone (msg {message_id})")
            return False

        # Opt-out check
        if (lead.raw_data or {}).get("whatsapp_opted_out"):
            logger.info(f"WhatsApp send blocked: lead {lead.id} opted out")
            return False

        within_window = await self._within_cs_window(lead)
        integ = await self.get_integration(workspace_id)
        if not integ:
            logger.warning("WhatsApp not connected")
            return False
        meta = integ.metadata_ or {}

        to = _normalize_phone(lead.phone)
        if within_window:
            ok = await self._post_message(integ, {
                "messaging_product": "whatsapp", "to": to, "type": "text",
                "text": {"body": msg.body},
            })
        else:
            # First touch / outside window → must use an approved template.
            template = meta.get("default_template")
            if not template:
                logger.warning("WhatsApp first-touch needs an approved template; none set.")
                return False
            ok = await self._post_message(integ, {
                "messaging_product": "whatsapp", "to": to, "type": "template",
                "template": {"name": template, "language": {"code": meta.get("default_lang", "en")}},
            })

        if ok:
            msg.status = MessageStatus.sent
            msg.sent_at = datetime.utcnow()
            self.db.add(Activity(
                id=uuid.uuid4(), campaign_id=msg.campaign_id, lead_id=msg.lead_id,
                workspace_id=msg.workspace_id, agent_name="whatsapp_service",
                action="whatsapp_sent",
                details={"to": to, "mode": "text" if within_window else "template"},
            ))
            await self.db.commit()
        return ok

    async def _post_message(self, integ: Integration, payload: dict) -> bool:
        meta = integ.metadata_ or {}
        pnid = meta.get("phone_number_id")
        if not pnid or not integ.access_token:
            return False
        url = f"{GRAPH}/{settings.WHATSAPP_API_VERSION}/{pnid}/messages"
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {integ.access_token}",
                             "Content-Type": "application/json"},
                    json=payload,
                )
            if r.status_code in (200, 201):
                return True
            logger.warning(f"WhatsApp send failed {r.status_code}: {r.text[:300]}")
            return False
        except Exception as e:
            logger.warning(f"WhatsApp send error: {e}")
            return False

    async def _within_cs_window(self, lead: Lead) -> bool:
        last_in = (lead.raw_data or {}).get("whatsapp_last_inbound")
        if not last_in:
            return False
        try:
            dt = datetime.fromisoformat(last_in)
            return (datetime.utcnow() - dt) < CS_WINDOW
        except Exception:
            return False

    # ---------- webhook ----------

    @staticmethod
    def verify_challenge(mode: str, token: str, challenge: str) -> str | None:
        if mode == "subscribe" and token == settings.WHATSAPP_VERIFY_TOKEN:
            return challenge
        return None

    @staticmethod
    def verify_signature(app_secret: str | None, raw_body: bytes, header_sig: str | None) -> bool:
        """X-Hub-Signature-256 check. If no app_secret configured, skip (return True)."""
        if not app_secret:
            return True
        if not header_sig or not header_sig.startswith("sha256="):
            return False
        expected = "sha256=" + hmac.new(
            app_secret.encode(), raw_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, header_sig)

    async def handle_webhook(self, body: dict) -> int:
        """Process inbound messages + statuses. Returns count handled."""
        handled = 0
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                pnid = (value.get("metadata") or {}).get("phone_number_id")
                integ = await self._integration_by_pnid(pnid)
                if not integ:
                    continue
                wid = str(integ.workspace_id)

                for m in value.get("messages", []):
                    await self._handle_inbound_message(wid, m)
                    handled += 1
                for st in value.get("statuses", []):
                    await self._handle_status(wid, st)
        return handled

    async def _integration_by_pnid(self, pnid: str | None) -> Integration | None:
        if not pnid:
            return None
        rows = (await self.db.execute(
            select(Integration).where(Integration.provider == "whatsapp")
        )).scalars().all()
        for r in rows:
            if (r.metadata_ or {}).get("phone_number_id") == pnid:
                return r
        return None

    async def _handle_inbound_message(self, workspace_id: str, m: dict):
        from_phone = m.get("from")
        text = ((m.get("text") or {}).get("body") or "").strip()
        if not from_phone:
            return
        lead = await self._find_lead_by_phone(workspace_id, from_phone)
        if not lead:
            return

        raw = dict(lead.raw_data or {})
        raw["whatsapp_last_inbound"] = datetime.utcnow().isoformat()

        # Opt-out handling
        if text.lower() in OPT_OUT_WORDS:
            raw["whatsapp_opted_out"] = True
            lead.raw_data = raw
            self.db.add(Activity(
                id=uuid.uuid4(), campaign_id=lead.campaign_id, lead_id=lead.id,
                workspace_id=uuid.UUID(workspace_id), agent_name="whatsapp_service",
                action="whatsapp_opt_out", details={"from": from_phone},
            ))
            await self.db.commit()
            return

        lead.raw_data = raw
        # Route into the existing reply pipeline on the lead's most recent WA message
        last_msg = (await self.db.execute(
            select(Message).where(
                Message.lead_id == lead.id,
                Message.channel == MessageChannel.whatsapp,
            ).order_by(Message.sent_at.desc().nullslast())
        )).scalars().first()
        await self.db.commit()

        if last_msg and text:
            try:
                from app.agents.sequence_runner import SequenceRunner
                await SequenceRunner().handle_reply(str(last_msg.id), text)
            except Exception as e:
                logger.warning(f"WA reply routing failed: {e}")

    async def _handle_status(self, workspace_id: str, st: dict):
        # status: sent/delivered/read/failed — best-effort logging only
        self.db.add(Activity(
            id=uuid.uuid4(), workspace_id=uuid.UUID(workspace_id),
            agent_name="whatsapp_service", action=f"whatsapp_{st.get('status','status')}",
            details={"id": st.get("id"), "recipient": st.get("recipient_id")},
        ))
        await self.db.commit()

    async def _find_lead_by_phone(self, workspace_id: str, phone: str) -> Lead | None:
        digits = _digits(phone)[-10:]  # match on last 10 (India numbers)
        rows = (await self.db.execute(
            select(Lead).where(Lead.workspace_id == uuid.UUID(workspace_id), Lead.phone.isnot(None))
        )).scalars().all()
        for l in rows:
            if _digits(l.phone or "")[-10:] == digits:
                return l
        return None


def _digits(s: str) -> str:
    return "".join(c for c in (s or "") if c.isdigit())


def _normalize_phone(phone: str) -> str:
    """E.164-ish for WhatsApp: digits only, default India country code if 10 digits."""
    d = _digits(phone)
    if len(d) == 10:
        d = "91" + d
    return d
