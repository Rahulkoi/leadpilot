"""Deal prediction — for a single lead, estimate conversion %, time-to-meeting,
and a confidence level based on similar past leads in this workspace.

Pure heuristic — no LLM. Good enough until we have enough data to train a model.
"""
import logging
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Lead, LeadStatus, MeetingRequest

logger = logging.getLogger(__name__)

# Statuses we count as "converted" for prediction purposes.
WIN_STATUSES = {LeadStatus.meeting_booked, LeadStatus.replied}
DEFINITE_WIN_STATUSES = {LeadStatus.meeting_booked}


async def predict_deal(db: AsyncSession, workspace_id: str, lead: Lead) -> dict:
    """Find similar past leads and project the new lead's outcome from theirs."""
    q = select(Lead).where(
        Lead.workspace_id == uuid.UUID(workspace_id),
        Lead.id != lead.id,
    )
    past = (await db.execute(q)).scalars().all()
    if not past:
        return _no_data_response()

    # Score each past lead's similarity to the new one
    scored = [(p, _similarity(lead, p)) for p in past]
    scored.sort(key=lambda x: x[1], reverse=True)

    # Keep top ~30 most similar that share AT LEAST industry or city, otherwise fall
    # back to the overall workspace baseline.
    strong = [(p, s) for p, s in scored if s >= 0.4][:30]
    if len(strong) < 5:
        # Not enough similar leads — use a wider net, but flag low confidence.
        strong = scored[:30]

    if not strong:
        return _no_data_response()

    n = len(strong)
    wins = sum(1 for p, _ in strong if p.status in DEFINITE_WIN_STATUSES)
    soft_wins = sum(1 for p, _ in strong if p.status in WIN_STATUSES)

    win_prob = round(100 * wins / n) if n else 0
    soft_prob = round(100 * soft_wins / n) if n else 0

    # Timeline: average days from lead.created_at to meeting_booked, for wins.
    timelines = []
    for p, _ in strong:
        if p.status in DEFINITE_WIN_STATUSES:
            mq = await db.execute(
                select(MeetingRequest)
                .where(MeetingRequest.lead_id == p.id)
                .order_by(MeetingRequest.created_at.asc())
            )
            meeting = mq.scalars().first()
            if meeting and meeting.created_at and p.created_at:
                days = (meeting.created_at - p.created_at).days
                if 0 <= days <= 180:
                    timelines.append(days)

    expected_days = round(sum(timelines) / len(timelines)) if timelines else None

    # Confidence — function of sample size + similarity strength
    avg_sim = sum(s for _, s in strong) / n if n else 0
    confidence = (
        "high" if (n >= 15 and avg_sim >= 0.55) else
        "medium" if (n >= 8 and avg_sim >= 0.4) else
        "low"
    )

    # Top similar wins — so the UI can show "Similar wins: ABC Corp, XYZ Corp"
    similar_wins = [
        {
            "lead_id": str(p.id),
            "company_name": p.company_name,
            "industry": p.industry,
            "city": p.location,
            "similarity": round(s * 100),
        }
        for p, s in strong
        if p.status in DEFINITE_WIN_STATUSES
    ][:3]

    return {
        "conversion_probability": win_prob,
        "soft_conversion_probability": soft_prob,
        "expected_days_to_meeting": expected_days,
        "confidence": confidence,
        "sample_size": n,
        "average_similarity": round(avg_sim * 100),
        "similar_wins": similar_wins,
        "note": _explainer(win_prob, expected_days, n, similar_wins),
    }


def _similarity(a: Lead, b: Lead) -> float:
    """Cheap similarity score between two leads in [0, 1]."""
    score = 0.0
    weight = 0.0

    if a.industry and b.industry:
        weight += 0.30
        if a.industry.strip().lower() == b.industry.strip().lower():
            score += 0.30

    if a.location and b.location:
        weight += 0.20
        if _norm_city(a.location) == _norm_city(b.location):
            score += 0.20

    if a.title and b.title:
        weight += 0.15
        if _title_bucket(a.title) == _title_bucket(b.title):
            score += 0.15

    if a.icp_score is not None and b.icp_score is not None:
        weight += 0.20
        diff = abs(a.icp_score - b.icp_score)
        if diff <= 10:
            score += 0.20
        elif diff <= 25:
            score += 0.10

    if a.source and b.source:
        weight += 0.15
        if a.source == b.source:
            score += 0.15

    return (score / weight) if weight else 0.0


def _norm_city(s: str) -> str:
    return (s or "").strip().lower().split(",")[0]


def _title_bucket(title: str) -> str:
    t = (title or "").lower()
    if any(w in t for w in ["ceo", "founder", "co-founder", "managing director", "owner"]):
        return "founder_ceo"
    if any(w in t for w in ["director", "head", "vp", "vice president"]):
        return "director_vp"
    if "manager" in t:
        return "manager"
    return "individual"


def _explainer(win_prob: int, expected_days: int | None, n: int, similar_wins: list) -> str:
    parts = [f"Based on {n} similar past lead{'s' if n != 1 else ''}."]
    if similar_wins:
        names = ", ".join(w["company_name"] for w in similar_wins if w["company_name"])
        if names:
            parts.append(f"Closest wins: {names}.")
    if expected_days is not None:
        parts.append(f"Expected ~{expected_days} days from outreach to meeting.")
    if win_prob >= 50:
        parts.append("Strong fit — prioritise.")
    elif win_prob >= 25:
        parts.append("Decent fit — worth a personalised outreach.")
    else:
        parts.append("Weak fit by historic comparison — needs an unusual signal to justify the time.")
    return " ".join(parts)


def _no_data_response() -> dict:
    return {
        "conversion_probability": None,
        "soft_conversion_probability": None,
        "expected_days_to_meeting": None,
        "confidence": "low",
        "sample_size": 0,
        "average_similarity": 0,
        "similar_wins": [],
        "note": "Not enough past leads to predict yet — run a campaign first.",
    }
