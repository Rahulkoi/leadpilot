import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, cast, Date
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    Lead, Campaign, Message, Activity, MeetingRequest,
    MessageStatus, LeadStatus, ReplyClassification,
)
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
async def overview_stats(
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

    emails_sent = (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == w_id,
            Message.status.in_([MessageStatus.sent, MessageStatus.delivered,
                                MessageStatus.opened, MessageStatus.replied]),
        )
    )).scalar() or 0

    replies_received = (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == w_id,
            Message.status == MessageStatus.replied,
        )
    )).scalar() or 0

    positive_replies = (await db.execute(
        select(func.count(Message.id)).where(
            Message.workspace_id == w_id,
            Message.reply_classification.in_([
                ReplyClassification.interested,
                ReplyClassification.question,
            ]),
        )
    )).scalar() or 0

    meetings_booked = (await db.execute(
        select(func.count(MeetingRequest.id)).where(
            MeetingRequest.workspace_id == w_id,
        )
    )).scalar() or 0

    reply_rate = round((replies_received / emails_sent * 100), 1) if emails_sent > 0 else 0
    conversion_rate = round((meetings_booked / total_leads * 100), 1) if total_leads > 0 else 0

    return {
        "total_leads": total_leads,
        "total_campaigns": total_campaigns,
        "emails_sent": emails_sent,
        "replies_received": replies_received,
        "reply_rate": reply_rate,
        "positive_replies": positive_replies,
        "meetings_booked": meetings_booked,
        "conversion_rate": conversion_rate,
    }


@router.get("/funnel/{campaign_id}")
async def campaign_funnel(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    w_id = workspace.id

    async def count_status(statuses):
        result = await db.execute(
            select(func.count(Lead.id)).where(
                Lead.campaign_id == campaign_id,
                Lead.workspace_id == w_id,
                Lead.status.in_(statuses),
            )
        )
        return result.scalar() or 0

    found = await count_status([s for s in LeadStatus])
    researched = await count_status([
        LeadStatus.researched, LeadStatus.scored, LeadStatus.outreach_drafted,
        LeadStatus.approved, LeadStatus.contacted, LeadStatus.replied,
        LeadStatus.meeting_booked,
    ])
    qualified_result = await db.execute(
        select(func.count(Lead.id)).where(
            Lead.campaign_id == campaign_id,
            Lead.workspace_id == w_id,
            Lead.icp_score >= 60,
        )
    )
    qualified = qualified_result.scalar() or 0
    contacted = await count_status([LeadStatus.contacted, LeadStatus.replied, LeadStatus.meeting_booked])
    replied = await count_status([LeadStatus.replied, LeadStatus.meeting_booked])
    meeting_booked = await count_status([LeadStatus.meeting_booked])

    return {
        "found": found,
        "researched": researched,
        "qualified": qualified,
        "contacted": contacted,
        "replied": replied,
        "meeting_booked": meeting_booked,
    }


@router.get("/timeline")
async def activity_timeline(
    days: int = Query(30, le=90),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    since = datetime.utcnow() - timedelta(days=days)

    # Leads found per day
    lead_result = await db.execute(
        select(
            cast(Lead.created_at, Date).label("date"),
            func.count(Lead.id).label("count"),
        )
        .where(Lead.workspace_id == workspace.id, Lead.created_at >= since)
        .group_by(cast(Lead.created_at, Date))
        .order_by(cast(Lead.created_at, Date))
    )
    leads_by_day = {str(r.date): r.count for r in lead_result}

    # Messages sent per day
    msg_result = await db.execute(
        select(
            cast(Message.sent_at, Date).label("date"),
            func.count(Message.id).label("count"),
        )
        .where(
            Message.workspace_id == workspace.id,
            Message.sent_at.isnot(None),
            Message.sent_at >= since,
        )
        .group_by(cast(Message.sent_at, Date))
        .order_by(cast(Message.sent_at, Date))
    )
    msgs_by_day = {str(r.date): r.count for r in msg_result}

    # Build timeline
    timeline = []
    for i in range(days):
        date = (datetime.utcnow() - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
        timeline.append({
            "date": date,
            "leads_found": leads_by_day.get(date, 0),
            "emails_sent": msgs_by_day.get(date, 0),
        })

    return timeline


@router.get("/reply-breakdown")
async def reply_breakdown(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = {}
    for classification in ReplyClassification:
        count = (await db.execute(
            select(func.count(Message.id)).where(
                Message.workspace_id == workspace.id,
                Message.reply_classification == classification,
            )
        )).scalar() or 0
        result[classification.value] = count

    return result
