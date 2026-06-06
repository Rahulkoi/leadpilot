"""Composite score for ranking — weighted combination of the 4 sub-scores."""
from __future__ import annotations

from app.recommendations.scoring.relevance_scorer import score_relevance
from app.recommendations.scoring.timing_scorer import score_timing
from app.recommendations.scoring.effort_scorer import score_effort
from app.recommendations.scoring.value_scorer import score_value


# Tuneable. Relevance + timing dominate — they correlate most with reply rate.
WEIGHTS = {"relevance": 0.40, "timing": 0.30, "value": 0.20, "effort": 0.10}


def composite_score(
    lead: dict,
    refined_icp: dict | None,
    negative_filters: dict | None = None,
    urgency_hint: str | None = None,
    signal_age_days: int | None = None,
    has_warm_intro: bool = False,
) -> dict:
    """Return all 4 sub-scores + the weighted composite."""
    rel = score_relevance(lead, refined_icp, negative_filters)
    tim = score_timing(lead.get("signals"), urgency_hint, signal_age_days)
    eff = score_effort(
        lead,
        has_warm_intro=has_warm_intro,
        has_email=bool(lead.get("email")),
        has_phone=bool(lead.get("phone")),
    )
    val = score_value(lead)

    composite = (
        WEIGHTS["relevance"] * rel
        + WEIGHTS["timing"] * tim
        + WEIGHTS["value"] * val
        + WEIGHTS["effort"] * eff
    )

    return {
        "relevance": round(rel, 1),
        "timing": round(tim, 1),
        "effort": round(eff, 1),
        "value": round(val, 1),
        "composite": round(composite, 1),
    }
