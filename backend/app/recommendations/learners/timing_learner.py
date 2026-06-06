"""Learn WHEN leads are most likely to respond — day-of-week + business-event timing."""
import json
import logging
from collections import Counter
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import workspace_messages

logger = logging.getLogger(__name__)

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class TimingLearner:
    """Find the optimal send windows + business-timing signals."""

    def __init__(self):
        self.client = ClaudeClient()

    async def analyze(self, db: AsyncSession, workspace_id: str) -> dict:
        msgs = await workspace_messages(db, workspace_id, only_with_outcome=True)

        # Compute heuristic stats first
        sent_by_day = Counter()
        replied_by_day = Counter()
        sent_by_hour = Counter()
        replied_by_hour = Counter()

        for m in msgs:
            if not m.sent_at:
                continue
            d = m.sent_at.weekday()
            h = m.sent_at.hour
            sent_by_day[d] += 1
            sent_by_hour[h] += 1
            if m.replied_at:
                replied_by_day[d] += 1
                replied_by_hour[h] += 1

        reply_rate_by_day = {
            WEEKDAY_NAMES[d]: round(replied_by_day[d] / sent_by_day[d], 3)
            for d in range(7) if sent_by_day[d] > 0
        }
        reply_rate_by_hour = {
            f"{h:02d}:00-{h:02d}:59": round(replied_by_hour[h] / sent_by_hour[h], 3)
            for h in sent_by_hour if sent_by_hour[h] > 0
        }

        if not msgs:
            return {
                "best_send_times": {"overall": None, "by_industry": {}},
                "business_timing_signals": [],
                "seasonal_patterns": [],
                "note": "No sent messages yet.",
            }

        system = """You analyse timing data to surface optimal send windows AND business-event
timing signals (funding rounds, new hiring, etc) for sales outreach. Return strict JSON:

{
  "best_send_times": {
    "overall": {"day": "...", "time": "HH:MM-HH:MM"},
    "by_industry": {"industry": {"day": "...", "time": "..."}}
  },
  "business_timing_signals": [
    {"signal": "...", "impact": "...", "recommendation": "..."}
  ],
  "seasonal_patterns": [
    {"pattern": "...", "impact": "...", "recommendation": "..."}
  ]
}

Use IST timezone. Be specific. If data is too thin, return empty arrays rather than guessing."""

        user_message = json.dumps({
            "sent_by_weekday": {WEEKDAY_NAMES[d]: sent_by_day[d] for d in range(7)},
            "replies_by_weekday": {WEEKDAY_NAMES[d]: replied_by_day[d] for d in range(7)},
            "reply_rate_by_weekday": reply_rate_by_day,
            "reply_rate_by_hour": reply_rate_by_hour,
            "total_sent": sum(sent_by_day.values()),
            "total_replies": sum(replied_by_day.values()),
            "today": datetime.utcnow().isoformat(),
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=user_message, max_tokens=1500,
            )
            return self.client.extract_json(text)
        except Exception as e:
            logger.exception(f"Timing analysis failed: {e}")
            return {
                "best_send_times": {"overall": None, "by_industry": {}},
                "business_timing_signals": [],
                "seasonal_patterns": [],
                "error": str(e),
            }
