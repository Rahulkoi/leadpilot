"""Smart-Recommendation API surface — 14 endpoints per the spec."""
import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace
from app.database import get_db
from app.models import (
    Recommendation, UserLearningProfile, FeedbackEvent, Lead, LeadStatus,
    Message, MessageStatus, Activity,
)
from app.recommendations.engine import RecommendationEngine
from app.recommendations.daily_brief import DailyBrief
from app.recommendations.feedback_loop import FeedbackLoop
from app.recommendations.recommenders.seasonal import (
    INDIAN_BUSINESS_CALENDAR, _bucket_for_month,
)

router = APIRouter(prefix="/api/recommendations", tags=["recommendations"])


def _rec_dict(r: Recommendation) -> dict:
    return {
        "id": str(r.id),
        "lead_id": str(r.lead_id) if r.lead_id else None,
        "type": r.recommendation_type,
        "urgency": r.urgency,
        "title": r.title,
        "explanation": r.explanation,
        "signal_data": r.signal_data,
        "score": r.score,
        "status": r.status,
        "feedback": r.feedback,
        "snoozed_until": r.snoozed_until.isoformat() if r.snoozed_until else None,
        "snooze_condition": r.snooze_condition,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "expires_at": r.expires_at.isoformat() if r.expires_at else None,
    }


async def _list_by_type(db: AsyncSession, workspace_id, rec_type: str,
                        urgency: list[str] | None = None, limit: int = 20) -> list[dict]:
    q = (
        select(Recommendation)
        .where(
            Recommendation.workspace_id == workspace_id,
            Recommendation.recommendation_type == rec_type,
            Recommendation.status == "pending",
        )
        .order_by(Recommendation.score.desc().nullslast(), Recommendation.created_at.desc())
        .limit(limit)
    )
    if urgency:
        q = q.where(Recommendation.urgency.in_(urgency))
    rows = (await db.execute(q)).scalars().all()
    return [_rec_dict(r) for r in rows]


