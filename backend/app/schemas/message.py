from typing import TYPE_CHECKING, Optional
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel

if TYPE_CHECKING:
    from app.models.message import Message


class MessageResponse(BaseModel):
    id: UUID
    lead_id: UUID
    campaign_id: UUID
    channel: str
    message_type: str
    subject: Optional[str] = None
    body: str
    personalization_notes: Optional[str] = None
    status: str
    sent_at: Optional[datetime] = None
    opened_at: Optional[datetime] = None
    replied_at: Optional[datetime] = None
    reply_classification: Optional[str] = None
    reply_text: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    lead_name: Optional[str] = None
    company_name: Optional[str] = None

    model_config = {"from_attributes": True}


def message_to_response(
    m: "Message",
    lead_name: Optional[str] = None,
    company_name: Optional[str] = None,
) -> MessageResponse:
    """Build API shape from ORM; avoids Enum/__dict__ edge cases with Pydantic."""
    from app.models.message import MessageChannel, MessageType, MessageStatus, ReplyClassification

    def _ev(x, cls):
        if x is None:
            return None
        return x.value if isinstance(x, cls) else x

    return MessageResponse(
        id=m.id,
        lead_id=m.lead_id,
        campaign_id=m.campaign_id,
        channel=_ev(m.channel, MessageChannel),
        message_type=_ev(m.message_type, MessageType),
        subject=m.subject,
        body=m.body,
        personalization_notes=m.personalization_notes,
        status=_ev(m.status, MessageStatus),
        sent_at=m.sent_at,
        opened_at=m.opened_at,
        replied_at=m.replied_at,
        reply_classification=_ev(m.reply_classification, ReplyClassification),
        reply_text=m.reply_text,
        created_at=m.created_at,
        updated_at=m.updated_at,
        lead_name=lead_name,
        company_name=company_name,
    )
