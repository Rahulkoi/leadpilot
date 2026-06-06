"""Sequence runner — manages multi-step outreach sequences."""
import uuid
import logging
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import settings
from app.models import (
    Campaign, CampaignStatus, Lead, LeadStatus,
    Message, MessageStatus, MessageType, ReplyClassification, Activity,
    MeetingRequest, MeetingStatus,
)
from app.agents.reply_classifier import ReplyClassifier

logger = logging.getLogger(__name__)

SEQUENCE_TIMING = {
    "followup_1": 5,   # days after opener
    "followup_2": 10,  # days after opener
    "followup_3": 15,  # days after opener (breakup)
}


class SequenceRunner:
    """Manages multi-step outreach sequences with timing."""

    def __init__(self):
        self.engine = create_async_engine(settings.async_database_url, pool_size=5)
        self.session_factory = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)

    async def check_and_advance_sequences(self):
        """Check all active campaigns and advance sequences as needed."""
        async with self.session_factory() as db:
            # Find active campaigns
            result = await db.execute(
                select(Campaign).where(Campaign.status == CampaignStatus.active)
            )
            campaigns = result.scalars().all()

            for campaign in campaigns:
                await self._process_campaign_sequences(db, campaign)

    async def _process_campaign_sequences(self, db: AsyncSession, campaign: Campaign):
        """Process sequences for a single campaign — actually sends due messages."""
        from app.services.email_service import EmailService
        email_service = EmailService(db)
        workspace_id = str(campaign.workspace_id)

        # Send approved openers immediately
        result = await db.execute(
            select(Message).where(
                Message.campaign_id == campaign.id,
                Message.status == MessageStatus.approved,
                Message.message_type == MessageType.opener,
            )
        )
        for msg in result.scalars().all():
            ok = await email_service.send_pending_message(str(msg.id), workspace_id)
            if ok:
                # Move lead forward
                lead_result = await db.execute(select(Lead).where(Lead.id == msg.lead_id))
                lead = lead_result.scalar_one_or_none()
                if lead and lead.status not in (LeadStatus.replied, LeadStatus.meeting_booked):
                    lead.status = LeadStatus.contacted
                    await db.commit()

        # Send followups whose delay has elapsed and whose lead hasn't replied
        for fu_type, delay_days in SEQUENCE_TIMING.items():
            result = await db.execute(
                select(Message).where(
                    Message.campaign_id == campaign.id,
                    Message.message_type == fu_type,
                    Message.status == MessageStatus.approved,
                )
            )
            for fu_msg in result.scalars().all():
                opener_result = await db.execute(
                    select(Message).where(
                        Message.lead_id == fu_msg.lead_id,
                        Message.message_type == MessageType.opener,
                        Message.status.in_([
                            MessageStatus.sent, MessageStatus.delivered, MessageStatus.opened,
                        ]),
                    )
                )
                opener = opener_result.scalar_one_or_none()
                if not opener or not opener.sent_at:
                    continue

                days_since = (datetime.utcnow() - opener.sent_at).days
                if days_since < delay_days:
                    continue

                lead_result = await db.execute(select(Lead).where(Lead.id == fu_msg.lead_id))
                lead = lead_result.scalar_one_or_none()
                if not lead or lead.status in (LeadStatus.replied, LeadStatus.meeting_booked):
                    continue

                await email_service.send_pending_message(str(fu_msg.id), workspace_id)

    async def handle_reply(self, message_id: str, reply_text: str):
        """Handle an incoming reply to a sent message."""
        async with self.session_factory() as db:
            result = await db.execute(
                select(Message).where(Message.id == uuid.UUID(message_id))
            )
            message = result.scalar_one_or_none()
            if not message:
                logger.error(f"Message {message_id} not found")
                return

            # Update message
            message.status = MessageStatus.replied
            message.replied_at = datetime.utcnow()
            message.reply_text = reply_text

            # Get lead
            lead_result = await db.execute(
                select(Lead).where(Lead.id == message.lead_id)
            )
            lead = lead_result.scalar_one_or_none()
            if not lead:
                await db.commit()
                return

            lead.status = LeadStatus.replied

            # Classify reply
            classifier = ReplyClassifier()
            classification = await classifier.classify(
                original_message=message.body,
                reply_text=reply_text,
                lead_context={
                    "full_name": lead.full_name,
                    "title": lead.title,
                    "company_name": lead.company_name,
                },
            )

            classification_value = classification.get("classification", "").lower()
            try:
                message.reply_classification = ReplyClassification(classification_value)
            except ValueError:
                message.reply_classification = None

            # Log activity
            activity = Activity(
                id=uuid.uuid4(),
                campaign_id=message.campaign_id,
                lead_id=lead.id,
                workspace_id=message.workspace_id,
                agent_name="reply_classifier",
                action="reply_classified",
                details={
                    "classification": classification_value,
                    "summary": classification.get("summary"),
                    "sentiment": classification.get("sentiment"),
                },
            )
            db.add(activity)

            # Handle interested replies
            if classification_value == "interested":
                lead.status = LeadStatus.meeting_booked
                meeting = MeetingRequest(
                    id=uuid.uuid4(),
                    lead_id=lead.id,
                    campaign_id=message.campaign_id,
                    workspace_id=message.workspace_id,
                    status=MeetingStatus.pending,
                    ai_suggested_reply=classification.get("draft_response"),
                    notes=classification.get("summary"),
                )
                db.add(meeting)

            await db.commit()
            logger.info(f"Reply handled for lead {lead.full_name}: {classification_value}")

            # Feedback loop for learning
            try:
                from app.recommendations.feedback_loop import FeedbackLoop
                event = "message_replied"
                if classification_value == "interested":
                    event = "meeting_booked"
                elif classification_value == "unsubscribe":
                    event = "message_unsubscribed"
                await FeedbackLoop(db).record_implicit(
                    str(message.workspace_id), event,
                    lead_id=str(lead.id),
                    meta={"classification": classification_value},
                )
            except Exception:
                logger.exception("Feedback record failed in handle_reply (non-fatal)")
