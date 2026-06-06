"""Lookalike — companies that look like your best clients (NOT your stated ICP)."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import positive_leads, workspace_leads, _lead_snapshot

logger = logging.getLogger(__name__)


class LookalikeRecommender:
    """Find net-new companies matching the user's *actual* best clients."""

    def __init__(self):
        self.client = ClaudeClient()

    async def recommend(self, db: AsyncSession, workspace_id: str,
                        refined_icp: dict | None = None, limit: int = 10) -> list[dict]:
        top = await positive_leads(db, workspace_id)
        if not top:
            return []

        # Sort top clients by signal strength: meeting_booked > replied > high icp_score
        top.sort(
            key=lambda l: (
                1 if l.status and l.status.value == "meeting_booked" else 0,
                1 if l.status and l.status.value == "replied" else 0,
                l.icp_score or 0,
            ),
            reverse=True,
        )
        top_profiles = [_lead_snapshot(l) for l in top[:5]]

        existing = await workspace_leads(db, workspace_id)
        existing_companies = {(l.company_name or "").lower() for l in existing}

        system = """You generate lookalike B2B prospect candidates from the user's top-performing
clients. For each lookalike, explain WHY they match (specific similarities to a named top
client).

Use web_search to find real companies. Avoid any company already in the user's database.

Return strict JSON array of up to {limit} candidates:
[
  {
    "full_name": "decision maker name",
    "title": "role",
    "company_name": "company",
    "industry": "...",
    "city": "...",
    "country": "India",
    "linkedin_url": "...",
    "email": null | "...",
    "signals": ["short specific signals"],
    "why_match": "explicit reference to which top client they resemble and how",
    "similarity_score": 0-100
  }
]
"""

        user_message = json.dumps({
            "top_clients": top_profiles,
            "refined_icp": refined_icp,
            "exclude_companies": list(existing_companies)[:80],
            "limit": limit,
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system.replace("{limit}", str(limit)),
                user_message=user_message,
                max_tokens=4000,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("candidates") or data.get("leads") or []
            return data[:limit] if isinstance(data, list) else []
        except Exception as e:
            logger.exception(f"Lookalike search failed: {e}")
            return []
