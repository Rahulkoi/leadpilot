"""Comeback — old, cold leads showing new signs of life."""
import json
import logging
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import Lead, LeadStatus, Message, MessageStatus
from app.recommendations._data import _lead_snapshot

logger = logging.getLogger(__name__)


class ComebackRecommender:
    """Re-engage dormant leads that just showed renewed activity."""

    DORMANT_DAYS = 60

    def __init__(self):
        self.client = ClaudeClient()

    async def recommend(self, db: AsyncSession, workspace_id: str, limit: int = 10) -> list[dict]:
        cutoff = datetime.utcnow() - timedelta(days=self.DORMANT_DAYS)

        # Old leads that did NOT result in a meeting
        q = select(Lead).where(
            Lead.workspace_id == uuid.UUID(workspace_id),
            Lead.created_at < cutoff,
            Lead.status.notin_([LeadStatus.meeting_booked]),
        )
        leads = list((await db.execute(q)).scalars().all())
        if not leads:
            return []

        # Match to last outbound for context
        ranked = []
        for lead in leads:
            mq = select(Message).where(
                Message.lead_id == lead.id,
                Message.status.in_([MessageStatus.sent, MessageStatus.delivered, MessageStatus.opened]),
            ).order_by(Message.sent_at.desc())
            last_msg = (await db.execute(mq)).scalars().first()
            if not last_msg or not last_msg.sent_at:
                continue
            days_since = (datetime.utcnow() - last_msg.sent_at).days
            if days_since < self.DORMANT_DAYS:
                continue
            ranked.append((lead, last_msg, days_since))

        ranked.sort(key=lambda x: -x[2])
        ranked = ranked[: limit * 2]  # search for signals on more than we'll return

        if not ranked:
            return []

        # Ask the model to search the web for fresh signals on each dormant lead
        system = """For each dormant lead, search the web for ANY new activity in the last 30 days
(funding, hiring, exec moves, product launches, news mentions). If you find a credible signal,
recommend re-engagement. If not, OMIT that lead.

Return strict JSON list:
[
  {
    "lead_id": "<the id we gave you>",
    "new_signal": "...",
    "signal_date": "ISO date if known",
    "re_engagement_angle": "...",
    "suggested_message": "3-4 sentence message that acknowledges history + new signal",
    "do_not_mention": "things to avoid (don't say 'just following up')"
  }
]
"""

        payload = []
        for lead, last_msg, days_since in ranked:
            snap = _lead_snapshot(lead)
            snap["days_since_last_contact"] = days_since
            snap["original_outcome"] = (lead.status.value if lead.status else "no_reply")
            snap["last_subject"] = last_msg.subject
            payload.append(snap)

        try:
            text = await self.client.complete_with_search(
                system=system,
                user_message=json.dumps({"dormant_leads": payload, "limit": limit}, default=str),
                max_tokens=4000,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("comebacks") or data.get("candidates") or []
        except Exception as e:
            logger.exception(f"Comeback search failed: {e}")
            return []

        # Stitch lead context back
        by_id = {str(l.id): (l, dsl) for l, _m, dsl in ranked}
        out = []
        for r in (data if isinstance(data, list) else [])[:limit]:
            lead_id = r.get("lead_id")
            if lead_id not in by_id:
                continue
            lead, days_since = by_id[lead_id]
            out.append({
                **r,
                "lead": _lead_snapshot(lead),
                "days_since_last_contact": days_since,
            })
        return out
