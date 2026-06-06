"""Relevance scorer — how well does this lead match the learned ICP?

Returns 0-100. Heuristic, not an LLM call — we run this for every candidate, so it
must be cheap and deterministic.
"""
from __future__ import annotations


def score_relevance(lead: dict, refined_icp: dict | None, negative_filters: dict | None = None) -> float:
    """Score a candidate against the user's learned ICP.

    `lead` keys we look at: industry, city/location, title, company_size (if known),
    company_age, signals (list[str]).
    """
    if not refined_icp:
        # No learning yet — fall back to icp_score if present, else neutral
        return float(lead.get("icp_score") or 50)

    score = 50.0  # baseline

    ideal_industries = [s.lower() for s in (refined_icp.get("ideal_industries") or [])]
    ideal_cities = [s.lower() for s in (refined_icp.get("ideal_cities") or [])]
    key_signals = [s.lower() for s in (refined_icp.get("key_signals_that_predict_conversion") or [])]
    ideal_title_raw = refined_icp.get("ideal_decision_maker_title") or ""
    ideal_title = ideal_title_raw.lower() if isinstance(ideal_title_raw, str) else ""

    industry = (lead.get("industry") or "").lower()
    city = (lead.get("city") or lead.get("location") or "").lower()
    title = (lead.get("title") or "").lower()
    signals = [str(s).lower() for s in (lead.get("signals") or [])]

    # Industry match: top of list = strongest signal
    for i, candidate in enumerate(ideal_industries):
        if candidate and candidate in industry:
            score += max(20 - i * 3, 5)
            break

    # City match
    for i, candidate in enumerate(ideal_cities):
        if candidate and candidate in city:
            score += max(15 - i * 3, 4)
            break

    # Title match
    if ideal_title and ideal_title in title:
        score += 10

    # Signal overlap
    overlap = sum(1 for s in signals for k in key_signals if k and k in s)
    score += min(overlap * 4, 12)

    # Apply negative filters as a hard penalty
    if negative_filters:
        for c in negative_filters.get("exclude_cities") or []:
            if c and c.lower() in city:
                score -= 30
        for ind in negative_filters.get("exclude_industries") or []:
            if ind and ind.lower() in industry:
                score -= 30
        for t in negative_filters.get("exclude_titles") or []:
            if t and t.lower() in title:
                score -= 20

    return max(0.0, min(100.0, score))
