"""Reactivation cadence — automatic 30/60/90/180-day touches for cold leads.

Each touch uses a different ANGLE so the lead doesn't get the same email twice.
Drafts are created as Message rows in 'draft' status. If autopilot's auto_send is on
AND lead crosses the trust thresholds, they're auto-approved + sent. Otherwise they
queue for human approval like any other draft.
"""
import logging
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.agents.message_drafter import MessageDrafter  # reuse existing drafter
from app.models import (
    Lead, LeadStatus, Message, MessageStatus, MessageType, MessageChannel,
)

logger = logging.getLogger(__name__)

# Cadence: days since last message → angle to use
CADENCE = [
    (30, "value_recap", "Send a one-line value-recap email — no ask, just a useful insight specific to their industry."),
    (60, "social_proof", "Share a 1-line case-study quote from a similar company we won. Soft CTA: 'worth a chat?'"),
    (90, "news_trigger", "Reference any recent news/signal about their company you can find. Make it feel current."),
    (180, "polite_breakup", "Polite breakup email: 'closing your file unless you want to chat'. Often gets a response."),
]


class Reactivator:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def run_for_workspace(self, workspace_id: str, cap_per_run: int = 5) -> dict:
        """Scan cold leads and create the next cadence touch."""
        rows = (await self.db.execute(
            select(Lead).where(
                Lead.workspace_id == uuid.UUID(workspace_id),
                Lead.status.in_([
                    LeadStatus.contacted,
                    LeadStatus.researched,
                    LeadStatus.outreach_drafted,
                ]),
            )
        )).scalars().all()

        drafted = 0
        skipped = 0
        for lead in rows:
            if drafted >= cap_per_run:
                break

            # Find last sent message for this lead
            last = (await self.db.execute(
                select(Message)
                .where(
                    Message.lead_id == lead.id,
                    Message.status.in_([
                        MessageStatus.sent, MessageStatus.delivered,
                        MessageStatus.opened, MessageStatus.replied,
                    ]),
                )
                .order_by(Message.sent_at.desc())
                .limit(1)
            )).scalar_one_or_none()
            if not last or not last.sent_at:
                skipped += 1
                continue

            # If they ALREADY replied, this isn't a reactivation candidate
            if last.status == MessageStatus.replied:
                skipped += 1
                continue

            days = (datetime.utcnow() - last.sent_at).days
            angle = _pick_angle(days, lead)
            if angle is None:
                skipped += 1
                continue

            # Have we already queued/sent this exact angle?
            already = (await self.db.execute(
                select(Message).where(
                    Message.lead_id == lead.id,
                    Message.personalization_notes.ilike(f"%reactivation:{angle['key']}%"),
                )
            )).scalar_one_or_none()
            if already:
                skipped += 1
                continue

            await self._draft_touch(workspace_id, lead, angle)
            drafted += 1

        return {"drafted": drafted, "skipped": skipped}

    async def _draft_touch(self, workspace_id: str, lead: Lead, angle: dict):
        """Use the existing message_drafter for tone consistency."""
        try:
            drafter = MessageDrafter()
            body = await drafter.draft_reactivation(
                workspace_id=workspace_id,
                lead=lead,
                angle_instruction=angle["instruction"],
                angle_key=angle["key"],
            )
        except Exception as e:
            logger.warning(f"Reactivation draft via drafter failed for {lead.id}: {e}; using fallback")
            body = _fallback_body(lead, angle)

        msg = Message(
            id=uuid.uuid4(),
            workspace_id=uuid.UUID(workspace_id),
            campaign_id=lead.campaign_id,
            lead_id=lead.id,
            message_type=MessageType.followup_1,
            channel=MessageChannel.email,
            subject=f"Quick follow-up — {lead.company_name or 'your team'}",
            body=body,
            status=MessageStatus.draft,
            personalization_notes=f"reactivation:{angle['key']}",
        )
        self.db.add(msg)
        await self.db.commit()


def _pick_angle(days_since: int, lead: Lead) -> dict | None:
    """Pick the most appropriate cadence step. Don't fire if not yet due."""
    chosen = None
    for required_days, key, instr in CADENCE:
        if days_since >= required_days:
            chosen = {"days": required_days, "key": key, "instruction": instr}
    return chosen


def _fallback_body(lead: Lead, angle: dict) -> str:
    name = (lead.full_name or "there").split()[0]
    base = {
        "value_recap":   f"Hi {name},\n\nQuick thought — most {lead.industry or 'companies'} we work with see their biggest win in the first 30 days from cleaning up one specific workflow. Happy to share the playbook if useful.\n\nNo response needed if not the right time.",
        "social_proof":  f"Hi {name},\n\nWe recently helped a company in {lead.industry or 'your space'} hit similar goals in under a quarter. Thought of you — worth a 15-min chat?\n\nThanks,",
        "news_trigger":  f"Hi {name},\n\nSaw some movement at {lead.company_name or 'your company'} — figured this might be the right moment to revisit. Let me know if a quick call this week makes sense.\n\nThanks,",
        "polite_breakup": f"Hi {name},\n\nI've reached out a few times — I'll close your file unless you'd like to chat. No hard feelings either way. Best of luck for the year ahead.\n\nThanks,",
    }
    return base.get(angle["key"], "Hi — quick follow-up. Let me know if a chat would be useful.\n\nThanks,")
