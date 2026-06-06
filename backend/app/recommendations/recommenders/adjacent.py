"""Adjacent — industries the user has never targeted but where their offering fits."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import positive_leads, workspace_campaigns, _lead_snapshot

logger = logging.getLogger(__name__)


class AdjacentRecommender:
    """Use the model's lateral reasoning to suggest unconventional markets."""

    def __init__(self):
        self.client = ClaudeClient()

    async def recommend(self, db: AsyncSession, workspace_id: str, limit: int = 3) -> list[dict]:
        clients = await positive_leads(db, workspace_id)
        campaigns = await workspace_campaigns(db, workspace_id)

        if not clients and not campaigns:
            return []

        system = """You are a brilliant business strategist. Given the user's existing clients and
stated ICPs, find ADJACENT industries with the SAME underlying pain point.

Think about the PAIN POINT, not the surface industry. Then use web_search to identify real example
companies in each adjacent industry. Be genuinely lateral — don't just list cousins of the same
industry.

Return strict JSON list of up to {limit} ideas:
[
  {
    "industry": "the adjacent industry",
    "why_it_fits": "shared underlying pain point",
    "market_size_in_india": "rough estimate",
    "example_companies": ["3-5 real Indian companies"],
    "adaptation_needed": "what to change about the pitch",
    "risk_level": "low" | "medium" | "high",
    "proof_point": "evidence this works (competitors, case studies, regulatory tailwind)",
    "suggested_icp": "ready-to-use ICP description for this industry",
    "first_5_leads": [
      {"full_name": "...", "title": "...", "company_name": "...", "city": "...", "linkedin_url": "...", "email": null | "..."}
    ]
  }
]
"""

        payload = json.dumps({
            "existing_clients": [_lead_snapshot(l) for l in clients[:15]],
            "stated_icps": [c.icp_description for c in campaigns],
            "limit": limit,
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system.replace("{limit}", str(limit)),
                user_message=payload, max_tokens=5000,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("ideas") or data.get("adjacent_markets") or []
            return data[:limit] if isinstance(data, list) else []
        except Exception as e:
            logger.exception(f"Adjacent search failed: {e}")
            return []
