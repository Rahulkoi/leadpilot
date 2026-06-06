"""Competitor-lost — companies whose current vendor (a competitor) just stumbled."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import _lead_snapshot, positive_leads

logger = logging.getLogger(__name__)


class CompetitorLostRecommender:
    """Find prospects likely unhappy with a competitor right now."""

    def __init__(self):
        self.client = ClaudeClient()

    async def recommend(self, db: AsyncSession, workspace_id: str,
                        competitors: list[str] | None = None,
                        refined_icp: dict | None = None,
                        limit: int = 5) -> list[dict]:
        """`competitors` may be empty — we'll let Claude infer the likely competitors
        from the user's positive clients and ICP."""
        clients = await positive_leads(db, workspace_id)

        system = """You find prospects whose current vendor (a competitor of the user) is showing
negative signals — outages, layoffs, price hikes, bad reviews, leadership exits, lawsuits.

If the user didn't supply competitors, INFER 3-5 likely competitors from their clients and ICP.

Use web_search to find negative competitor signals from the last 30 days AND companies that
publicly use those competitors. Pair them: vulnerable competitor + customer who likely uses them.

Return strict JSON list of up to {limit}:
[
  {
    "lead": {"full_name": "...", "title": "...", "company_name": "...", "industry": "...", "city": "...", "linkedin_url": "...", "email": null | "..."},
    "competitor": "which competitor they likely use",
    "competitor_issue": "what went wrong",
    "issue_date": "ISO date if known",
    "switch_likelihood": "high" | "medium" | "low",
    "suggested_angle": "how to position without badmouthing",
    "suggested_message": "3-5 sentence outreach that subtly references the issue"
  }
]
"""

        payload = json.dumps({
            "user_clients": [_lead_snapshot(l) for l in clients[:10]],
            "refined_icp": refined_icp,
            "competitors": competitors or [],
            "limit": limit,
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system.replace("{limit}", str(limit)),
                user_message=payload, max_tokens=4500,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("candidates") or data.get("intel") or []
            return data[:limit] if isinstance(data, list) else []
        except Exception as e:
            logger.exception(f"Competitor-lost search failed: {e}")
            return []