@router.get("/daily-brief")
async def daily_brief(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await DailyBrief(db).generate(str(workspace.id))


@router.get("/act-today")
async def act_today(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await _list_by_type(db, workspace.id, "signal_triggered",
                               urgency=["red", "orange"], limit=20)


@router.get("/lookalikes")
async def lookalikes(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await _list_by_type(db, workspace.id, "lookalike", limit=20)


@router.get("/comebacks")
async def comebacks(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await _list_by_type(db, workspace.id, "comeback", limit=20)


@router.get("/warm-intros")
async def warm_intros(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await _list_by_type(db, workspace.id, "warm_intro", limit=20)


@router.get("/adjacent-markets")
async def adjacent_markets(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await _list_by_type(db, workspace.id, "adjacent", limit=10)


@router.get("/expansion")
async def expansion(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await _list_by_type(db, workspace.id, "expansion", limit=20)


@router.get("/competitor-intel")
async def competitor_intel(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await _list_by_type(db, workspace.id, "competitor_lost", limit=20)


@router.get("/patterns")
async def patterns(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    q = select(UserLearningProfile).where(UserLearningProfile.workspace_id == workspace.id)
    p = (await db.execute(q)).scalar_one_or_none()
    return {"patterns": (p.patterns_discovered if p else []) or []}


@router.get("/icp-evolution")
async def icp_evolution(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    q = select(UserLearningProfile).where(UserLearningProfile.workspace_id == workspace.id)
    p = (await db.execute(q)).scalar_one_or_none()
    if not p:
        return {"refined_icp": None, "confidence": 0.0, "last_learning_run": None}
    return {
        "refined_icp": p.refined_icp,
        "confidence": p.icp_confidence,
        "negative_filters": p.negative_filters,
        "best_send_times": p.best_send_times,
        "message_preferences": p.message_preferences,
        "last_learning_run": p.last_learning_run.isoformat() if p.last_learning_run else None,
        "total_feedback_events": p.total_feedback_events,
    }


@router.get("/score")
async def score(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Gamified LeadPilot score with breakdown."""
    q = select(UserLearningProfile).where(UserLearningProfile.workspace_id == workspace.id)
    p = (await db.execute(q)).scalar_one_or_none()

    # Component scores for display
    icp_clarity = round(100 * (p.icp_confidence or 0)) if p else 0
    feedback_volume = min(100, (p.total_feedback_events or 0) * 2) if p else 0

    leads_total = (await db.execute(
        select(func.count(Lead.id)).where(Lead.workspace_id == workspace.id)
    )).scalar() or 0
    contacted = (await db.execute(
        select(func.count(Lead.id)).where(
            Lead.workspace_id == workspace.id,
            Lead.status.in_([LeadStatus.contacted, LeadStatus.replied, LeadStatus.meeting_booked]),
        )
    )).scalar() or 0
    meetings = (await db.execute(
        select(func.count(Lead.id)).where(
            Lead.workspace_id == workspace.id,
            Lead.status == LeadStatus.meeting_booked,
        )
    )).scalar() or 0

    contact_rate = round(100 * contacted / leads_total) if leads_total else 0
    conversion = round(100 * meetings / leads_total) if leads_total else 0

    # Outreach quality = reply rate on sent messages (proxy for message-fit)
    msgs_sent = (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == workspace.id,
            Message.sent_at.isnot(None),
        )
    )).scalar() or 0
    msgs_replied = (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == workspace.id,
            Message.status == MessageStatus.replied,
        )
    )).scalar() or 0
    reply_rate = round(100 * msgs_replied / msgs_sent) if msgs_sent else 0
    # Anchor "100" at a healthy 30% reply rate so the bar feels real.
    outreach_quality = min(100, round(reply_rate * 100 / 30)) if reply_rate else 0

    # Follow-up discipline: penalise pending follow-ups older than 7 days.
    cutoff = datetime.utcnow() - timedelta(days=7)
    overdue_followups = (await db.execute(
        select(func.count(Lead.id)).where(
            Lead.workspace_id == workspace.id,
            Lead.status == LeadStatus.contacted,
            Lead.updated_at < cutoff,
        )
    )).scalar() or 0
    # 0 overdue = 100; 10+ overdue = 0
    followup_discipline = max(0, 100 - overdue_followups * 10)

    overall = p.score if p else None
    return {
        "overall": overall,
        "breakdown": {
            "icp_clarity": icp_clarity,
            "feedback_volume": feedback_volume,
            "speed_to_contact": contact_rate,
            "conversion_rate": conversion,
            "outreach_quality": outreach_quality,
            "followup_discipline": followup_discipline,
        },
        "metrics": {
            "leads_total": leads_total,
            "messages_sent": msgs_sent,
            "messages_replied": msgs_replied,
            "reply_rate_pct": reply_rate,
            "overdue_followups": overdue_followups,
            "meetings_booked": meetings,
        },
        "total_feedback_events": p.total_feedback_events if p else 0,
    }


@router.get("/learning-notes")
async def learning_notes(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Recent things LeadPilot has learned about this workspace, surfaced as chips."""
    since = datetime.utcnow() - timedelta(days=7)
    q = (
        select(Activity)
        .where(
            Activity.workspace_id == workspace.id,
            Activity.agent_name == "learning_brain",
            Activity.created_at >= since,
        )
        .order_by(Activity.created_at.desc())
        .limit(8)
    )
    rows = (await db.execute(q)).scalars().all()
    return [
        {
            "id": str(a.id),
            "action": a.action,
            "details": a.details or {},
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]


@router.get("/weather")
async def weather(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """A fun daily indicator combining urgent rec count + seasonal context."""
    now = datetime.utcnow()
    today = now.date()

    red = (await db.execute(
        select(func.count(Recommendation.id)).where(
            Recommendation.workspace_id == workspace.id,
            Recommendation.urgency == "red",
            Recommendation.status == "pending",
        )
    )).scalar() or 0
    orange = (await db.execute(
        select(func.count(Recommendation.id)).where(
            Recommendation.workspace_id == workspace.id,
            Recommendation.urgency == "orange",
            Recommendation.status == "pending",
        )
    )).scalar() or 0

    hot = red + orange
    if hot >= 5:
        forecast = "sunny"; emoji = "☀️"
    elif hot >= 2:
        forecast = "partly_sunny"; emoji = "🌤️"
    elif hot >= 1:
        forecast = "cloudy"; emoji = "⛅"
    else:
        forecast = "overcast"; emoji = "☁️"

    season = INDIAN_BUSINESS_CALENDAR[_bucket_for_month(now.month)]

    # 5-day outlook is just a fun render — we don't actually forecast
    outlook = []
    for i in range(5):
        d = today + timedelta(days=i)
        outlook.append({"date": d.isoformat(), "emoji": emoji})

    return {
        "forecast": forecast,
        "emoji": emoji,
        "hot_leads_today": hot,
        "red": red,
        "orange": orange,
        "seasonal_event": season["event"],
        "seasonal_pitch": season["pitch_angle"],
        "weekly_outlook": outlook,
    }


# ----- per-recommendation actions -----

@router.post("/{rec_id}/feedback")
async def feedback(
    rec_id: uuid.UUID,
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    value = (payload.get("feedback") or "").strip().lower()
    allowed = {"thumbs_up", "thumbs_down", "more_like_this", "less_like_this"}
    if value not in allowed:
        raise HTTPException(status_code=400, detail=f"feedback must be one of {sorted(allowed)}")
    loop = FeedbackLoop(db)
    await loop.record_explicit(str(workspace.id), str(rec_id), value)
    return {"status": "recorded"}


@router.post("/{rec_id}/not-now")
async def not_now(
    rec_id: uuid.UUID,
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Snooze. payload = {when: '1_week'|'1_month'|<custom>, condition?: 'when_funding'|'when_hiring'|...}"""
    when = (payload.get("when") or "").lower()
    condition = payload.get("condition")
    deltas = {"1_week": 7, "1_month": 30, "3_months": 90}

    q = select(Recommendation).where(
        Recommendation.id == rec_id,
        Recommendation.workspace_id == workspace.id,
    )
    rec = (await db.execute(q)).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    if when in deltas:
        rec.snoozed_until = datetime.utcnow() + timedelta(days=deltas[when])
    elif condition:
        rec.snoozed_until = datetime.utcnow() + timedelta(days=180)  # cap conditional snooze
    else:
        raise HTTPException(status_code=400, detail="Provide 'when' (1_week|1_month|3_months) or 'condition'")

    rec.snooze_condition = condition
    rec.status = "snoozed"
    await db.commit()

    await FeedbackLoop(db).record_implicit(
        str(workspace.id), "recommendation_snoozed",
        recommendation_id=str(rec_id), meta={"when": when, "condition": condition},
    )
    return {"status": "snoozed", "snoozed_until": rec.snoozed_until.isoformat()}


@router.post("/{rec_id}/accept")
async def accept(
    rec_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Accept the recommendation. If the rec contains lead data and no Lead exists yet,
    create one so the user can act on it from the Leads UI."""
    q = select(Recommendation).where(
        Recommendation.id == rec_id,
        Recommendation.workspace_id == workspace.id,
    )
    rec = (await db.execute(q)).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    if not rec.lead_id:
        data = (rec.signal_data or {}).get("lead") or rec.signal_data or {}
        if isinstance(data, dict) and data.get("full_name"):
            # Find or create a campaign placeholder is too invasive — leave campaign_id as-is.
            # Caller can attach to a campaign separately.
            new_lead = Lead(
                id=uuid.uuid4(),
                campaign_id=uuid.UUID(data.get("campaign_id")) if data.get("campaign_id") else None,
                workspace_id=workspace.id,
                full_name=data.get("full_name") or "Unknown",
                title=data.get("title"),
                company_name=data.get("company_name"),
                email=data.get("email"),
                linkedin_url=data.get("linkedin_url"),
                location=data.get("city") or data.get("location"),
                industry=data.get("industry"),
                source=f"recommendation:{rec.recommendation_type}",
                signals=data.get("signals") or [],
                status=LeadStatus.found,
                raw_data=data,
            )
            # Only attach if there's a campaign to attach to — otherwise skip lead creation
            if new_lead.campaign_id:
                db.add(new_lead)
                rec.lead_id = new_lead.id

    rec.status = "accepted"
    await db.commit()

    await FeedbackLoop(db).record_implicit(
        str(workspace.id), "recommendation_accepted",
        recommendation_id=str(rec_id), lead_id=str(rec.lead_id) if rec.lead_id else None,
    )
    return {"status": "accepted", "lead_id": str(rec.lead_id) if rec.lead_id else None}


@router.post("/{rec_id}/reject")
async def reject(
    rec_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    q = select(Recommendation).where(
        Recommendation.id == rec_id,
        Recommendation.workspace_id == workspace.id,
    )
    rec = (await db.execute(q)).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    rec.status = "rejected"
    await db.commit()
    await FeedbackLoop(db).record_implicit(
        str(workspace.id), "recommendation_rejected",
        recommendation_id=str(rec_id),
    )
    return {"status": "rejected"}


# ----- triggers -----

@router.post("/run-engine")
async def run_engine_now(
    background: BackgroundTasks,
    types: list[str] | None = Body(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Kick off a fresh recommendation cycle as a background task."""
    workspace_id = str(workspace.id)

    async def _job():
        engine = RecommendationEngine()
        try:
            await engine.run_learning_cycle(workspace_id)
            await engine.run_recommendation_cycle(workspace_id, types=types)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Manual engine run failed")

    background.add_task(_job)
    return {"status": "started"}
