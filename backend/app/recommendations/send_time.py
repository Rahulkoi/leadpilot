"""Compute the next optimal send time for a given lead, based on learned timing data.

The TimingLearner stores best send windows under UserLearningProfile.best_send_times:
    {
      "overall": {"day": "Tuesday", "time": "09:30-10:30"},
      "by_industry": {"manufacturing": {...}}
    }

Times are IST. We translate to the next future UTC timestamp matching the recommended
day-of-week and start-of-window so the message can be scheduled.
"""
import logging
import re
import uuid
from datetime import datetime, time, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Lead, UserLearningProfile

logger = logging.getLogger(__name__)

WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}
IST_OFFSET = timedelta(hours=5, minutes=30)


async def suggest_send_time(db: AsyncSession, workspace_id: str, lead_id: str) -> dict:
    """Return the next optimal IST send window for this lead, or a sensible default."""
    lead = (await db.execute(
        select(Lead).where(Lead.id == uuid.UUID(lead_id))
    )).scalar_one_or_none()
    if not lead:
        return _default_suggestion(reason="lead_not_found")

    profile = (await db.execute(
        select(UserLearningProfile).where(
            UserLearningProfile.workspace_id == uuid.UUID(workspace_id)
        )
    )).scalar_one_or_none()

    best = (profile.best_send_times or {}) if profile else {}
    by_industry = (best.get("by_industry") or {}) if isinstance(best, dict) else {}
    overall = (best.get("overall") or None) if isinstance(best, dict) else None

    pick = None
    source = "default"
    industry_key = (lead.industry or "").strip().lower()
    if industry_key and industry_key in {k.lower() for k in by_industry.keys()}:
        # Match case-insensitively
        for k, v in by_industry.items():
            if k.lower() == industry_key:
                pick = v
                source = "by_industry"
                break
    if pick is None and overall:
        pick = overall
        source = "overall"

    if not pick:
        return _default_suggestion(reason="no_learned_pattern")

    day = pick.get("day")
    window = pick.get("time") or ""
    weekday = WEEKDAYS.get((day or "").strip().lower())
    start_t, end_t = _parse_window(window)
    if weekday is None or start_t is None:
        return _default_suggestion(reason="unparseable_pattern", pick=pick)

    next_dt_utc = _next_occurrence_utc(weekday, start_t)
    next_end_utc = _next_occurrence_utc(weekday, end_t or start_t)
    if next_end_utc < next_dt_utc:
        # If the window straddles wrap-around, push end to same day next week.
        next_end_utc = next_dt_utc + timedelta(hours=1)

    return {
        "suggested_at_utc": next_dt_utc.isoformat(),
        "window_end_utc": next_end_utc.isoformat(),
        "ist_day": day,
        "ist_window": window,
        "source": source,
        "lead_industry": lead.industry,
        "explanation": _explain(source, day, window, lead.industry),
    }


def _parse_window(window: str) -> tuple[time | None, time | None]:
    """Accepts '09:30-10:30' or '09:30 - 10:30 IST'. Returns (start_time, end_time)."""
    if not window:
        return None, None
    cleaned = window.replace("IST", "").replace("ist", "").strip()
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$", cleaned)
    if m:
        sh, sm, eh, em = (int(x) for x in m.groups())
        return time(sh, sm), time(eh, em)
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", cleaned)
    if m:
        sh, sm = (int(x) for x in m.groups())
        return time(sh, sm), None
    return None, None


def _next_occurrence_utc(weekday: int, ist_clock: time) -> datetime:
    """Next future UTC datetime that matches the given IST weekday + clock time."""
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc + IST_OFFSET
    # Strip tz for arithmetic, we'll re-attach at the end
    now_ist_naive = now_ist.replace(tzinfo=None)
    days_ahead = (weekday - now_ist_naive.weekday()) % 7
    target_ist = (now_ist_naive + timedelta(days=days_ahead)).replace(
        hour=ist_clock.hour, minute=ist_clock.minute, second=0, microsecond=0
    )
    if target_ist <= now_ist_naive:
        target_ist += timedelta(days=7)
    # Back to UTC
    return (target_ist - IST_OFFSET).replace(tzinfo=timezone.utc)


def _explain(source: str, day: str | None, window: str | None, industry: str | None) -> str:
    if source == "by_industry":
        return (
            f"Leads in {industry} reply best on {day} {window} IST based on your past "
            "send/reply pattern."
        )
    if source == "overall":
        return (
            f"Across your campaigns, {day} {window} IST has had the highest reply rate."
        )
    return "Default suggestion — Tuesday 09:30 IST. LeadPilot will learn your real best window once you have ~20 sends."


def _default_suggestion(reason: str, pick: dict | None = None) -> dict:
    # Sensible India B2B default — Tuesday 09:30 IST.
    next_dt = _next_occurrence_utc(1, time(9, 30))
    return {
        "suggested_at_utc": next_dt.isoformat(),
        "window_end_utc": (next_dt + timedelta(hours=1)).isoformat(),
        "ist_day": "Tuesday",
        "ist_window": "09:30-10:30",
        "source": "default",
        "reason": reason,
        "explanation": _explain("default", "Tuesday", "09:30-10:30", None),
    }
