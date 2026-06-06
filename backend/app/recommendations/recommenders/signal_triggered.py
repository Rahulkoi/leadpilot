"""Signal-triggered — 'this just happened, act NOW' with a ticking clock."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient

logger = logging.getLogger(__name__)


class SignalTriggeredRecommender:
    """Watch for time-sensitive signals in the user's target market."""

    def __init__(self):
        self.client = ClaudeClient()

    async def recommend(self, db: AsyncSession, workspace_id: str,
                        refined_icp: dict | None = None, limit: int = 10) -> list[dict]:
        if not refined_icp:
            return []

        system = """You monitor real-time business signals to surface URGENT lead opportunities.

Urgency tiers:
- red (1-3 days): exec moves, just-announced funding, just-lost-vendor, competitor outage
- orange (3-7 days): job postings, new contracts, public posts about pain points, product launches
- yellow (7-30 days): expansions, certifications, regulatory changes, seasonal cycles

Use web_search to find REAL companies matching the user's refined ICP with a recent (≤30 day) signal.
For each, return strict JSON:

[
  {
    "lead": {
      "full_name": "decision maker",
      "title": "...",
      "company_name": "...",
      "industry": "...",
      "city": "...",
      "country": "India",
      "linkedin_url": "...",
      "email": null | "..."
    },
    "signal": "what just happened",
    "signal_date": "ISO date if known",
    "urgency": "red" | "orange" | "yellow",
    "window": "how long until the opportunity fades",
    "why_now": "specific reason to act today",
    "suggested_opener": "1-2 sentence cold message referencing the signal",
    "source": "where the signal was detected"
  }
]
"""

        user_message = json.dumps({"refined_icp": refined_icp, "limit": limit}, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system, user_message=user_message, max_tokens=4500,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("opportunities") or data.get("candidates") or []
            return data[:limit] if isinstance(data, list) else []
        except Exception as e:
            logger.exception(f"Signal-triggered search failed: {e}")
            return []
