"""Self-improvement agent — every Monday at 8 AM IST, looks at the past week and
writes "What I learned about you this week".

Inputs:
- Recommendation acceptance rate this week vs. previous week
- Reply rate this week vs previous
- Top sources of leads that converted
- Common reasons for rejected recommendations
- ICP confidence trend

Output: a digest stored as an Activity row (action='self_improvement_report') so the
existing learning-notes UI on /recommendations can pick it up as a top chip.
"""
import json
import logging
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import (
    Activity, FeedbackEvent, Message, MessageStatus, Recommendation,
    UserLearningProfile,
)

logger = logging.getLogger(__name__)


class SelfCritic:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def reflect(self, workspace_id: str) -> dict:
        ws_uuid = uuid.UUID(workspace_id)
        now = datetime.utcnow()
        week_start = now - timedelta(days=7)
        prev_week_start = now - timedelta(days=14)

        # This week vs last week
        cur = await self._stats(ws_uuid, week_start, now)
        prev = await self._stats(ws_uuid, prev_week_start, week_start)

        profile = (await self.db.execute(
            select(UserLearningProfile).where(UserLearningProfile.workspace_id == ws_uuid)
        )).scalar_one_or_none()

        system = """You are LeadPilot's self-improvement agent. Write a CONCISE weekly digest
that reads like a sharp colleague who watched the salesperson all week.

Return STRICT JSON:
{
  "headline": "one sentence summary of the week",
  "what_i_learned_about_you": [
    "1-2 sentence observations. examples: 'You replied 3x faster to Pune leads than Bangalore — should we narrow your geo?', 'Your highest-converting industry shifted from IT to logistics this week.'"
  ],
  "what_im_changing": [
    "what the system itself will adjust based on this week's data. examples: 'Lowering the recommendation threshold for IndiaMART-sourced leads.', 'Adding 'just hired sales VP' as a stronger signal because 2 of 3 conversions had it.'"
  ],
  "your_top_3_moves_next_week": [
    "specific, prioritised actions"
  ],
  "score_delta": "+5 / -3 etc",
  "tone": "celebratory | encouraging | candid | concerned"
}

Be specific. Reference real numbers from the stats. If the data is too thin, say so honestly."""

        payload = json.dumps({
            "current_week": cur,
            "previous_week": prev,
            "icp_confidence": profile.icp_confidence if profile else None,
            "workspace_score": profile.score if profile else None,
            "today": now.isoformat(),
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=payload, max_tokens=1500,
            )
            digest = self.client.extract_json(text)
            if not isinstance(digest, dict):
                raise ValueError("non-object digest")
        except Exception as e:
            logger.exception(f"Self-critic failed for {workspace_id}: {e}")
            digest = self._fallback(cur, prev)

        # Store as an Activity row so the existing learning-notes chip surfaces it
        self.db.add(Activity(
            id=uuid.uuid4(),
            workspace_id=ws_uuid,
            agent_name="learning_brain",
            action="self_improvement_report",
            details={
                "digest": digest,
                "stats_current": cur,
                "stats_previous": prev,
            },
        ))
        await self.db.commit()
        return digest

    async def _stats(self, ws_uuid, start, end) -> dict:
        total_recs = (await self.db.execute(
            select(func.count(Recommendation.id)).where(
                Recommendation.workspace_id == ws_uuid,
                Recommendation.created_at >= start,
                Recommendation.created_at < end,
            )
        )).scalar() or 0
        accepted = (await self.db.execute(
            select(func.count(Recommendation.id)).where(
                Recommendation.workspace_id == ws_uuid,
                Recommendation.status == "accepted",
                Recommendation.created_at >= start,
                Recommendation.created_at < end,
            )
        )).scalar() or 0
        rejected = (await self.db.execute(
            select(func.count(Recommendation.id)).where(
                Recommendation.workspace_id == ws_uuid,
                Recommendation.status == "rejected",
                Recommendation.created_at >= start,
                Recommendation.created_at < end,
            )
        )).scalar() or 0
        sent = (await self.db.execute(
            select(func.count(Message.id)).where(
                Message.workspace_id == ws_uuid,
                Message.sent_at >= start,
                Message.sent_at < end,
            )
        )).scalar() or 0
        replied = (await self.db.execute(
            select(func.count(Message.id)).where(
                Message.workspace_id == ws_uuid,
                Message.replied_at >= start,
                Message.replied_at < end,
            )
        )).scalar() or 0
        feedback_count = (await self.db.execute(
            select(func.count(FeedbackEvent.id)).where(
                FeedbackEvent.workspace_id == ws_uuid,
                FeedbackEvent.created_at >= start,
                FeedbackEvent.created_at < end,
            )
        )).scalar() or 0
        return {
            "recommendations_total": total_recs,
            "recommendations_accepted": accepted,
            "recommendations_rejected": rejected,
            "acceptance_rate": round(100 * accepted / total_recs) if total_recs else 0,
            "messages_sent": sent,
            "messages_replied": replied,
            "reply_rate": round(100 * replied / sent) if sent else 0,
            "feedback_events": feedback_count,
        }

    def _fallback(self, cur: dict, prev: dict) -> dict:
        delta_reply = (cur["reply_rate"] or 0) - (prev["reply_rate"] or 0)
        delta_accept = (cur["acceptance_rate"] or 0) - (prev["acceptance_rate"] or 0)
        return {
            "headline": (
                f"This week: {cur['messages_replied']}/{cur['messages_sent']} replies "
                f"({cur['reply_rate']}%); acceptance {cur['acceptance_rate']}%."
            ),
            "what_i_learned_about_you": [
                f"Reply rate moved {delta_reply:+}pp vs last week.",
                f"Recommendation acceptance moved {delta_accept:+}pp.",
            ],
            "what_im_changing": ["Holding adjustments — not enough new signal this week."],
            "your_top_3_moves_next_week": [
                "Review pending recommendations on Monday morning.",
                "Approve or reject 5+ recommendations to feed the learner.",
                "Run a campaign refresh if you've added new signals.",
            ],
            "score_delta": f"{delta_accept:+}",
            "tone": "encouraging" if delta_reply >= 0 else "concerned",
        }
