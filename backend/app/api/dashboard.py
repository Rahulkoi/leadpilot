from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    Lead, Campaign, Message, Activity, MeetingRequest,
    MessageStatus, LeadStatus, CampaignStatus,
)
from app.schemas.activity import ActivityResponse
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    w_id = workspace.id

    total_leads = (await db.execute(
        select(func.count(Lead.id)).where(Lead.workspace_id == w_id)
    )).scalar() or 0

    total_campaigns = (await db.execute(
        select(func.count(Campaign.id)).where(Campaign.workspace_id == w_id)
    )).scalar() or 0

    messages_drafted = (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == w_id,
            Message.status == MessageStatus.draft,
        )
    )).scalar() or 0

    messages_sent = (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == w_id,
            Message.status.in_([MessageStatus.sent, MessageStatus.delivered, MessageStatus.opened]),
        )
    )).scalar() or 0

    replies = (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == w_id,
            Message.status == MessageStatus.replied,
        )
    )).scalar() or 0

    meetings = (await db.execute(
        select(func.count(MeetingRequest.id)).where(
            MeetingRequest.workspace_id == w_id,
        )
    )).scalar() or 0

    active_sequences = (await db.execute(
        select(func.count(Campaign.id)).where(
            Campaign.workspace_id == w_id,
            Campaign.status.in_([CampaignStatus.active, CampaignStatus.finding_leads,
                                  CampaignStatus.researching, CampaignStatus.drafting]),
        )
    )).scalar() or 0

    reply_rate = round((replies / messages_sent * 100), 1) if messages_sent > 0 else 0

    return {
        "total_leads": total_leads,
        "total_campaigns": total_campaigns,
        "messages_drafted": messages_drafted,
        "messages_sent": messages_sent,
        "replies": replies,
        "reply_rate": reply_rate,
        "meetings_booked": meetings,
        "active_sequences": active_sequences,
    }


@router.get("/activity", response_model=list[ActivityResponse])
async def get_recent_activity(
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Activity)
        .where(Activity.workspace_id == workspace.id)
        .order_by(Activity.created_at.desc())
        .limit(limit)
    )
    activities = result.scalars().all()
    return [ActivityResponse.model_validate(a) for a in activities]
