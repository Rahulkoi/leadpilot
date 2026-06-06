import uuid
import enum
from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, Enum, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base


class MessageChannel(str, enum.Enum):
    email = "email"
    linkedin = "linkedin"
    whatsapp = "whatsapp"


class MessageType(str, enum.Enum):
    opener = "opener"
    followup_1 = "followup_1"
    followup_2 = "followup_2"
    followup_3 = "followup_3"
    reply = "reply"


class MessageStatus(str, enum.Enum):
    draft = "draft"
    approved = "approved"
    sent = "sent"
    delivered = "delivered"
    opened = "opened"
    replied = "replied"
    bounced = "bounced"
    rejected = "rejected"


class ReplyClassification(str, enum.Enum):
    interested = "interested"
    objection = "objection"
    not_now = "not_now"
    unsubscribe = "unsubscribe"
    out_of_office = "out_of_office"
    wrong_person = "wrong_person"
    question = "question"


class Message(Base):
    __tablename__ = "messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True)
    channel = Column(Enum(MessageChannel, native_enum=False), default=MessageChannel.email, nullable=False)
    message_type = Column(Enum(MessageType, native_enum=False), default=MessageType.opener, nullable=False)
    subject = Column(String(500), nullable=True)
    body = Column(Text, nullable=False)
    personalization_notes = Column(Text, nullable=True)
    status = Column(Enum(MessageStatus, native_enum=False), default=MessageStatus.draft, nullable=False)
    sent_at = Column(DateTime, nullable=True)
    opened_at = Column(DateTime, nullable=True)
    replied_at = Column(DateTime, nullable=True)
    reply_classification = Column(Enum(ReplyClassification, native_enum=False), nullable=True)
    reply_text = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    lead = relationship("Lead", back_populates="messages")
    campaign = relationship("Campaign", back_populates="messages")
