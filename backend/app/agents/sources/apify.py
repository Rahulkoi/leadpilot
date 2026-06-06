"""Apify candidate source — OPTIONAL, off by default.

Cheap pay-per-result actors (IndiaMART, Google Maps, LinkedIn search, etc.) without an
enterprise contract. Costs nothing until you set APIFY_TOKEN + APIFY_ACTOR_ID and flip
ENABLE_APIFY_SOURCE=true. We run the actor synchronously and map dataset items into
candidate dicts.

This module makes ZERO network calls unless explicitly enabled — safe to ship off.
"""
import logging

import httpx

from app.config import settings
from app.agents.sources.base import CandidateSource

logger = logging.getLogger(__name__)

RUN_SYNC = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"

FIELD_CANDIDATES = {
    "company_name": ["company_name", "companyName", "name", "title", "businessName"],
    "full_name": ["full_name", "fullName", "contactName", "person", "ownerName"],
    "title": ["title", "jobTitle", "designation", "position"],
    "email": ["email", "emails", "emailAddress"],
    "phone": ["phone", "phoneNumber", "mobile", "contactNumber", "phones"],
    "linkedin_url": ["linkedin", "linkedinUrl", "linkedIn", "profileUrl"],
    "location": ["address", "location", "city", "fullAddress"],
    "industry": ["category", "industry", "categoryName"],
}


class ApifySource(CandidateSource):
    name = "apify"

    def enabled(self) -> bool:
        return bool(
            settings.ENABLE_APIFY_SOURCE
            and settings.APIFY_TOKEN
            and settings.APIFY_ACTOR_ID
        )

    async def fetch(self, icp_description: str, limit: int) -> list[dict]:
        if not self.enabled():
            return []
        url = RUN_SYNC.format(actor=settings.APIFY_ACTOR_ID)
        # Generic actor input — the user tunes this per actor. We pass a search string
        # and a result cap; most search-style actors accept these or ignore extras.
        actor_input = {
            "search": icp_description,
            "searchStringsArray": [icp_description],
            "maxItems": limit,
            "maxResults": limit,
            "country": "India",
        }
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                resp = await client.post(
                    url,
                    params={"token": settings.APIFY_TOKEN, "format": "json"},
                    json=actor_input,
                )
            if resp.status_code not in (200, 201):
                logger.warning(f"Apify actor returned {resp.status_code}: {resp.text[:200]}")
                return []
            items = resp.json()
        except Exception as e:
            logger.warning(f"Apify run failed: {e}")
            return []

        if not isinstance(items, list):
            return []
        out = [_map_item(it) for it in items if isinstance(it, dict)]
        out = [c for c in out if c.get("company_name") or c.get("full_name")]
        logger.info(f"Apify returned {len(out)} candidates")
        return out[:limit]


def _map_item(item: dict) -> dict:
    lower = {str(k).lower(): v for k, v in item.items()}
    out = {"source": "apify", "raw": item}
    for field, names in FIELD_CANDIDATES.items():
        for n in names:
            nl = n.lower()
            if nl in lower and lower[nl] not in (None, "", []):
                val = lower[nl]
                if isinstance(val, list):
                    val = val[0] if val else None
                if val:
                    out[field] = str(val).strip()
                    break
    return out
