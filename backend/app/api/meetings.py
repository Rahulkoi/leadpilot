"""Meeting requests + post-meeting smart debrief.

The debrief is a one-tap form the user fills out after a meeting. Each tap becomes a
FeedbackEvent that feeds the learning loop — winning meetings teach LeadPilot what to
target more of; losses teach what to avoid.
"""
import json
import uuid
from datetime import datetime
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace
from app.models import MeetingRequest, MeetingStatus, Lead
from app.recommendations.feedback_loop import FeedbackLoop

router = APIRouter(prefix="/api/meetings", tags=["meetings"])


# Allowed outcomes — keep this list narrow so the UI is one-tap.
OUTCOMES = {
    "interested": "deal_in_progress",      # positive signal
    "thinking": "deal_pending_decision",   # neutral
    "not_a_fit": "deal_lost",              # negative signal
    "competitor": "deal_lost_to_competitor",  # strong negative signal
    "deal_won": "deal_won",                # explicit win
}

# Sub-reasons (optional). Different sets are valid for "interested" vs "not_a_fit"
# but we don't enforce — just record whatever the UI provides.
SUB_REASONS = {
    "interested": ["price", "feature", "case_study", "reference", "timing"],
    "not_a_fit": ["too_expensive", "wrong_timing", "no_need", "using_competitor"],
}


def _meeting_dict(m: MeetingRequest, lead: Lead | None = None) -> dict:
    notes = _parse_notes(m.notes)
    return {
        "id": str(m.id),
        "lead_id": str(m.lead_id),
        "campaign_id": str(m.campaign_id),
        "status": m.status.value if m.status else None,
        "ai_suggested_reply": m.ai_suggested_reply,
        "lead_name": lead.full_name if lead else None,
        "company_name": lead.company_name if lead else None,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "debrief": notes.get("debrief"),
    }


def _parse_notes(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


@router.get("")
async def list_meetings(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    q = (
        select(MeetingRequest)
        .where(MeetingRequest.workspace_id == workspace.id)
        .order_by(MeetingRequest.created_at.desc())
        .limit(100)
    )
    rows = (await db.execute(q)).scalars().all()
    out = []
    for m in rows:
        lead = (await db.execute(select(Lead).where(Lead.id == m.lead_id))).scalar_one_or_none()
        out.append(_meeting_dict(m, lead))
    return out


@router.get("/pending-debrief")
async def pending_debrief(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Meetings that are booked but have no debrief recorded yet."""
    q = (
        select(MeetingRequest)
        .where(
            MeetingRequest.workspace_id == workspace.id,
            MeetingRequest.status == MeetingStatus.booked,
        )
        .order_by(MeetingRequest.created_at.desc())
        .limit(50)
    )
    rows = (await db.execute(q)).scalars().all()
    out = []
    for m in rows:
        notes = _parse_notes(m.notes)
        if notes.get("debrief"):
            continue
        lead = (await db.execute(select(Lead).where(Lead.id == m.lead_id))).scalar_one_or_none()
        out.append(_meeting_dict(m, lead))
    return out


@router.post("/{meeting_id}/debrief")
async def record_debrief(
    meeting_id: uuid.UUID,
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """One-tap debrief — feeds the FeedbackLoop and tags the meeting record."""
    outcome = (payload.get("outcome") or "").lower()
    if outcome not in OUTCOMES:
        raise HTTPException(
            status_code=400,
            detail=f"outcome must be one of {sorted(OUTCOMES)}",
        )
    reason = payload.get("reason")
    note = (payload.get("note") or "").strip() or None

    q = select(MeetingRequest).where(
        MeetingRequest.id == meeting_id,
        MeetingRequest.workspace_id == workspace.id,
    )
    meeting = (await db.execute(q)).scalar_one_or_none()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")

    existing = _parse_notes(meeting.notes)
    existing["debrief"] = {
        "outcome": outcome,
        "reason": reason,
        "note": note,
        "recorded_at": datetime.utcnow().isoformat(),
        "recorded_by": str(user.id),
    }
    meeting.notes = json.dumps(existing)
    # Mark booked if not already — debrief implies the meeting actually happened.
    if meeting.status != MeetingStatus.booked:
        meeting.status = MeetingStatus.booked
    await db.flush()

    # Emit the appropriate feedback signal.
    loop = FeedbackLoop(db)
    event_type = OUTCOMES[outcome]
    await loop.record_implicit(
        str(workspace.id), event_type,
        lead_id=str(meeting.lead_id),
        meta={"meeting_id": str(meeting_id), "reason": reason, "note": note},
    )
    return {"status": "recorded", "outcome": outcome}
