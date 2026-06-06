"""Expansion — existing clients showing growth signals you could upsell into."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import positive_leads, _lead_snapshot

logger = logging.getLogger(__name__)


class ExpansionRecommender:
    """Surface upsell-ready existing clients."""

    def __init__(self):
        self.client = ClaudeClient()

    async def recommend(self, db: AsyncSession, workspace_id: str, limit: int = 5) -> list[dict]:
        clients = await positive_leads(db, workspace_id)
        if not clients:
            return []

        # Prefer leads who actually booked a meeting — strongest "client" proxy we have
        ranked = sorted(
            clients,
            key=lambda l: (1 if l.status and l.status.value == "meeting_booked" else 0,
                           l.icp_score or 0),
            reverse=True,
        )[:10]

        system = """For each existing client, search the web for recent GROWTH signals (last 60 days):
new office, hiring spree, new product launch, revenue growth, funding, new senior hires.

For clients with credible growth signals, suggest an upsell. If you can't find a signal, OMIT
that client.

Return strict JSON list of up to {limit}:
[
  {
    "client_id": "<the id we gave you>",
    "expansion_signal": "what happened",
    "upsell_opportunity": "additional product/service they might need",
    "suggested_approach": "how to bring it up naturally",
    "estimated_upsell_value": "rough range in INR if reasonable, else null",
    "suggested_message": "check-in message that naturally leads to the upsell"
  }
]
"""

        payload = json.dumps({
            "clients": [{**_lead_snapshot(l), "id": str(l.id)} for l in ranked],
            "limit": limit,
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system.replace("{limit}", str(limit)),
                user_message=payload, max_tokens=3500,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("expansions") or data.get("candidates") or []
        except Exception as e:
            logger.exception(f"Expansion search failed: {e}")
            return []

        by_id = {str(l.id): l for l in ranked}
        out = []
        for r in (data if isinstance(data, list) else [])[:limit]:
            client_id = r.get("client_id")
            if client_id not in by_id:
                continue
            out.append({**r, "existing_client": _lead_snapshot(by_id[client_id])})
        return out
