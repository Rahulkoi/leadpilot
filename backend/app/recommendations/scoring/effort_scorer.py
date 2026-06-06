"""Effort scorer — how HARD will this lead be to close? Lower effort = higher score."""
from __future__ import annotations


def score_effort(lead: dict, has_warm_intro: bool = False,
                 has_email: bool = True, has_phone: bool = False) -> float:
    """0-100. Higher score = lower effort to engage."""
    score = 50.0

    if has_warm_intro:
        score += 25
    if has_email:
        score += 10
    if has_phone:
        score += 5

    # If lead is already partway through the funnel
    status = (lead.get("status") or "").lower()
    if status in ("scored", "researched", "outreach_drafted", "approved"):
        score += 8
    elif status in ("contacted", "replied"):
        score += 12

    title = (lead.get("title") or "").lower()
    if any(t in title for t in ("ceo", "founder", "managing director", "owner")):
        score += 5  # one decision maker — quicker
    elif "intern" in title or "assistant" in title:
        score -= 15  # gatekeeper or wrong contact

    return max(0.0, min(100.0, score))
