"""Value scorer — how VALUABLE is this deal if it closes?

No real revenue field on Lead — heuristic on company size + industry + title seniority.
"""
from __future__ import annotations


# Rough Indian-market value priors. Override with real data once available.
INDUSTRY_VALUE_HINTS = {
    "manufacturing": 65,
    "it services": 60,
    "saas": 75,
    "software": 70,
    "consulting": 60,
    "financial services": 75,
    "fintech": 75,
    "retail": 45,
    "healthcare": 60,
    "construction": 70,
    "real estate": 55,
    "agriculture": 40,
    "education": 35,
    "non-profit": 25,
}

SENIOR_TITLE_HINTS = (
    "ceo", "founder", "co-founder", "owner", "managing director", "md",
    "vp", "vice president", "head of", "director",
)


def score_value(lead: dict) -> float:
    """0-100. Higher = bigger expected deal."""
    score = 50.0

    industry = (lead.get("industry") or "").lower()
    for k, v in INDUSTRY_VALUE_HINTS.items():
        if k in industry:
            score = (score + v) / 2 + 10
            break

    title = (lead.get("title") or "").lower()
    if any(t in title for t in SENIOR_TITLE_HINTS):
        score += 12
    elif "manager" in title:
        score += 4

    # Big company name proxy via "limited", "pvt ltd", "corp", "group"
    company = (lead.get("company_name") or "").lower()
    if any(t in company for t in ("group", "industries", "corp", "limited", "pvt ltd")):
        score += 6

    return max(0.0, min(100.0, score))
