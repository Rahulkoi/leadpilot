"""DailyBrief — composes the 8:30 AM IST morning digest from existing Recommendations."""
import uuid
import logging
from datetime import datetime, timedelta
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User, Workspace, WorkspaceMember
from app.models import (
    Activity, Lead, MeetingRequest, Message, MessageStatus,
    Recommendation, UserLearningProfile,
)

logger = logging.getLogger(__name__)


class DailyBrief:
    """Pull together everything the user should see when they open the app."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def generate(self, workspace_id: str) -> dict:
        ws_uuid = uuid.UUID(workspace_id)
        now = datetime.utcnow()
        week_ago = now - timedelta(days=7)

        # Greeting + owner name
        owner_q = select(User).join(Workspace, Workspace.owner_id == User.id).where(Workspace.id == ws_uuid)
        owner = (await self.db.execute(owner_q)).scalar_one_or_none()
        name = (owner.full_name.split()[0] if owner and owner.full_name else "there")

        # Pending recs by type
        recs_q = (
            select(Recommendation)
            .where(
                Recommendation.workspace_id == ws_uuid,
                Recommendation.status == "pending",
            )
            .order_by(Recommendation.score.desc().nullslast(), Recommendation.created_at.desc())
        )
        recs = list((await self.db.execute(recs_q)).scalars().all())
        by_type: dict[str, list[Recommendation]] = {}
        for r in recs:
            by_type.setdefault(r.recommendation_type, []).append(r)

        act_today = [_rec_dict(r) for r in by_type.get("signal_triggered", []) if r.urgency in ("red", "orange")][:3]
        lookalikes = [_rec_dict(r) for r in by_type.get("lookalike", [])][:3]
        comebacks = [_rec_dict(r) for r in by_type.get("comeback", [])][:3]
        warm_intros = [_rec_dict(r) for r in by_type.get("warm_intro", [])][:2]
        expansion = [_rec_dict(r) for r in by_type.get("expansion", [])][:2]
        competitor = [_rec_dict(r) for r in by_type.get("competitor_lost", [])][:2]

        adjacent = by_type.get("adjacent", [])
        adjacent_pick = _rec_dict(adjacent[0]) if adjacent else None

        seasonal = by_type.get("seasonal", [])
        seasonal_pick = _rec_dict(seasonal[0]) if seasonal else None

        # Profile-level callouts
        profile_q = select(UserLearningProfile).where(UserLearningProfile.workspace_id == ws_uuid)
        profile = (await self.db.execute(profile_q)).scalar_one_or_none()
        patterns = (profile.patterns_discovered or []) if profile else []
        icp_evolution = _icp_callout(profile)
        pattern_discovered = patterns[0] if patterns else None

        # Weekly stats
        leads_total = (await self.db.execute(
            select(func.count(Lead.id)).where(Lead.workspace_id == ws_uuid, Lead.created_at >= week_ago)
        )).scalar() or 0
        contacted_total = (await self.db.execute(
            select(func.count(Message.id)).where(
                Message.workspace_id == ws_uuid,
                Message.sent_at.isnot(None),
                Message.sent_at >= week_ago,
            )
        )).scalar() or 0
        replied_total = (await self.db.execute(
            select(func.count(Message.id)).where(
                Message.workspace_id == ws_uuid,
                Message.status == MessageStatus.replied,
                Message.replied_at >= week_ago,
            )
        )).scalar() or 0
        meetings_total = (await self.db.execute(
            select(func.count(MeetingRequest.id)).where(
                MeetingRequest.workspace_id == ws_uuid,
                MeetingRequest.created_at >= week_ago,
            )
        )).scalar() or 0
        reply_rate = round(replied_total / contacted_total * 100, 1) if contacted_total else 0.0

        # Streak: count distinct activity days in the last 30
        streak = await _compute_streak(self.db, ws_uuid)

        return {
            "greeting": _greeting(name, now),
            "act_today": act_today,
            "icp_evolution": icp_evolution,
            "pattern_discovered": pattern_discovered,
            "comeback_opportunities": comebacks,
            "adjacent_opportunity": adjacent_pick,
            "lookalike_leads": lookalikes,
            "warm_intros": warm_intros,
            "expansion_alerts": expansion,
            "competitor_alerts": competitor,
            "seasonal": seasonal_pick,
            "weekly_stats": {
                "leads_found": leads_total,
                "contacted": contacted_total,
                "replies": replied_total,
                "reply_rate": reply_rate,
                "meetings": meetings_total,
            },
            "streak": streak,
            "score": profile.score if profile else None,
            "icp_confidence": profile.icp_confidence if profile else None,
            "tip_of_the_day": _tip(profile, patterns),
        }

    async def generate_email_brief(self, workspace_id: str) -> str:
        b = await self.generate(workspace_id)
        lines = [
            b["greeting"],
            "",
            "🔴 ACT TODAY:" if b["act_today"] else "",
        ]
        for r in b["act_today"]:
            lines.append(f"  • {r['title']} — {r.get('explanation','')[:160]}")
        if b["comeback_opportunities"]:
            lines += ["", "🔄 Comebacks:"]
            for r in b["comeback_opportunities"]:
                lines.append(f"  • {r['title']}")
        if b["lookalike_leads"]:
            lines += ["", "🏢 Lookalikes:"]
            for r in b["lookalike_leads"]:
                lines.append(f"  • {r['title']}")
        s = b["weekly_stats"]
        lines += [
            "",
            f"📈 This week: {s['leads_found']} leads · {s['contacted']} contacted · "
            f"{s['replies']} replies ({s['reply_rate']}%) · {s['meetings']} meetings",
        ]
        if b.get("tip_of_the_day"):
            lines += ["", f"💡 {b['tip_of_the_day']}"]
        return "\n".join(l for l in lines if l is not None)

    async def generate_whatsapp_brief(self, workspace_id: str) -> str:
        b = await self.generate(workspace_id)
        top = (b["act_today"] or b["lookalike_leads"] or [])[:3]
        msg = [b["greeting"], "", "Top 3 actions today:"]
        for i, r in enumerate(top, 1):
            msg.append(f"{i}. {r['title']}")
        if not top:
            msg.append("Nothing urgent. Quiet day — good time to review your funnel.")
        return "\n".join(msg)


def _greeting(name: str, now: datetime) -> str:
    hour = (now + timedelta(hours=5, minutes=30)).hour  # IST
    period = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
    return f"Good {period}, {name}. Here's what LeadPilot found for you."


def _icp_callout(profile: UserLearningProfile | None) -> dict | None:
    if not profile or not profile.refined_icp:
        return None
    conf = profile.icp_confidence or 0.0
    if conf < 0.4:
        return None
    return {
        "summary": "Your ICP is taking shape based on your recent behaviour.",
        "confidence": conf,
        "refined_icp": profile.refined_icp,
    }


def _tip(profile: UserLearningProfile | None, patterns: list) -> str | None:
    if patterns:
        first = patterns[0]
        if isinstance(first, dict):
            return first.get("recommendation") or first.get("pattern")
    if profile and (profile.icp_confidence or 0) > 0.6:
        return "Your ICP confidence crossed 60% — switch on auto-send for opener messages."
    return "Approve or reject a few drafted messages to help LeadPilot learn faster."


async def _compute_streak(db: AsyncSession, ws_uuid) -> int:
    """Distinct days with any agent activity in the last 30 days, descending from today."""
    since = datetime.utcnow() - timedelta(days=30)
    rows = (await db.execute(
        select(func.date(Activity.created_at))
        .where(Activity.workspace_id == ws_uuid, Activity.created_at >= since)
        .distinct()
    )).scalars().all()
    if not rows:
        return 0
    days = sorted({r for r in rows}, reverse=True)
    streak = 0
    today = datetime.utcnow().date()
    expected = today
    for d in days:
        if d == expected:
            streak += 1
            expected = expected - timedelta(days=1)
        elif d < expected:
            break
    return streak


def _rec_dict(r: Recommendation) -> dict:
    return {
        "id": str(r.id),
        "lead_id": str(r.lead_id) if r.lead_id else None,
        "type": r.recommendation_type,
        "urgency": r.urgency,
        "title": r.title,
        "explanation": r.explanation,
        "score": r.score,
        "signal_data": r.signal_data,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "expires_at": r.expires_at.isoformat() if r.expires_at else None,
    }
