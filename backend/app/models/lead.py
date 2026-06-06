import uuid
import enum
from datetime import datetime
from sqlalchemy import Column, String, Text, Float, DateTime, Enum, ForeignKey, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base


class LeadStatus(str, enum.Enum):
    found = "found"
    researched = "researched"
    scored = "scored"
    outreach_drafted = "outreach_drafted"
    approved = "approved"
    contacted = "contacted"
    replied = "replied"
    meeting_booked = "meeting_booked"
    disqualified = "disqualified"


class Lead(Base):
    __tablename__ = "leads"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campaign_id = Column(UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True)
    full_name = Column(String(255), nullable=False)
    title = Column(String(255), nullable=True)
    company_name = Column(String(255), nullable=True)
    company_info = Column(Text, nullable=True)
    email = Column(String(255), nullable=True)
    linkedin_url = Column(String(512), nullable=True)
    phone = Column(String(50), nullable=True)
    location = Column(String(255), nullable=True)
    industry = Column(String(255), nullable=True)
    icp_score = Column(Float, nullable=True)
    research_summary = Column(Text, nullable=True)
    signals = Column(JSON, nullable=True)
    status = Column(Enum(LeadStatus, native_enum=False), default=LeadStatus.found, nullable=False)
    source = Column(String(255), nullable=True)
    raw_data = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    campaign = relationship("Campaign", back_populates="leads")
    messages = relationship("Message", back_populates="lead", cascade="all, delete-orphan")
    activities = relationship("Activity", back_populates="lead")
    meeting_requests = relationship("MeetingRequest", back_populates="lead")
