import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Message, MessageStatus, Lead
from app.schemas.message import MessageResponse, message_to_response
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace

router = APIRouter(prefix="/api/messages", tags=["messages"])


@router.get("", response_model=list[MessageResponse])
async def list_messages(
    status: Optional[str] = Query(None),
    campaign_id: Optional[uuid.UUID] = Query(None),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    query = select(Message).where(Message.workspace_id == workspace.id)

    if status:
        try:
            st = MessageStatus(status)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid message status: {status}")
        query = query.where(Message.status == st)
    if campaign_id:
        query = query.where(Message.campaign_id == campaign_id)

    query = query.order_by(Message.created_at.desc()).limit(limit).offset(offset)
    result = await db.execute(query)
    messages = result.scalars().all()

    responses = []
    for m in messages:
        lead_result = await db.execute(select(Lead).where(Lead.id == m.lead_id))
        lead = lead_result.scalar_one_or_none()
        responses.append(
            message_to_response(
                m,
                lead_name=lead.full_name if lead else None,
                company_name=lead.company_name if lead else None,
            )
        )

    return responses


@router.post("/{message_id}/approve")
async def approve_message(
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Message).where(
            Message.id == message_id,
            Message.workspace_id == workspace.id,
        )
    )
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    if message.status != MessageStatus.draft:
        raise HTTPException(status_code=400, detail="Only draft messages can be approved")

    message.status = MessageStatus.approved
    await db.flush()
    await _record_feedback(db, workspace.id, "message_approved", message.lead_id)
    return {"status": "approved"}


@router.post("/{message_id}/reject")
async def reject_message(
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Message).where(
            Message.id == message_id,
            Message.workspace_id == workspace.id,
        )
    )
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    message.status = MessageStatus.rejected
    await db.flush()
    await _record_feedback(db, workspace.id, "message_rejected", message.lead_id)
    return {"status": "rejected"}


@router.get("/{message_id}/suggested-time")
async def suggested_time(
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Next optimal send time (IST) based on learned timing patterns."""
    from app.recommendations.send_time import suggest_send_time

    msg = (await db.execute(
        select(Message).where(
            Message.id == message_id,
            Message.workspace_id == workspace.id,
        )
    )).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")

    return await suggest_send_time(db, str(workspace.id), str(msg.lead_id))


@router.post("/{message_id}/send")
async def send_message(
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Manually send an approved message via Gmail right now."""
    result = await db.execute(
        select(Message).where(
            Message.id == message_id,
            Message.workspace_id == workspace.id,
        )
    )
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    if message.status != MessageStatus.approved:
        raise HTTPException(
            status_code=400,
            detail=f"Only approved messages can be sent (current: {message.status.value})",
        )

    from app.models import MessageChannel
    if message.channel == MessageChannel.whatsapp:
        from app.services.whatsapp_service import WhatsAppService
        ok = await WhatsAppService(db).send_message_record(str(message.id), str(workspace.id))
        if not ok:
            raise HTTPException(status_code=502, detail="WhatsApp send failed (check connection, template, or opt-out)")
    else:
        from app.services.email_service import EmailService
        service = EmailService(db)
        ok = await service.send_pending_message(str(message.id), str(workspace.id))
        if not ok:
            raise HTTPException(status_code=502, detail="Failed to send via Gmail")

    await _record_feedback(db, workspace.id, "message_sent", message.lead_id)
    return {"status": "sent"}


async def _record_feedback(db, workspace_id, event_type, lead_id):
    """Best-effort: drop a FeedbackEvent for the learning loop. Never raise."""
    try:
        from app.recommendations.feedback_loop import FeedbackLoop
        await FeedbackLoop(db).record_implicit(
            str(workspace_id), event_type,
            lead_id=str(lead_id) if lead_id else None,
        )
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Feedback record failed (non-fatal)")
