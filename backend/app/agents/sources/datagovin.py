"""data.gov.in candidate source — official, free, clean.

Queries a configured data.gov.in resource (e.g. an MCA company-master or MSME/Udyam
dataset) and maps rows into candidate dicts. Requires:
  - settings.DATA_GOV_IN_API_KEY  (free instant key from data.gov.in)
  - settings.DATA_GOV_IN_RESOURCE_ID  (the dataset's resource id)

Both optional: if unset, fetch() returns [] (graceful — pipeline still runs).

Because data.gov.in datasets have heterogeneous column names, we map defensively:
we look for the first present field among a list of likely names for each output field.
"""
import logging

import httpx

from app.config import settings
from app.agents.sources.base import CandidateSource

logger = logging.getLogger(__name__)

BASE = "https://api.data.gov.in/resource/{rid}"

# Likely column names across MCA/MSME/Startup datasets → our normalized field.
FIELD_CANDIDATES = {
    "company_name": ["company_name", "companyname", "name_of_company", "enterprise_name",
                     "firm_name", "organisation_name", "company"],
    "full_name": ["director_name", "name_of_director", "contact_person", "proprietor_name",
                  "authorised_person", "name"],
    "industry": ["industrial_class", "industry", "principal_business_activity",
                 "nic_code_description", "activity", "sector"],
    "location": ["registered_state", "state", "city", "district", "registered_office_address",
                 "address", "location"],
    "email": ["email", "email_id", "email_address"],
}


class DataGovInSource(CandidateSource):
    name = "data.gov.in"

    def enabled(self) -> bool:
        return bool(settings.DATA_GOV_IN_API_KEY and settings.DATA_GOV_IN_RESOURCE_ID)

    async def fetch(self, icp_description: str, limit: int) -> list[dict]:
        if not self.enabled():
            logger.info("data.gov.in source disabled (missing API key or resource id)")
            return []
        url = BASE.format(rid=settings.DATA_GOV_IN_RESOURCE_ID)
        params = {
            "api-key": settings.DATA_GOV_IN_API_KEY,
            "format": "json",
            "limit": max(1, min(100, limit * 4)),  # over-fetch; gate will trim
        }
        # Cheap relevance filter: pass a state/keyword guess from the ICP if obvious.
        kw = _keyword_from_icp(icp_description)
        if kw:
            params["q"] = kw

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.get(url, params=params)
            if resp.status_code != 200:
                logger.warning(f"data.gov.in returned {resp.status_code}: {resp.text[:200]}")
                return []
            data = resp.json()
        except Exception as e:
            logger.warning(f"data.gov.in fetch failed: {e}")
            return []

        records = data.get("records") or data.get("data") or []
        out = []
        for row in records:
            if not isinstance(row, dict):
                continue
            cand = _map_row(row)
            if cand.get("company_name") or cand.get("full_name"):
                out.append(cand)
            if len(out) >= limit:
                break
        logger.info(f"data.gov.in returned {len(out)} candidates")
        return out


def _map_row(row: dict) -> dict:
    lower = {str(k).lower(): v for k, v in row.items()}
    out = {"source": "data.gov.in", "raw": row}
    for field, names in FIELD_CANDIDATES.items():
        for n in names:
            if n in lower and lower[n] not in (None, "", "NA", "N/A"):
                out[field] = str(lower[n]).strip()
                break
    return out


def _keyword_from_icp(icp: str) -> str | None:
    """Very cheap keyword extraction — first salient industry/state word.

    We keep this dumb on purpose: the Conviction Engine does the real filtering.
    """
    if not icp:
        return None
    icp_l = icp.lower()
    states = ["maharashtra", "karnataka", "delhi", "gujarat", "tamil nadu", "telangana",
              "pune", "mumbai", "bengaluru", "bangalore", "hyderabad", "chennai", "noida",
              "gurgaon", "ahmedabad", "jaipur", "kolkata"]
    for s in states:
        if s in icp_l:
            return s
    return None
