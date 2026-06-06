"""Network miner — surfaces warm-intro opportunities by mining what we know about
the user's network (past wins, contacts).

Approach (no Gmail Contacts API yet): use the user's WON leads as 'known network',
combined with current ICP, to find net-new companies/people who could be reached via
warm intro through one of those won contacts. Emits Recommendation rows of type
'warm_intro' so they show up in the For You page's existing warm-intro section.
"""
import json
import logging
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import (
    Lead, LeadStatus, Recommendation, UserLearningProfile, WorkspaceSettings,
)

logger = logging.getLogger(__name__)


class NetworkMiner:
    """Find dormant connections aligned with the current ICP."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def run(self, workspace_id: str, limit: int = 5) -> list[dict]:
        ws_uuid = uuid.UUID(workspace_id)

        wins = (await self.db.execute(
            select(Lead).where(
                Lead.workspace_id == ws_uuid,
                Lead.status.in_([LeadStatus.meeting_booked, LeadStatus.replied]),
            ).limit(30)
        )).scalars().all()
        if len(wins) < 2:
            # Not enough network to mine yet
            return []

        profile = (await self.db.execute(
            select(UserLearningProfile).where(UserLearningProfile.workspace_id == ws_uuid)
        )).scalar_one_or_none()
        icp = (profile.refined_icp if profile else None) or {}

        # Also use the existing leads list so we don't recommend dupes
        all_leads = (await self.db.execute(
            select(Lead.company_name).where(Lead.workspace_id == ws_uuid)
        )).scalars().all()
        seen = {(c or "").lower() for c in all_leads}

        system = """You find WARM-INTRO opportunities. Given a salesperson's recent wins (people
they're connected to) and their current ICP, find net-new prospects who are LIKELY in the
network of one or more of those wins (same industry association, same city, same alumni network,
shared LinkedIn group, ex-colleagues, board connections, etc.).

Use web_search to find plausible warm paths. Each recommendation MUST cite which existing client
provides the connection path and HOW.

Return STRICT JSON list of up to {limit} candidates:
[
  {
    "lead": {
      "full_name": "decision maker",
      "title": "...",
      "company_name": "...",
      "industry": "...",
      "city": "...",
      "linkedin_url": "..."
    },
    "connector": "name of existing client who can intro",
    "connector_relationship": "your existing relationship with this connector",
    "intro_path": "the specific connection (same alumni network, same WhatsApp industry group, etc.)",
    "warmth_score": 1-10,
    "suggested_ask": "exact 2-3 sentence message to send the connector asking for the intro",
    "suggested_opener": "what to send the new lead once introduced"
  }
]

Don't invent connections — if you can't find a real path, return fewer candidates rather than hallucinate.
Skip companies already in the user's database."""
        payload = json.dumps({
            "user_wins": [
                {"company": l.company_name, "name": l.full_name, "title": l.title,
                 "industry": l.industry, "city": l.location}
                for l in wins
            ],
            "refined_icp": icp,
            "exclude_companies": list(seen)[:60],
            "limit": limit,
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system.replace("{limit}", str(limit)),
                user_message=payload, max_tokens=3500,
            )
            data = self.client.extract_json(text)
            if isinstance(data, dict):
                data = data.get("candidates") or data.get("warm_intros") or []
        except Exception as e:
            logger.exception(f"Network miner failed: {e}")
            data = []
        if not isinstance(data, list):
            return []

        # Persist as Recommendation rows of type 'warm_intro'
        persisted = []
        for item in data[:limit]:
            if not isinstance(item, dict):
                continue
            lead = item.get("lead") or {}
            co = lead.get("company_name")
            if not co or (co or "").lower() in seen:
                continue
            self.db.add(Recommendation(
                id=uuid.uuid4(),
                workspace_id=ws_uuid,
                recommendation_type="warm_intro",
                urgency="yellow",
                title=f"{co} — warm intro via {item.get('connector', 'your network')}",
                explanation=item.get("intro_path") or "Network mining surfaced this connection.",
                signal_data=item,
                score=60.0 + 4 * int(item.get("warmth_score") or 5),
                status="pending",
                expires_at=datetime.utcnow() + timedelta(days=30),
            ))
            persisted.append(item)
        if persisted:
            await self.db.commit()
        return persisted
