"""Add agent_actions (trust ledger) table

Revision ID: 003
Revises: 002
Create Date: 2026-05-31
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSON

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_actions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("workspace_id", UUID(as_uuid=True),
                  sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("agent", sa.String(60), nullable=False),
        sa.Column("action_type", sa.String(60), nullable=False),
        sa.Column("target_type", sa.String(40), nullable=True),
        sa.Column("target_id", UUID(as_uuid=True), nullable=True),
        sa.Column("reasoning", sa.Text, nullable=True),
        sa.Column("payload", JSON, nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="executed", index=True),
        sa.Column("reversible", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now(), index=True),
        sa.Column("reverted_at", sa.DateTime, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("agent_actions")
