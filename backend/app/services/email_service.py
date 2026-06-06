"""Gmail integration service."""
import uuid
import logging
import base64
import email
from email.mime.text import MIMEText
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Integration, Message, MessageStatus, Lead, Activity

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",
    # Calendar scopes — needed by app/services/calendar_service.py for the
    # auto-book feature (A2). Existing users must reconnect Gmail to grant.
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.freebusy",
]


class EmailService:
    """Send and receive emails via Gmail API."""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ---------- OAuth ----------

    async def get_oauth_url(self, workspace_id: str) -> str:
        """Generate OAuth URL for Gmail authorization."""
        from google_auth_oauthlib.flow import Flow

        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": [f"{settings.FRONTEND_URL}/settings/gmail/callback"],
                }
            },
            scopes=SCOPES,
        )
        flow.redirect_uri = f"{settings.FRONTEND_URL}/settings/gmail/callback"

        auth_url, _ = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            state=workspace_id,
            prompt="consent",
        )
        return auth_url

    async def handle_callback(self, code: str, workspace_id: str):
        """Exchange OAuth code for tokens and store them."""
        from google_auth_oauthlib.flow import Flow

        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": [f"{settings.FRONTEND_URL}/settings/gmail/callback"],
                }
            },
            scopes=SCOPES,
        )
        flow.redirect_uri = f"{settings.FRONTEND_URL}/settings/gmail/callback"
        flow.fetch_token(code=code)

        credentials = flow.credentials

        result = await self.db.execute(
            select(Integration).where(
                Integration.workspace_id == uuid.UUID(workspace_id),
                Integration.provider == "gmail",
            )
        )
        integration = result.scalar_one_or_none()

        if integration:
            integration.access_token = credentials.token
            integration.refresh_token = credentials.refresh_token
            integration.token_expiry = credentials.expiry
        else:
            integration = Integration(
                id=uuid.uuid4(),
                workspace_id=uuid.UUID(workspace_id),
                provider="gmail",
                access_token=credentials.token,
                refresh_token=credentials.refresh_token,
                token_expiry=credentials.expiry,
                metadata_={},
            )
            self.db.add(integration)

        await self.db.commit()

    async def get_status(self, workspace_id: str) -> dict:
        """Check if Gmail is connected."""
        integration = await self._load_integration(workspace_id)
        return {
            "connected": integration is not None,
            "connected_at": str(integration.connected_at) if integration else None,
        }

    # ---------- Internals ----------

    async def _load_integration(self, workspace_id: str) -> Integration | None:
        result = await self.db.execute(
            select(Integration).where(
                Integration.workspace_id == uuid.UUID(workspace_id),
                Integration.provider == "gmail",
            )
        )
        return result.scalar_one_or_none()

    def _credentials_for(self, integration: Integration):
        from google.oauth2.credentials import Credentials

        return Credentials(
            token=integration.access_token,
            refresh_token=integration.refresh_token,
            client_id=settings.GOOGLE_CLIENT_ID,
            client_secret=settings.GOOGLE_CLIENT_SECRET,
            token_uri="https://oauth2.googleapis.com/token",
            scopes=SCOPES,
        )

    async def _persist_credentials(self, integration: Integration, creds):
        """Write a refreshed access_token / expiry back to the integration row."""
        changed = False
        if creds.token and creds.token != integration.access_token:
            integration.access_token = creds.token
            changed = True
        if creds.expiry and creds.expiry != integration.token_expiry:
            integration.token_expiry = creds.expiry
            changed = True
        if changed:
            await self.db.commit()

    async def _build_service(self, workspace_id: str):
        """Return (gmail_service, integration) with refreshed credentials."""
        from googleapiclient.discovery import build
        from google.auth.transport.requests import Request as GoogleRequest

        integration = await self._load_integration(workspace_id)
        if not integration:
            raise Exception("Gmail not connected")

        creds = self._credentials_for(integration)
        if creds.expired and creds.refresh_token:
            creds.refresh(GoogleRequest())
            await self._persist_credentials(integration, creds)

        service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        return service, integration

    # ---------- Send ----------

    async def send_pending_message(self, message_id: str, workspace_id: str) -> bool:
        """Send an approved message by id. Pulls lead/recipient from the DB."""
        msg_result = await self.db.execute(
            select(Message).where(Message.id == uuid.UUID(message_id))
        )
        message = msg_result.scalar_one_or_none()
        if not message:
            logger.error(f"Message {message_id} not found")
            return False

        lead_result = await self.db.execute(select(Lead).where(Lead.id == message.lead_id))
        lead = lead_result.scalar_one_or_none()
        if not lead or not lead.email:
            logger.warning(f"Skipping send: lead missing or has no email (message {message_id})")
            return False

        # Deliverability + warmup gate — block sends that would hurt the domain.
        try:
            from app.services.deliverability import preflight
            from_domain = (lead.email.split("@")[-1] if lead.email else None)
            # Sender domain is the workspace's own; we lint content + enforce warmup caps.
            pf = await preflight(self.db, workspace_id, message.subject or "", message.body or "")
            if not pf["allowed"]:
                logger.warning(
                    f"Deliverability gate blocked message {message_id}: {pf['blocked_reasons']}"
                )
                # Record a ledger entry so the user sees WHY it didn't send.
                try:
                    from app.services.ledger import log_action
                    await log_action(
                        self.db, workspace_id,
                        agent="deliverability", action_type="send_blocked",
                        target_type="message", target_id=message.id,
                        reasoning="; ".join(pf["blocked_reasons"]),
                        payload={"content_score": pf["content"]["score"],
                                 "warmup": pf["warmup"]},
                        reversible=False,
                    )
                except Exception:
                    pass
                return False
        except Exception as e:
            logger.warning(f"Deliverability preflight errored (allowing send): {e}")

        return await self.send_email(
            to=lead.email,
            subject=message.subject or "",
            body=message.body,
            message_id=str(message.id),
            workspace_id=workspace_id,
        )

    async def send_email(self, to: str, subject: str, body: str,
                         message_id: str, workspace_id: str) -> bool:
        """Send an email via Gmail API. Tags the X-LeadPilot-ID for reply matching."""
        try:
            service, _integration = await self._build_service(workspace_id)

            mime = MIMEText(body)
            mime["to"] = to
            mime["subject"] = subject
            mime["X-LeadPilot-ID"] = message_id

            raw = base64.urlsafe_b64encode(mime.as_bytes()).decode()
            sent = service.users().messages().send(
                userId="me", body={"raw": raw}
            ).execute()

            # Update message status and store Gmail's message id for reply correlation
            msg_result = await self.db.execute(
                select(Message).where(Message.id == uuid.UUID(message_id))
            )
            msg = msg_result.scalar_one_or_none()
            if msg:
                msg.status = MessageStatus.sent
                msg.sent_at = datetime.utcnow()
                # Persist external id via Activity (no extra column needed)
                activity = Activity(
                    id=uuid.uuid4(),
                    campaign_id=msg.campaign_id,
                    lead_id=msg.lead_id,
                    workspace_id=msg.workspace_id,
                    agent_name="email_service",
                    action="email_sent",
                    details={
                        "to": to,
                        "subject": subject,
                        "gmail_id": sent.get("id"),
                        "thread_id": sent.get("threadId"),
                    },
                )
                self.db.add(activity)
                await self.db.commit()

            return True

        except Exception as e:
            logger.exception(f"Failed to send email: {e}")
            return False

    # ---------- Poll replies ----------

    async def poll_replies(self, workspace_id: str) -> int:
        """Poll Gmail INBOX for new messages and route any replies through the classifier.

        Strategy: list unread INBOX messages newer than the cursor (stored in
        Integration.metadata_['reply_cursor']), match each by sender email to a known
        lead in this workspace, find that lead's most recent sent message, and pass the
        reply text to SequenceRunner.handle_reply. Mark each handled Gmail message as
        read so we don't reprocess it.
        """
        try:
            service, integration = await self._build_service(workspace_id)
        except Exception as e:
            logger.warning(f"Skipping reply poll for {workspace_id}: {e}")
            return 0

        meta = integration.metadata_ or {}
        cursor = meta.get("reply_cursor")  # epoch seconds

        query = "is:unread in:inbox"
        if cursor:
            query += f" after:{int(cursor)}"

        try:
            listed = service.users().messages().list(
                userId="me", q=query, maxResults=25
            ).execute()
        except Exception as e:
            logger.exception(f"Gmail list failed: {e}")
            return 0

        ids = [m["id"] for m in listed.get("messages", [])]
        processed = 0
        latest_ts = cursor or 0

        # Defer the import to avoid a circular import at module load time
        from app.agents.sequence_runner import SequenceRunner

        for gmail_id in ids:
            try:
                full = service.users().messages().get(
                    userId="me", id=gmail_id, format="full"
                ).execute()
            except Exception as e:
                logger.warning(f"Gmail get {gmail_id} failed: {e}")
                continue

            headers = {h["name"].lower(): h["value"] for h in
                       full.get("payload", {}).get("headers", [])}
            from_addr = _extract_email_addr(headers.get("from", ""))
            internal_ts = int(full.get("internalDate", "0")) // 1000
            latest_ts = max(latest_ts, internal_ts)

            if not from_addr:
                continue

            # Find a lead in this workspace with that email
            lead_result = await self.db.execute(
                select(Lead).where(
                    Lead.workspace_id == uuid.UUID(workspace_id),
                    Lead.email.ilike(from_addr),
                )
            )
            lead = lead_result.scalar_one_or_none()
            if not lead:
                continue

            # Find their most recent SENT (or later-state) message
            sent_msg_result = await self.db.execute(
                select(Message)
                .where(
                    Message.lead_id == lead.id,
                    Message.status.in_([
                        MessageStatus.sent,
                        MessageStatus.delivered,
                        MessageStatus.opened,
                    ]),
                )
                .order_by(Message.sent_at.desc())
            )
            sent_msg = sent_msg_result.scalars().first()
            if not sent_msg:
                continue

            reply_text = _extract_plaintext(full)

            runner = SequenceRunner()
            try:
                await runner.handle_reply(str(sent_msg.id), reply_text)
                processed += 1
            except Exception as e:
                logger.exception(f"handle_reply failed for {sent_msg.id}: {e}")
                continue

            # Mark Gmail message read so we don't reprocess
            try:
                service.users().messages().modify(
                    userId="me", id=gmail_id, body={"removeLabelIds": ["UNREAD"]}
                ).execute()
            except Exception as e:
                logger.warning(f"Failed to mark {gmail_id} read: {e}")

        # Persist new cursor
        if latest_ts and latest_ts != cursor:
            integration.metadata_ = {**(integration.metadata_ or {}),
                                     "reply_cursor": int(latest_ts)}
            await self.db.commit()

        return processed


def _extract_email_addr(raw: str) -> str:
    """Pull the bare email out of a `Name <addr@x.com>` header value."""
    if not raw:
        return ""
    parsed = email.utils.parseaddr(raw)
    return (parsed[1] or "").lower()


def _extract_plaintext(message: dict) -> str:
    """Best-effort plain-text extraction from a Gmail message payload."""
    payload = message.get("payload", {})

    def walk(part):
        if part.get("mimeType") == "text/plain":
            data = part.get("body", {}).get("data")
            if data:
                try:
                    return base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
                except Exception:
                    return ""
        for sub in part.get("parts", []) or []:
            t = walk(sub)
            if t:
                return t
        return ""

    text = walk(payload)
    if text:
        return text
    return message.get("snippet", "") or ""
