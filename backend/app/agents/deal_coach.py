"""Deal coach — for each active lead, suggest the next concrete move.

Looks at: lead status, days since last activity/message, similar past wins,
the user's message-pattern preferences, and the lead's signals. Returns a
ranked list of actionable nudges with a draft message for the top one.
"""
import json
import logging
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import (
    Activity, Lead, LeadStatus, Message, MessageStatus, UserLearningProfile,
)

logger = logging.getLogger(__name__)


class DealCoach:
    """Per-lead 'what should I do next' agent."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def coach(self, workspace_id: str, lead_id: str) -> dict:
        lead = (await self.db.execute(
            select(Lead).where(Lead.id == uuid.UUID(lead_id))
        )).scalar_one_or_none()
        if not lead:
            return {"error": "lead_not_found"}

        # Pull the last message + last activity for context
        last_msg = (await self.db.execute(
            select(Message)
            .where(Message.lead_id == lead.id)
            .order_by(Message.created_at.desc())
            .limit(1)
        )).scalar_one_or_none()

        last_act = (await self.db.execute(
            select(Activity)
            .where(Activity.lead_id == lead.id)
            .order_by(Activity.created_at.desc())
            .limit(1)
        )).scalar_one_or_none()

        # Learned message preferences for this workspace
        profile = (await self.db.execute(
            select(UserLearningProfile).where(
                UserLearningProfile.workspace_id == uuid.UUID(workspace_id)
            )
        )).scalar_one_or_none()
        msg_prefs = (profile.message_preferences if profile else {}) or {}

        # Find 3 similar past wins so the coach can cite "you closed X in similar shape"
        similar = await self._find_similar_wins(workspace_id, lead, limit=3)

        days_since_msg = _days_since(last_msg.sent_at if last_msg else last_msg.created_at if last_msg else None)
        days_since_act = _days_since(last_act.created_at if last_act else None)

        system = """You are a tactical sales coach. Given one lead and their context, output
the single most useful next move plus 2 alternates. Return STRICT JSON:

{
  "primary_move": {
    "action": "one of: send_followup | reach_via_linkedin | call_phone | wait | escalate_to_referral | send_case_study | go_dark",
    "headline": "punchy 6-10 word title for the move",
    "rationale": "1-2 sentence WHY this is the right move now",
    "urgency": "today | this_week | this_month",
    "draft_message": "if action involves outreach, a ready-to-send 4-6 sentence message. Otherwise null."
  },
  "alternates": [
    {"action": "...", "headline": "...", "rationale": "..."}
  ],
  "risk": "what could go wrong with the primary move, in one short sentence",
  "skip_if": "condition under which the user should skip this entirely"
}

Be SPECIFIC. Reference the lead's name, company, status, and any similar wins in your rationale.
Calibrate urgency to days-since-last-touch — long gaps = lower urgency.
If the lead is hot (replied, meeting_booked), the primary move is to advance the deal, not re-engage.
If the lead is cold (no reply > 14 days), consider a comeback angle or going dark gracefully."""

        payload = json.dumps({
            "lead": {
                "name": lead.full_name,
                "title": lead.title,
                "company": lead.company_name,
                "industry": lead.industry,
                "city": lead.location,
                "status": lead.status.value if lead.status else None,
                "icp_score": lead.icp_score,
                "signals": lead.signals or [],
            },
            "last_message": {
                "type": last_msg.message_type.value if (last_msg and last_msg.message_type) else None,
                "status": last_msg.status.value if (last_msg and last_msg.status) else None,
                "days_since_sent": days_since_msg,
                "body_preview": (last_msg.body[:300] if last_msg and last_msg.body else None),
                "reply_classification": last_msg.reply_classification.value if (last_msg and last_msg.reply_classification) else None,
                "reply_preview": (last_msg.reply_text[:300] if last_msg and last_msg.reply_text else None),
            } if last_msg else None,
            "days_since_any_activity": days_since_act,
            "message_preferences_we_learned": msg_prefs,
            "similar_won_deals": similar,
            "today": datetime.utcnow().isoformat(),
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=payload, max_tokens=1500,
            )
            data = self.client.extract_json(text)
            if not isinstance(data, dict):
                raise ValueError("non-object coach response")
            data["lead_id"] = str(lead.id)
            data["generated_at"] = datetime.utcnow().isoformat()
            return data
        except Exception as e:
            logger.exception(f"Deal coach failed for {lead_id}: {e}")
            return self._fallback(lead, days_since_msg)

    async def _find_similar_wins(self, workspace_id: str, lead: Lead, limit: int = 3) -> list[dict]:
        rows = (await self.db.execute(
            select(Lead).where(
                Lead.workspace_id == uuid.UUID(workspace_id),
                Lead.id != lead.id,
                Lead.status == LeadStatus.meeting_booked,
            )
        )).scalars().all()
        scored = []
        for p in rows:
            score = 0
            if p.industry and lead.industry and p.industry.lower() == lead.industry.lower():
                score += 3
            if p.location and lead.location and p.location.split(",")[0].lower() == lead.location.split(",")[0].lower():
                score += 2
            if (p.icp_score or 0) and (lead.icp_score or 0):
                diff = abs(p.icp_score - lead.icp_score)
                if diff <= 15:
                    score += 2
            scored.append((p, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        return [
            {"company": p.company_name, "industry": p.industry, "city": p.location, "icp_score": p.icp_score}
            for p, s in scored[:limit] if s > 0
        ]

    def _fallback(self, lead: Lead, days_since_msg: int | None) -> dict:
        status = lead.status.value if lead.status else "unknown"
        if status in ("found", "researched", "scored", "outreach_drafted", "approved"):
            return {
                "primary_move": {
                    "action": "send_followup",
                    "headline": "Send the first outreach",
                    "rationale": f"{lead.full_name} has been in your pipeline without contact. Reach out today.",
                    "urgency": "today",
                    "draft_message": None,
                },
                "alternates": [],
                "risk": "Low — first-touch outreach has low downside.",
                "skip_if": "You don't have a verified email or contact channel yet.",
                "lead_id": str(lead.id),
            }
        if status == "contacted" and (days_since_msg or 0) >= 5:
            return {
                "primary_move": {
                    "action": "send_followup",
                    "headline": "Follow up — it's been a week",
                    "rationale": f"Sent {days_since_msg}d ago, no reply. A short follow-up doubles reply rates.",
                    "urgency": "this_week",
                    "draft_message": None,
                },
                "alternates": [{"action": "reach_via_linkedin", "headline": "Try LinkedIn instead", "rationale": "Some industries respond better to LinkedIn."}],
                "risk": "Looking pushy if you've already followed up.",
                "skip_if": "You've already followed up twice with no response.",
                "lead_id": str(lead.id),
            }
        return {
            "primary_move": {
                "action": "wait",
                "headline": "Hold and let the lead breathe",
                "rationale": "No clear next move — wait for a signal or new event.",
                "urgency": "this_month",
                "draft_message": None,
            },
            "alternates": [],
            "risk": "Lead goes cold. Set a 30-day reminder to revisit.",
            "skip_if": "A new signal appears (funding, hiring, news).",
            "lead_id": str(lead.id),
        }


def _days_since(dt: datetime | None) -> int | None:
    if dt is None:
        return None
    return (datetime.utcnow() - dt).days
