"""Timing scorer — how READY-TO-BUY is this lead RIGHT NOW?"""
from __future__ import annotations


URGENCY_TIERS = {
    "red": 95,
    "orange": 75,
    "yellow": 55,
    "green": 35,
}


HIGH_URGENCY_KEYWORDS = (
    "raised funding", "series ", "funding round", "fired", "stepped down",
    "lost vendor", "outage", "data breach", "lawsuit",
)
MEDIUM_URGENCY_KEYWORDS = (
    "hiring", "expansion", "new office", "new product", "new ceo",
    "won contract", "certification", "regulatory",
)
LOW_URGENCY_KEYWORDS = (
    "growth", "industry award", "interview", "panel", "case study",
)


def score_timing(signals: list[str] | None, urgency_hint: str | None = None,
                 signal_age_days: int | None = None) -> float:
    """Score how time-sensitive a lead is, 0-100.

    Strong, recent signals → high score. Generic / undated signals → mid.
    """
    base = URGENCY_TIERS.get((urgency_hint or "").lower(), 50)

    if signals:
        joined = " ".join(str(s).lower() for s in signals)
        if any(k in joined for k in HIGH_URGENCY_KEYWORDS):
            base = max(base, 90)
        elif any(k in joined for k in MEDIUM_URGENCY_KEYWORDS):
            base = max(base, 70)
        elif any(k in joined for k in LOW_URGENCY_KEYWORDS):
            base = max(base, 50)

    if signal_age_days is not None:
        if signal_age_days <= 3:
            base += 5
        elif signal_age_days <= 14:
            pass
        elif signal_age_days <= 30:
            base -= 10
        else:
            base -= 25

    return max(0.0, min(100.0, base))
