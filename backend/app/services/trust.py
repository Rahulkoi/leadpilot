"""Trust settings — per-workspace knobs that decide when agents act autonomously.

Stored under WorkspaceSettings.key == 'trust_config' as JSON. Read in many places
(sequence runner, reply classifier, snooze monitor, autopilot orchestrator) so we
centralise the schema + defaults here.
"""
import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import WorkspaceSettings

DEFAULTS = {
    # Top-level kill switch — if false, no autopilot action regardless of sub-toggles.
    "enabled": False,
    # Sending drafted messages without human approval.
    "auto_send": False,
    "auto_send_min_icp_score": 75,
    "auto_send_min_workspace_score": 60,
    # Auto-replying to inbound replies (only for safe categories).
    "auto_reply": False,
    "auto_reply_categories": ["positive", "neutral"],
    # Auto-booking meetings on positive reply (requires Google Calendar OAuth).
    "auto_book_meetings": False,
    # Auto-snoozing recommendations the user has been ignoring.
    "auto_snooze_rejections": True,
    # Auto-running A/B experiments and picking winners.
    "auto_experiments": True,
    # Auto-enriching new leads via background agent.
    "auto_enrichment": True,
    # Auto-running reactivation cadence on cold leads.
    "auto_reactivation": False,
}


async def get_trust_config(db: AsyncSession, workspace_id: str) -> dict:
    """Return the workspace's trust config merged with defaults."""
    q = select(WorkspaceSettings).where(
        WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
        WorkspaceSettings.key == "trust_config",
    )
    row = (await db.execute(q)).scalar_one_or_none()
    stored = (row.value if row else {}) or {}
    return {**DEFAULTS, **(stored if isinstance(stored, dict) else {})}


async def set_trust_config(db: AsyncSession, workspace_id: str, patch: dict) -> dict:
    """Merge `patch` into the stored config and return the new effective config."""
    q = select(WorkspaceSettings).where(
        WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
        WorkspaceSettings.key == "trust_config",
    )
    row = (await db.execute(q)).scalar_one_or_none()
    current = (row.value if row else {}) or {}
    if not isinstance(current, dict):
        current = {}
    # Whitelist patch keys so the API can't store arbitrary garbage.
    allowed = set(DEFAULTS.keys())
    cleaned = {k: v for k, v in patch.items() if k in allowed}
    merged = {**current, **cleaned}
    if row:
        row.value = merged
    else:
        db.add(WorkspaceSettings(
            id=uuid.uuid4(),
            workspace_id=uuid.UUID(workspace_id),
            key="trust_config",
            value=merged,
        ))
    await db.commit()
    return {**DEFAULTS, **merged}


def should_auto_send(config: dict, lead_icp_score: float | None, workspace_score: float | None) -> bool:
    """Decide if a drafted message can be sent without human approval."""
    if not config.get("enabled") or not config.get("auto_send"):
        return False
    if lead_icp_score is None or lead_icp_score < config.get("auto_send_min_icp_score", 75):
        return False
    if workspace_score is None or workspace_score < config.get("auto_send_min_workspace_score", 60):
        return False
    return True


def should_auto_reply(config: dict, reply_category: str) -> bool:
    if not config.get("enabled") or not config.get("auto_reply"):
        return False
    allowed = set(config.get("auto_reply_categories") or [])
    return reply_category in allowed


def should_auto_book(config: dict) -> bool:
    return bool(config.get("enabled") and config.get("auto_book_meetings"))


def should_auto_enrich(config: dict) -> bool:
    return bool(config.get("enabled") and config.get("auto_enrichment"))


def should_auto_reactivate(config: dict) -> bool:
    return bool(config.get("enabled") and config.get("auto_reactivation"))


def should_auto_experiment(config: dict) -> bool:
    return bool(config.get("enabled") and config.get("auto_experiments"))
