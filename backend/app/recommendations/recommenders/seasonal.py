"""Seasonal — Indian business calendar overlaid with the user's industries."""
from __future__ import annotations
import logging
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


INDIAN_BUSINESS_CALENDAR = {
    "april": {
        "event": "New Financial Year",
        "opportunity": "Fresh budgets allocated. Decision makers open to new vendor evaluations.",
        "best_industries": ["IT services", "SaaS", "consulting", "manufacturing"],
        "pitch_angle": "Start the new FY with a solution that pays for itself.",
    },
    "may_june": {
        "event": "Q1 Execution",
        "opportunity": "Companies executing on new-year plans. Quick decisions.",
        "best_industries": ["all"],
        "pitch_angle": "Don't let Q1 pass without setting up your growth engine.",
    },
    "july_august": {
        "event": "Monsoon slowdown + Mid-year review",
        "opportunity": "Construction & events slow down. Good window for planning tools.",
        "best_industries": ["software", "consulting", "training"],
        "pitch_angle": "Use the quiet season to build your H2 pipeline.",
    },
    "september_october": {
        "event": "Festival season prep (Navratri, Diwali)",
        "opportunity": "B2C spend up; B2B planning Diwali outreach.",
        "best_industries": ["retail", "FMCG", "gifting", "events", "marketing agencies"],
        "pitch_angle": "Festival season is your biggest revenue opportunity. Are you ready?",
    },
    "november": {
        "event": "Post-Diwali, Pre-winter",
        "opportunity": "Companies review H1, reallocate budget.",
        "best_industries": ["all"],
        "pitch_angle": "H1 is done. Let's make H2 count.",
    },
    "december_january": {
        "event": "Calendar year-end, New-year planning",
        "opportunity": "Goal-setting for Jan-Dec fiscal year companies.",
        "best_industries": ["all (especially Jan-Dec fiscal year)"],
        "pitch_angle": "New year, new growth strategy.",
    },
    "february_march": {
        "event": "Financial year-end budget flush",
        "opportunity": "USE-IT-OR-LOSE-IT. Departments spending before March 31.",
        "best_industries": ["government vendors", "enterprise", "large companies"],
        "pitch_angle": "Your budget resets in 45 days. Lock in this investment now.",
    },
}


def _bucket_for_month(month: int) -> str:
    if month == 4:
        return "april"
    if month in (5, 6):
        return "may_june"
    if month in (7, 8):
        return "july_august"
    if month in (9, 10):
        return "september_october"
    if month == 11:
        return "november"
    if month in (12, 1):
        return "december_january"
    return "february_march"


class SeasonalRecommender:
    """Surface the current Indian-calendar window + a per-industry hint."""

    async def recommend(self, db: AsyncSession, workspace_id: str,
                        refined_icp: dict | None = None, limit: int = 1) -> list[dict]:
        now = datetime.utcnow()
        bucket = _bucket_for_month(now.month)
        season = INDIAN_BUSINESS_CALENDAR[bucket]

        ideal_industries = (refined_icp or {}).get("ideal_industries") or []
        applicable_industries = []
        if season["best_industries"] == ["all"]:
            applicable_industries = ideal_industries or season["best_industries"]
        else:
            for ind in ideal_industries:
                if any(ind.lower() in b.lower() or b.lower() in ind.lower()
                       for b in season["best_industries"]):
                    applicable_industries.append(ind)
            if not applicable_industries:
                applicable_industries = season["best_industries"]

        return [{
            "season_bucket": bucket,
            "event": season["event"],
            "opportunity": season["opportunity"],
            "pitch_angle": season["pitch_angle"],
            "applicable_industries": applicable_industries[:5],
        }][:limit]
