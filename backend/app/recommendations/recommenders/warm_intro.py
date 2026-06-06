"""Warm-intro — leads where the user has a likely network path."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import positive_leads, _lead_snapshot

logger = logging.getLogger(__name__)


class WarmIntroRecommender:
    """Suggest leads + the connector who could broker the intro."""

    def __init__(self):
        self.client = ClaudeClient()

    async def recommend(self, db: AsyncSession, workspace_id: str,
                        refined_icp: dict | None = None, limit: int = 10) -> list[dict]:
        clients = await positive_leads(db, workspace_id)
        if not clients:
            return []

        # The user's "network anchors" — existing clients we can route intros through
        anchors = [_lead_snapshot(l) for l in clients[:8]]

        system = """You find warm-intro paths in B2B sales. For each candidate lead, identify a
'connector' from the user's existing client list whose industry/city/association makes them a
plausible introducer. If you can't find a credible connection, OMIT that lead.

Use web_search for candidate companies. Return strict JSON list:

[
  {
    "lead": {"full_name": "...", "title": "...", "company_name": "...", "industry": "...", "city": "..."},
    "intro_path": "explanation of the route",
    "connector": "name of the existing client/contact who could intro",
    "connector_relationship": "how the user knows the connector (their company)",
    "warmth_score": 1-10,
    "suggested_ask": "message to send the connector asking for intro (3-4 sentences)",
    "suggested_opener": "message to send the lead after intro is made (3-4 sentences)"
  }
]
"""

        user_message = json.dumps({
            "user_network_anchors": anchors,
            "refined_icp": refined_icp,
            "limit": limit,
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system, user_message=user_message, max_tokens=4000,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("intros") or data.get("candidates") or []
            return data[:limit] if isinstance(data, list) else []
        except Exception as e:
            logger.exception(f"Warm-intro search failed: {e}")
            return []
