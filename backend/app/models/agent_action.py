"""AgentAction — the Trust Ledger.

Every autonomous action an agent takes on the user's behalf is recorded here with
the REASONING behind it and whether it can be reversed. This is the control surface
that makes buyers comfortable letting AI act on their domain.
"""
import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from app.database import Base


class AgentAction(Base):
    __tablename__ = "agent_actions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"),
                          nullable=False, index=True)

    agent = Column(String(60), nullable=False)        # autopilot, reactivator, conviction, ...
    action_type = Column(String(60), nullable=False)  # auto_approved_message, auto_reply, qualified_lead, ...
    target_type = Column(String(40), nullable=True)   # message, lead, recommendation, meeting
    target_id = Column(UUID(as_uuid=True), nullable=True)

    reasoning = Column(Text, nullable=True)            # WHY the agent did it (human-readable)
    payload = Column(JSON, nullable=True)              # structured detail / before-state for undo

    # executed | reverted | flagged | irreversible
    status = Column(String(20), nullable=False, default="executed", index=True)
    reversible = Column(Boolean, nullable=False, default=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    reverted_at = Column(DateTime, nullable=True)
