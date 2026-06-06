"""Autopilot orchestrator — reads trust config and quietly takes actions on
the user's behalf above safety thresholds.

Runs as a scheduler task. Two responsibilities right now:

1. Auto-approve draft messages for leads that clear ICP + workspace-score gates.
   The existing sequence runner picks up `approved` messages and actually sends.

2. Auto-reply to inbound positive replies. When the reply classifier stamped a
   message with classification=interested and ai_suggested_reply=...  but the user
   hasn't replied, we create a new outgoing Message in `approved` state with that
   draft — so sequence_runner will send it.

Everything is gated by app.services.trust. Never act outside the trust config.
"""
import logging
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Lead, MeetingRequest, MeetingStatus, Message, MessageChannel,
    MessageStatus, MessageType, ReplyClassification, UserLearningProfile,
)
from app.services.trust import (
    get_trust_config, should_auto_send, should_auto_reply, should_auto_book,
)
from app.services.calendar_service import CalendarService

logger = logging.getLogger(__name__)


class Autopilot:
    """One-shot autopilot pass for a workspace."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def run(self, workspace_id: str) -> dict:
        cfg = await get_trust_config(self.db, workspace_id)
        if not cfg.get("enabled"):
            return {"enabled": False}

        profile = (await self.db.execute(
            select(UserLearningProfile).where(
                UserLearningProfile.workspace_id == uuid.UUID(workspace_id)
            )
        )).scalar_one_or_none()
        workspace_score = profile.score if profile else None

        auto_sent = await self._auto_approve_drafts(workspace_id, cfg, workspace_score)
        auto_replied = await self._auto_reply_to_positives(workspace_id, cfg)

        return {
            "enabled": True,
            "auto_approved": auto_sent,
            "auto_replied": auto_replied,
        }

    # ---------- auto-approve drafts ----------

    async def _auto_approve_drafts(self, workspace_id: str, cfg: dict,
                                   workspace_score: float | None) -> int:
        if not cfg.get("auto_send"):
            return 0

        ws_uuid = uuid.UUID(workspace_id)
        drafts = (await self.db.execute(
            select(Message).where(
                Message.workspace_id == ws_uuid,
                Message.status == MessageStatus.draft,
            ).limit(50)
        )).scalars().all()

        promoted = 0
        for msg in drafts:
            lead = (await self.db.execute(
                select(Lead).where(Lead.id == msg.lead_id)
            )).scalar_one_or_none()
            if not lead:
                continue
            if not should_auto_send(cfg, lead.icp_score, workspace_score):
                continue
            msg.status = MessageStatus.approved
            promoted += 1
            logger.info(
                f"Autopilot approved draft {msg.id} "
                f"(lead {lead.id} icp={lead.icp_score} ws_score={workspace_score})"
            )
            from app.services.ledger import log_action
            await log_action(
                self.db, workspace_id,
                agent="autopilot", action_type="auto_approved_message",
                target_type="message", target_id=msg.id,
                reasoning=(
                    f"Auto-approved for {lead.company_name or 'lead'}: ICP score "
                    f"{lead.icp_score} ≥ {cfg.get('auto_send_min_icp_score')}, "
                    f"workspace score {workspace_score} ≥ {cfg.get('auto_send_min_workspace_score')}."
                ),
                payload={"lead_id": str(lead.id), "icp_score": lead.icp_score},
                reversible=True,
            )
        if promoted:
            await self.db.commit()
        return promoted

    # ---------- auto-reply to positives ----------

    async def _auto_reply_to_positives(self, workspace_id: str, cfg: dict) -> int:
        ws_uuid = uuid.UUID(workspace_id)

        # Find meeting requests with an ai_suggested_reply that haven't been responded to yet.
        # We use MeetingStatus.pending as "user hasn't acted yet".
        candidates = (await self.db.execute(
            select(MeetingRequest).where(
                MeetingRequest.workspace_id == ws_uuid,
                MeetingRequest.status == MeetingStatus.pending,
                MeetingRequest.ai_suggested_reply.isnot(None),
            ).limit(20)
        )).scalars().all()

        sent = 0
        for meeting in candidates:
            # Skip if we already auto-replied (avoid double-fires)
            already = (await self.db.execute(
                select(Message).where(
                    Message.lead_id == meeting.lead_id,
                    Message.message_type == MessageType.reply,
                    Message.personalization_notes.ilike("%autopilot:auto_reply%"),
                )
            )).scalar_one_or_none()
            if already:
                continue

            # Find the originating reply message to get its classification
            origin = (await self.db.execute(
                select(Message).where(
                    Message.lead_id == meeting.lead_id,
                    Message.reply_classification == ReplyClassification.interested,
                ).order_by(Message.replied_at.desc()).limit(1)
            )).scalar_one_or_none()
            if not origin:
                continue
            category = "positive"
            if not should_auto_reply(cfg, category):
                continue

            body = meeting.ai_suggested_reply
            # If auto-book is also on, append concrete time options
            if should_auto_book(cfg):
                try:
                    slots = await CalendarService(self.db).propose_slots(workspace_id, count=3)
                    if slots:
                        body += "\n\nA few times that work for me (IST):\n"
                        for s in slots:
                            body += f" • {s['ist_label']}\n"
                        body += "\nLet me know which works — or share a few times that suit you."
                except Exception as e:
                    logger.warning(f"Could not append calendar slots: {e}")

            reply = Message(
                id=uuid.uuid4(),
                workspace_id=ws_uuid,
                campaign_id=origin.campaign_id,
                lead_id=meeting.lead_id,
                message_type=MessageType.reply,
                channel=MessageChannel.email,
                subject=(origin.subject or "Re: our conversation"),
                body=body,
                status=MessageStatus.approved,
                personalization_notes="autopilot:auto_reply:positive",
            )
            self.db.add(reply)
            await self.db.flush()  # get reply.id for the ledger
            meeting.status = MeetingStatus.response_sent
            sent += 1
            logger.info(f"Autopilot queued auto-reply to lead {meeting.lead_id}")
            from app.services.ledger import log_action
            await log_action(
                self.db, workspace_id,
                agent="autopilot", action_type="auto_reply",
                target_type="message", target_id=reply.id,
                reasoning=(
                    "Lead replied positively (classified 'interested'). Queued an AI-drafted "
                    "response" + (" with proposed meeting times" if should_auto_book(cfg) else "")
                    + " for sending."
                ),
                payload={"lead_id": str(meeting.lead_id), "meeting_id": str(meeting.id)},
                reversible=True,
            )
        if sent:
            await self.db.commit()
        return sent
