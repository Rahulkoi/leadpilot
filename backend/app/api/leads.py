import csv
import io
import uuid
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Lead, Activity, Message, LeadStatus, MeetingRequest
from app.schemas.lead import LeadResponse, LeadDetail
from app.schemas.message import message_to_response
from app.schemas.activity import ActivityResponse
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace


class BulkActionRequest(BaseModel):
    lead_ids: List[uuid.UUID]
    action: str  # "disqualify", "archive", "contacted"

router = APIRouter(prefix="/api/leads", tags=["leads"])


@router.get("", response_model=list[LeadResponse])
async def list_leads(
    campaign_id: Optional[uuid.UUID] = Query(None),
    status: Optional[str] = Query(None),
    min_score: Optional[float] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    query = select(Lead).where(Lead.workspace_id == workspace.id)

    if campaign_id:
        query = query.where(Lead.campaign_id == campaign_id)
    if status:
        try:
            status_enum = LeadStatus(status)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid lead status: {status}")
        query = query.where(Lead.status == status_enum)
    if min_score is not None:
        query = query.where(Lead.icp_score >= min_score)
    if search:
        query = query.where(
            Lead.full_name.ilike(f"%{search}%") |
            Lead.company_name.ilike(f"%{search}%") |
            Lead.email.ilike(f"%{search}%")
        )

    query = query.order_by(Lead.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    leads = result.scalars().all()

    return [LeadResponse.model_validate(l) for l in leads]


@router.get("/{lead_id}")
async def get_lead(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Lead).where(Lead.id == lead_id, Lead.workspace_id == workspace.id)
    )
    lead = result.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    # Get messages
    msg_result = await db.execute(
        select(Message).where(Message.lead_id == lead_id).order_by(Message.created_at)
    )
    messages = msg_result.scalars().all()

    # Get activities
    act_result = await db.execute(
        select(Activity).where(Activity.lead_id == lead_id).order_by(Activity.created_at.desc())
    )
    activities = act_result.scalars().all()

    # Get meeting requests (for pre-meeting briefing card)
    meet_result = await db.execute(
        select(MeetingRequest)
        .where(MeetingRequest.lead_id == lead_id)
        .order_by(MeetingRequest.created_at.desc())
    )
    meetings = meet_result.scalars().all()

    return {
        "lead": LeadDetail.model_validate(lead),
        "messages": [
            message_to_response(m, lead_name=lead.full_name, company_name=lead.company_name)
            for m in messages
        ],
        "activities": [ActivityResponse.model_validate(a) for a in activities],
        "meetings": [
            {
                "id": str(m.id),
                "status": m.status.value if m.status else None,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in meetings
        ],
    }


@router.get("/{lead_id}/predict")
async def predict_lead(
    lead_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Predict conversion probability + expected timeline from similar past leads."""
    from app.recommendations.deal_predictor import predict_deal

    result = await db.execute(
        select(Lead).where(Lead.id == lead_id, Lead.workspace_id == workspace.id)
    )
    lead = result.scalar_one_or_none()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return await predict_deal(db, str(workspace.id), lead)


@router.get("/export/csv")
async def export_leads_csv(
    campaign_id: Optional[uuid.UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Export leads as CSV file."""
    query = select(Lead).where(Lead.workspace_id == workspace.id)
    if campaign_id:
        query = query.where(Lead.campaign_id == campaign_id)
    query = query.order_by(Lead.created_at.desc())
    result = await db.execute(query)
    leads = result.scalars().all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Name", "Title", "Company", "Email", "Phone", "Location", "Score", "Status", "Source"])
    for l in leads:
        writer.writerow([
            l.full_name, l.title, l.company_name, l.email or "",
            l.phone or "", l.location or "",
            str(round(l.icp_score)) if l.icp_score else "",
            l.status.value if l.status else "",
            l.source or "",
        ])

    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=leadpilot-leads.csv"},
    )


@router.post("/bulk-action")
async def bulk_action(
    data: BulkActionRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Perform a bulk action on selected leads."""
    action_map = {
        "disqualify": LeadStatus.disqualified,
        "contacted": LeadStatus.contacted,
    }
    if data.action not in action_map and data.action != "archive":
        raise HTTPException(status_code=400, detail=f"Invalid action: {data.action}")

    result = await db.execute(
        select(Lead).where(
            Lead.id.in_(data.lead_ids),
            Lead.workspace_id == workspace.id,
        )
    )
    leads = result.scalars().all()

    if data.action == "archive":
        for lead in leads:
            lead.status = LeadStatus.disqualified
    else:
        target_status = action_map[data.action]
        for lead in leads:
            lead.status = target_status

    await db.flush()

    # Self-learning hook: feed the Conviction calibrator when the user disqualifies
    # leads the engine had qualified. Best-effort, never blocks the action.
    if data.action in ("disqualify", "archive"):
        try:
            from app.agents.conviction.calibrator import Calibrator
            cal = Calibrator(db)
            for lead in leads:
                if lead.source == "conviction_engine" and isinstance(lead.raw_data, dict):
                    proven = (lead.raw_data.get("conviction") or {}).get("matched_criteria") or []
                    await cal.record_outcome(str(workspace.id), "rejected", proven)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Conviction calibration hook failed (non-fatal)")

    return {"updated": len(leads)}
