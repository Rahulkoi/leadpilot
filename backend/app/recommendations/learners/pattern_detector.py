"""Surface non-obvious, statistically meaningful patterns in the user's data."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import workspace_summary, truncate_list

logger = logging.getLogger(__name__)


class PatternDetector:
    """Find patterns the user can't see — timing, audience, messaging, source, signal, geography."""

    MIN_DATA_POINTS = 10

    def __init__(self):
        self.client = ClaudeClient()

    async def detect(self, db: AsyncSession, workspace_id: str) -> list[dict]:
        summary = await workspace_summary(db, workspace_id)

        if summary["total_leads"] < self.MIN_DATA_POINTS:
            return []

        system = """You are a sales analytics expert. Find non-obvious patterns in this user's
data that they probably don't know about.

Patterns must be:
1. STATISTICALLY MEANINGFUL — not one data point
2. ACTIONABLE — user can do something with it
3. SURPRISING — they probably don't know it
4. SPECIFIC — numbers, not "target bigger companies"

Return strict JSON array. Find at least 5 (or fewer if data is genuinely too thin):
[
  {
    "pattern": "clear description",
    "evidence": "numbers behind it",
    "sample_size": int,
    "confidence": "high" | "medium" | "low",
    "impact": "what happens if user acts on this",
    "recommendation": "specific action",
    "category": "timing" | "audience" | "messaging" | "source" | "signal" | "geographic"
  }
]"""

        user_message = json.dumps({
            "leads": truncate_list(summary["leads"], 80),
            "messages": truncate_list(summary["messages"], 80),
            "total_leads": summary["total_leads"],
            "total_messages": summary["total_messages"],
            "meeting_count": summary["meeting_count"],
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=user_message, max_tokens=3000,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("patterns", [])
            return data if isinstance(data, list) else []
        except Exception as e:
            logger.exception(f"Pattern detection failed: {e}")
            return []
