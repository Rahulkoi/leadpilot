"""Quota tracker — monitors progress against the user's monthly target and nudges.

Target shape (stored under WorkspaceSettings.key='quota_target'):
{
  "period": "monthly",
  "kind": "meetings" | "deals_won" | "revenue_inr",
  "target": int
}
"""
import calendar
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    FeedbackEvent, Lead, LeadStatus, MeetingRequest, WorkspaceSettings,
)


async def get_quota_target(db: AsyncSession, workspace_id: str) -> dict | None:
    q = select(WorkspaceSettings).where(
        WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
        WorkspaceSettings.key == "quota_target",
    )
    row = (await db.execute(q)).scalar_one_or_none()
    return row.value if row else None


async def set_quota_target(db: AsyncSession, workspace_id: str, target: dict) -> dict:
    q = select(WorkspaceSettings).where(
        WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
        WorkspaceSettings.key == "quota_target",
    )
    row = (await db.execute(q)).scalar_one_or_none()
    if row:
        row.value = target
    else:
        db.add(WorkspaceSettings(
            id=uuid.uuid4(),
            workspace_id=uuid.UUID(workspace_id),
            key="quota_target",
            value=target,
        ))
    await db.commit()
    return target


async def compute_progress(db: AsyncSession, workspace_id: str) -> dict:
    """Return a self-contained progress + nudge payload for the dashboard widget."""
    target = await get_quota_target(db, workspace_id)
    if not target or not target.get("target"):
        return {
            "has_target": False,
            "nudge": "Set a monthly target so LeadPilot can pace your outreach.",
        }

    ws = uuid.UUID(workspace_id)
    period_start, period_end = _month_window(datetime.utcnow())
    kind = target.get("kind", "meetings")
    goal = int(target["target"])

    if kind == "meetings":
        actual = (await db.execute(
            select(func.count(MeetingRequest.id)).where(
                MeetingRequest.workspace_id == ws,
                MeetingRequest.created_at >= period_start,
                MeetingRequest.created_at < period_end,
            )
        )).scalar() or 0
    elif kind == "deals_won":
        # No deals table — use the FeedbackEvent we emit from the post-meeting debrief.
        actual = (await db.execute(
            select(func.count(FeedbackEvent.id)).where(
                FeedbackEvent.workspace_id == ws,
                FeedbackEvent.event_type == "deal_won",
                FeedbackEvent.created_at >= period_start,
                FeedbackEvent.created_at < period_end,
            )
        )).scalar() or 0
    elif kind == "revenue_inr":
        # No deal-value column yet — fall back to meetings * average deal size from onboarding.
        meetings = (await db.execute(
            select(func.count(MeetingRequest.id)).where(
                MeetingRequest.workspace_id == ws,
                MeetingRequest.created_at >= period_start,
                MeetingRequest.created_at < period_end,
            )
        )).scalar() or 0
        # Pull avg deal size from onboarding answers if present
        ans_row = (await db.execute(
            select(WorkspaceSettings).where(
                WorkspaceSettings.workspace_id == ws,
                WorkspaceSettings.key == "onboarding_answers",
            )
        )).scalar_one_or_none()
        avg_deal = 0
        if ans_row and isinstance(ans_row.value, dict):
            try:
                avg_deal = int(ans_row.value.get("deal_size_inr") or 0)
            except (TypeError, ValueError):
                avg_deal = 0
        # Assume a 25% close rate on meetings as a heuristic
        actual = round(meetings * avg_deal * 0.25)
    else:
        actual = 0

    pct = round(100 * actual / goal) if goal else 0
    days_in_month = (period_end - period_start).days
    days_elapsed = max(1, (datetime.utcnow() - period_start).days)
    days_left = max(0, days_in_month - days_elapsed)
    pace_pct = round(100 * days_elapsed / days_in_month)

    # On-track if you've covered (days_elapsed / days_in_month) of the goal
    ratio = (pct / pace_pct) if pace_pct else 0
    if ratio >= 1.1:
        status = "ahead"
        nudge = "You're ahead of pace — protect your wins, keep quality high."
    elif ratio >= 0.85:
        status = "on_track"
        nudge = "On pace. Keep your daily outreach steady."
    elif ratio >= 0.5:
        status = "behind"
        nudge = f"Behind by ~{round((pace_pct - pct))}pp. Add 30 min of outreach today, or approve 5 more recommendations."
    else:
        status = "at_risk"
        nudge = "At risk of missing target. Refresh recommendations now and approve the top 5 — that's the fastest path back."

    # Suggested daily run-rate to hit goal
    remaining = max(0, goal - actual)
    daily_pace = round(remaining / max(1, days_left), 2) if days_left else remaining

    return {
        "has_target": True,
        "kind": kind,
        "target": goal,
        "actual": actual,
        "percent_complete": pct,
        "pace_percent_through_month": pace_pct,
        "days_left": days_left,
        "status": status,
        "nudge": nudge,
        "suggested_daily_runrate": daily_pace,
    }


def _month_window(now: datetime) -> tuple[datetime, datetime]:
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last_day = calendar.monthrange(start.year, start.month)[1]
    end = start.replace(day=last_day) + timedelta(days=1)
    return start, end
