"""Trust ledger helper — record + revert autonomous agent actions."""
import logging
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AgentAction, Message, MessageStatus, Recommendation

logger = logging.getLogger(__name__)


async def log_action(db: AsyncSession, workspace_id: str, *, agent: str,
                     action_type: str, reasoning: str,
                     target_type: str | None = None, target_id=None,
                     payload: dict | None = None, reversible: bool = True) -> AgentAction:
    """Record an autonomous action. Best-effort; never raises to the caller."""
    try:
        entry = AgentAction(
            id=uuid.uuid4(),
            workspace_id=uuid.UUID(workspace_id) if isinstance(workspace_id, str) else workspace_id,
            agent=agent,
            action_type=action_type,
            target_type=target_type,
            target_id=(uuid.UUID(str(target_id)) if target_id else None),
            reasoning=reasoning,
            payload=payload or {},
            status="executed",
            reversible=reversible,
        )
        db.add(entry)
        await db.commit()
        return entry
    except Exception as e:
        logger.warning(f"Ledger log failed ({action_type}): {e}")
        return None


async def revert_action(db: AsyncSession, workspace_id: str, action_id: str) -> dict:
    """Undo an autonomous action where possible.

    Reversal rules by action_type:
      - auto_approved_message: if the message is still 'approved' (not yet sent), set back
        to 'draft'. If already sent → mark ledger 'flagged' (can't unsend an email).
      - auto_reply: if the reply message is 'approved' (queued), set to 'rejected'.
      - qualified_lead: no destructive change — just mark reverted (informational).
    """
    entry = (await db.execute(
        select(AgentAction).where(
            AgentAction.id == uuid.UUID(action_id),
            AgentAction.workspace_id == uuid.UUID(workspace_id),
        )
    )).scalar_one_or_none()
    if not entry:
        return {"status": "not_found"}
    if entry.status == "reverted":
        return {"status": "already_reverted"}

    outcome = "reverted"
    note = None

    if entry.action_type in ("auto_approved_message", "auto_reply") and entry.target_id:
        msg = (await db.execute(
            select(Message).where(Message.id == entry.target_id)
        )).scalar_one_or_none()
        if msg:
            if msg.status == MessageStatus.approved:
                msg.status = (MessageStatus.draft
                              if entry.action_type == "auto_approved_message"
                              else MessageStatus.rejected)
                note = f"Message set back to {msg.status.value}."
            elif msg.status in (MessageStatus.sent, MessageStatus.delivered, MessageStatus.opened, MessageStatus.replied):
                outcome = "flagged"
                note = "Message was already sent — cannot unsend. Flagged for your review."
            else:
                note = f"Message already in {msg.status.value}; nothing to undo."

    entry.status = outcome
    entry.reverted_at = datetime.utcnow()
    await db.commit()
    return {"status": outcome, "note": note}
