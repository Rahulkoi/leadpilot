"""Shared data-loading helpers used by learners and recommenders.

Centralising these so each agent doesn't reinvent the same workspace queries.
Everything filters by workspace_id — multi-tenancy is non-negotiable.
"""
from __future__ import annotations
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Activity, Campaign, Lead, LeadStatus, MeetingRequest, Message,
    MessageStatus, ReplyClassification,
)


def _lead_snapshot(lead: Lead) -> dict:
    return {
        "id": str(lead.id),
        "full_name": lead.full_name,
        "title": lead.title,
        "company_name": lead.company_name,
        "email": lead.email,
        "city": lead.location,
        "industry": lead.industry,
        "icp_score": lead.icp_score,
        "signals": lead.signals or [],
        "status": lead.status.value if lead.status else None,
        "source": lead.source,
        "created_at": lead.created_at.isoformat() if lead.created_at else None,
    }


def _message_snapshot(msg: Message) -> dict:
    return {
        "id": str(msg.id),
        "lead_id": str(msg.lead_id),
        "message_type": msg.message_type.value if msg.message_type else None,
        "subject": msg.subject,
        "body": msg.body,
        "status": msg.status.value if msg.status else None,
        "sent_at": msg.sent_at.isoformat() if msg.sent_at else None,
        "replied_at": msg.replied_at.isoformat() if msg.replied_at else None,
        "reply_classification": (
            msg.reply_classification.value if msg.reply_classification else None
        ),
        "reply_text": msg.reply_text,
    }


async def workspace_leads(db: AsyncSession, workspace_id: str,
                          statuses: list[LeadStatus] | None = None,
                          limit: int | None = None) -> list[Lead]:
    q = select(Lead).where(Lead.workspace_id == uuid.UUID(workspace_id))
    if statuses:
        q = q.where(Lead.status.in_(statuses))
    q = q.order_by(Lead.created_at.desc())
    if limit:
        q = q.limit(limit)
    return list((await db.execute(q)).scalars().all())


async def workspace_messages(db: AsyncSession, workspace_id: str,
                             only_with_outcome: bool = False) -> list[Message]:
    q = select(Message).where(Message.workspace_id == uuid.UUID(workspace_id))
    if only_with_outcome:
        q = q.where(Message.status.in_([
            MessageStatus.sent, MessageStatus.delivered,
            MessageStatus.opened, MessageStatus.replied,
        ]))
    return list((await db.execute(q)).scalars().all())


async def workspace_campaigns(db: AsyncSession, workspace_id: str) -> list[Campaign]:
    q = select(Campaign).where(Campaign.workspace_id == uuid.UUID(workspace_id))
    return list((await db.execute(q)).scalars().all())


async def positive_leads(db: AsyncSession, workspace_id: str) -> list[Lead]:
    """Leads we have a positive signal for: replied positively, met, or qualified-high."""
    leads = await workspace_leads(db, workspace_id)
    out = []
    for lead in leads:
        if lead.status in (LeadStatus.replied, LeadStatus.meeting_booked):
            out.append(lead)
        elif lead.icp_score and lead.icp_score >= 80:
            out.append(lead)
    return out


async def rejected_leads(db: AsyncSession, workspace_id: str) -> list[Lead]:
    leads = await workspace_leads(db, workspace_id)
    return [l for l in leads if l.status == LeadStatus.disqualified]


async def workspace_summary(db: AsyncSession, workspace_id: str) -> dict:
    """One-shot bundle used by most learners + the daily brief."""
    leads = await workspace_leads(db, workspace_id)
    messages = await workspace_messages(db, workspace_id)
    campaigns = await workspace_campaigns(db, workspace_id)
    meetings = list((await db.execute(
        select(MeetingRequest).where(MeetingRequest.workspace_id == uuid.UUID(workspace_id))
    )).scalars().all())

    return {
        "leads": [_lead_snapshot(l) for l in leads],
        "messages": [_message_snapshot(m) for m in messages],
        "campaigns": [{
            "id": str(c.id),
            "name": c.name,
            "icp_description": c.icp_description,
            "status": c.status.value if c.status else None,
        } for c in campaigns],
        "meeting_count": len(meetings),
        "total_leads": len(leads),
        "total_messages": len(messages),
        "lead_objects": leads,
        "message_objects": messages,
    }


async def recent_activity(db: AsyncSession, workspace_id: str, days: int = 30) -> list[dict]:
    since = datetime.utcnow() - timedelta(days=days)
    q = (
        select(Activity)
        .where(Activity.workspace_id == uuid.UUID(workspace_id), Activity.created_at >= since)
        .order_by(Activity.created_at.desc())
    )
    rows = (await db.execute(q)).scalars().all()
    return [{
        "agent_name": a.agent_name,
        "action": a.action,
        "details": a.details,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    } for a in rows]


def truncate_list(items: list[Any], max_items: int = 50) -> list[Any]:
    """Keep prompt context bounded — most recent N items."""
    return items[:max_items]
