"""Lead enrichment agent — deep-research a single lead and surface personalization hooks.

Runs in background (best-effort) shortly after a lead is created. Stores results into
Lead.raw_data['enrichment'] so the Message Drafter and UI can read them.
"""
import json
import logging
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import Lead

logger = logging.getLogger(__name__)


class LeadEnricher:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def enrich(self, lead_id: str) -> dict:
        lead = (await self.db.execute(
            select(Lead).where(Lead.id == uuid.UUID(lead_id))
        )).scalar_one_or_none()
        if not lead:
            return {"error": "lead_not_found"}

        # Don't re-enrich if we did it recently (last 14 days)
        raw = lead.raw_data or {}
        existing = raw.get("enrichment") if isinstance(raw, dict) else None
        if existing and existing.get("enriched_at"):
            try:
                last = datetime.fromisoformat(existing["enriched_at"])
                if (datetime.utcnow() - last).days < 14:
                    return existing
            except Exception:
                pass

        system = """You enrich a B2B prospect with research that helps the salesperson write a
relevant first message. Use web_search for LinkedIn posts, podcast appearances, company news,
and recent activity. Be CONSERVATIVE — only return facts you can find. Never invent.

Return STRICT JSON:
{
  "personalization_hooks": [
    "1 short, specific, citation-friendly hook the salesperson can reference in a cold email. Bad: 'they care about growth'. Good: 'Posted on LinkedIn 4d ago about hiring sales engineers — pain point likely candidate quality.'"
  ],
  "recent_company_news": [
    "1 line each, dated if possible"
  ],
  "decision_maker_background": "1-2 sentence read on the person from public sources",
  "mutual_topics": ["topics the salesperson could ask about authentically"],
  "best_channel_guess": "email | linkedin | phone",
  "best_topic_for_opener": "the single most relevant thing to mention first",
  "confidence": "high | medium | low",
  "sources": ["short citation per hook"]
}

If you find nothing useful, return empty arrays and confidence=low rather than inventing."""

        payload = json.dumps({
            "lead": {
                "name": lead.full_name,
                "title": lead.title,
                "company_name": lead.company_name,
                "industry": lead.industry,
                "city": lead.location,
                "linkedin_url": lead.linkedin_url,
                "email_domain": (lead.email or "").split("@")[-1] if lead.email else None,
                "existing_signals": lead.signals or [],
                "company_info_summary": (lead.company_info or "")[:400],
            },
            "country_context": "India",
            "today": datetime.utcnow().isoformat(),
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system, user_message=payload, max_tokens=2200,
            )
            data = self.client.extract_json(text)
            if not isinstance(data, dict):
                raise ValueError("non-object enrichment response")
        except Exception as e:
            logger.exception(f"Enrichment failed for {lead_id}: {e}")
            data = {
                "personalization_hooks": [],
                "recent_company_news": [],
                "decision_maker_background": None,
                "mutual_topics": [],
                "best_channel_guess": "email",
                "best_topic_for_opener": None,
                "confidence": "low",
                "sources": [],
                "error": str(e),
            }

        data["enriched_at"] = datetime.utcnow().isoformat()

        # Persist into Lead.raw_data
        new_raw = dict(raw if isinstance(raw, dict) else {})
        new_raw["enrichment"] = data
        lead.raw_data = new_raw

        # Mirror the top hook into Lead.signals so existing recommenders can use it
        hooks = data.get("personalization_hooks") or []
        if hooks:
            existing_signals = list(lead.signals or [])
            top = hooks[0]
            tag = f"hook: {top[:140]}"
            if tag not in existing_signals:
                lead.signals = existing_signals + [tag]

        await self.db.commit()
        return data
