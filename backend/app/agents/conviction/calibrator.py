"""Self-learning calibrator — adjusts the quality bar + criterion weights from outcomes.

State lives in WorkspaceSettings under key 'conviction_calibration':
{
  "threshold": float,                  # the conviction bar (default 65)
  "criterion_weights": {key: float},   # learned per-criterion importance
  "stats": {"qualified": int, "approved": int, "rejected": int, "replied": int, "met": int},
  "updated_at": iso
}

Learning logic (pure, deterministic given inputs — so it's testable):
- If the user REJECTS leads we qualified → we were too loose → raise threshold.
- If the user APPROVES/REPLIES/MEETS leads we qualified → we were right → can ease slightly.
- Criteria that appear (proven) in approved/converted leads gain weight; criteria that
  appear in rejected leads lose weight.
The DB layer is optional: pure functions do the math; an async wrapper persists.
"""
import logging
import uuid
from datetime import datetime

logger = logging.getLogger(__name__)

DEFAULT_THRESHOLD = 65.0
MIN_THRESHOLD = 40.0
MAX_THRESHOLD = 90.0
SETTINGS_KEY = "conviction_calibration"


def default_calibration() -> dict:
    return {
        "threshold": DEFAULT_THRESHOLD,
        "criterion_weights": {},
        "stats": {"qualified": 0, "approved": 0, "rejected": 0, "replied": 0, "met": 0},
        "updated_at": datetime.utcnow().isoformat(),
    }


def apply_outcome(calibration: dict, outcome: str,
                  proven_criteria: list[str] | None = None) -> dict:
    """Pure function: return a NEW calibration dict after one outcome.

    outcome ∈ {"approved","rejected","replied","met","qualified"}.
    proven_criteria: the criterion keys that had strong evidence on that lead.
    """
    cal = _normalise(calibration)
    stats = cal["stats"]
    weights = cal["criterion_weights"]
    threshold = cal["threshold"]
    proven = proven_criteria or []

    if outcome == "qualified":
        stats["qualified"] += 1

    elif outcome == "rejected":
        stats["rejected"] += 1
        # We surfaced something the user didn't want → tighten.
        threshold = min(MAX_THRESHOLD, threshold + 2.5)
        # The criteria that "justified" this bad lead were misleading → down-weight.
        for k in proven:
            weights[k] = max(0.2, weights.get(k, 1.0) - 0.15)

    elif outcome in ("approved", "replied", "met"):
        stats[{"approved": "approved", "replied": "replied", "met": "met"}[outcome]] += 1
        # We were right. Strong positive signals let us relax the bar a touch.
        ease = {"approved": 0.5, "replied": 1.0, "met": 1.5}[outcome]
        threshold = max(MIN_THRESHOLD, threshold - ease)
        # Criteria present on winners become more important.
        bump = {"approved": 0.05, "replied": 0.1, "met": 0.2}[outcome]
        for k in proven:
            weights[k] = min(3.0, weights.get(k, 1.0) + bump)

    cal["threshold"] = round(max(MIN_THRESHOLD, min(MAX_THRESHOLD, threshold)), 1)
    cal["criterion_weights"] = weights
    cal["stats"] = stats
    cal["updated_at"] = datetime.utcnow().isoformat()
    return cal


def weighted_criteria(criteria, calibration: dict):
    """Apply learned weights onto a fresh criteria list (returns the same objects mutated)."""
    cal = _normalise(calibration)
    weights = cal["criterion_weights"]
    for c in criteria:
        if c.key in weights:
            c.weight = float(weights[c.key])
    return criteria


def _normalise(calibration: dict | None) -> dict:
    base = default_calibration()
    if not isinstance(calibration, dict):
        return base
    out = {**base, **calibration}
    out["stats"] = {**base["stats"], **(calibration.get("stats") or {})}
    out["criterion_weights"] = dict(calibration.get("criterion_weights") or {})
    try:
        out["threshold"] = float(out["threshold"])
    except (TypeError, ValueError):
        out["threshold"] = DEFAULT_THRESHOLD
    return out


# ---------- DB-backed wrapper (optional) ----------

class Calibrator:
    """Async persistence around the pure functions. Requires a DB session."""

    def __init__(self, db):
        self.db = db

    async def load(self, workspace_id: str) -> dict:
        from sqlalchemy import select
        from app.models import WorkspaceSettings
        row = (await self.db.execute(
            select(WorkspaceSettings).where(
                WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
                WorkspaceSettings.key == SETTINGS_KEY,
            )
        )).scalar_one_or_none()
        return _normalise(row.value if row else None)

    async def save(self, workspace_id: str, calibration: dict) -> dict:
        from sqlalchemy import select
        from app.models import WorkspaceSettings
        row = (await self.db.execute(
            select(WorkspaceSettings).where(
                WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
                WorkspaceSettings.key == SETTINGS_KEY,
            )
        )).scalar_one_or_none()
        if row:
            row.value = calibration
        else:
            self.db.add(WorkspaceSettings(
                id=uuid.uuid4(),
                workspace_id=uuid.UUID(workspace_id),
                key=SETTINGS_KEY,
                value=calibration,
            ))
        await self.db.commit()
        return calibration

    async def record_outcome(self, workspace_id: str, outcome: str,
                             proven_criteria: list[str] | None = None) -> dict:
        cal = await self.load(workspace_id)
        cal = apply_outcome(cal, outcome, proven_criteria)
        return await self.save(workspace_id, cal)
