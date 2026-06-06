"""Add recommendation engine tables

Revision ID: 002
Revises: 001
Create Date: 2026-05-16
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSON

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "recommendations",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", UUID(as_uuid=True),
                  sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("lead_id", UUID(as_uuid=True),
                  sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recommendation_type", sa.String(40), nullable=False, index=True),
        sa.Column("urgency", sa.String(10), nullable=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("explanation", sa.Text, nullable=True),
        sa.Column("signal_data", JSON, nullable=True),
        sa.Column("score", sa.Float, nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending", index=True),
        sa.Column("snoozed_until", sa.DateTime, nullable=True),
        sa.Column("snooze_condition", sa.String(120), nullable=True),
        sa.Column("feedback", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now(), index=True),
        sa.Column("expires_at", sa.DateTime, nullable=True),
    )

    op.create_table(
        "user_learning_profiles",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", UUID(as_uuid=True),
                  sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
        sa.Column("refined_icp", JSON, nullable=True),
        sa.Column("negative_filters", JSON, nullable=True),
        sa.Column("best_send_times", JSON, nullable=True),
        sa.Column("message_preferences", JSON, nullable=True),
        sa.Column("patterns_discovered", JSON, nullable=True),
        sa.Column("score", sa.Float, nullable=True),
        sa.Column("icp_confidence", sa.Float, nullable=True),
        sa.Column("total_feedback_events", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_learning_run", sa.DateTime, nullable=True),
        sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "feedback_events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", UUID(as_uuid=True),
                  sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("recommendation_id", UUID(as_uuid=True),
                  sa.ForeignKey("recommendations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("lead_id", UUID(as_uuid=True),
                  sa.ForeignKey("leads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(60), nullable=False, index=True),
        sa.Column("implicit", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("metadata", JSON, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now(), index=True),
    )


def downgrade() -> None:
    op.drop_table("feedback_events")
    op.drop_table("user_learning_profiles")
    op.drop_table("recommendations")
