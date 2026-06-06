"""Recommendation, UserLearningProfile, FeedbackEvent — the smart-recommendation tables."""
import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.database import Base


class Recommendation(Base):
    """A single AI-generated recommendation surfaced to the user."""
    __tablename__ = "recommendations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True)

    # lookalike, signal_triggered, warm_intro, seasonal, comeback, adjacent, competitor_lost, expansion
    recommendation_type = Column(String(40), nullable=False, index=True)
    urgency = Column(String(10), nullable=True)  # red, orange, yellow, green
    title = Column(String(500), nullable=False)
    explanation = Column(Text, nullable=True)
    signal_data = Column(JSON, nullable=True)
    score = Column(Float, nullable=True)

    # pending | accepted | rejected | snoozed | expired
    status = Column(String(20), nullable=False, default="pending", index=True)
    snoozed_until = Column(DateTime, nullable=True)
    snooze_condition = Column(String(120), nullable=True)

    # thumbs_up | thumbs_down | more_like_this | less_like_this | null
    feedback = Column(String(40), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=True)


class UserLearningProfile(Base):
    """Per-workspace learned profile — refreshed by the learning cycle."""
    __tablename__ = "user_learning_profiles"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    refined_icp = Column(JSON, nullable=True)
    negative_filters = Column(JSON, nullable=True)
    best_send_times = Column(JSON, nullable=True)
    message_preferences = Column(JSON, nullable=True)
    patterns_discovered = Column(JSON, nullable=True)

    score = Column(Float, nullable=True)          # 0-100, gamified
    icp_confidence = Column(Float, nullable=True) # 0-1
    total_feedback_events = Column(Integer, default=0, nullable=False)

    last_learning_run = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class FeedbackEvent(Base):
    """Every implicit or explicit feedback signal that informs learning."""
    __tablename__ = "feedback_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    recommendation_id = Column(UUID(as_uuid=True), ForeignKey("recommendations.id", ondelete="SET NULL"), nullable=True)
    lead_id = Column(UUID(as_uuid=True), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True)

    # approved, rejected, replied, meeting_booked, deal_won, deal_lost, thumbs_up, ignored, ...
    event_type = Column(String(60), nullable=False, index=True)
    implicit = Column(Boolean, default=True, nullable=False)
    # `metadata` is reserved by SQLAlchemy DeclarativeBase, so use _meta with explicit name
    meta = Column("metadata", JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
