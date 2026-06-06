"""Source registry — combines enabled candidate sources into one callable for the
Conviction Engine, with web-search/LeadFinder as the always-on fallback.

Order of preference:
  1. data.gov.in (official, free) — if configured
  2. Apify (optional, cheap) — if explicitly enabled
  3. LeadFinder via Anthropic web_search — always available (uses your API key)

We fetch from the structured sources first, then top up with web search until we have
`limit` candidates. Everything is de-duped. If ALL sources yield nothing, returns [].
"""
import logging

from app.agents.sources.base import dedupe
from app.agents.sources.datagovin import DataGovInSource
from app.agents.sources.apify import ApifySource

logger = logging.getLogger(__name__)


def active_sources() -> list:
    sources = [DataGovInSource(), ApifySource()]
    return [s for s in sources if s.enabled()]


def source_status() -> list[dict]:
    """For the UI/diagnostics — which sources are live right now."""
    return [
        {"name": s.name, "enabled": s.enabled()}
        for s in [DataGovInSource(), ApifySource()]
    ]


def build_candidate_source(use_web_fallback: bool = True):
    """Return an async callable(icp, limit) -> list[dict] combining all enabled sources."""
    sources = active_sources()

    async def _source(icp_description: str, limit: int) -> list[dict]:
        collected: list[dict] = []
        for s in sources:
            try:
                got = await s.fetch(icp_description, limit)
                collected.extend(got or [])
                logger.info(f"source {s.name}: +{len(got or [])} (total {len(collected)})")
            except Exception as e:
                logger.warning(f"source {s.name} errored: {e}")
            if len(dedupe(collected)) >= limit:
                break

        collected = dedupe(collected)

        # Top up with web search if we're short and fallback is allowed.
        if use_web_fallback and len(collected) < limit:
            need = limit - len(collected)
            try:
                from app.agents.lead_finder import LeadFinder
                web = await LeadFinder().find(icp_description, max_leads=need)
                for w in web or []:
                    w.setdefault("source", "web_search")
                collected = dedupe(collected + (web or []))
            except Exception as e:
                logger.warning(f"web-search fallback failed: {e}")

        return collected[:limit]

    return _source
