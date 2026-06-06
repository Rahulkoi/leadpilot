"""Master recommendation engine.

Orchestrates the learners (which update UserLearningProfile) and the recommenders (which
write Recommendation rows). Designed to be called from API endpoints AND from the scheduler.
"""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.models import Activity, Lead, Recommendation, UserLearningProfile, WorkspaceSettings
from app.recommendations.learners import (
    ICPRefiner, PatternDetector, RejectionLearner, TimingLearner, MessageLearner,
)
from app.recommendations.recommenders import (
    LookalikeRecommender, SignalTriggeredRecommender, WarmIntroRecommender,
    SeasonalRecommender, ComebackRecommender, AdjacentRecommender,
    CompetitorLostRecommender, ExpansionRecommender,
)
from app.recommendations.scoring import composite_score

logger = logging.getLogger(__name__)


class RecommendationEngine:
    """Orchestrate learners + recommenders end-to-end."""

    def __init__(self, db: AsyncSession | None = None):
        # If no session is passed, we build our own (for scheduler use)
        self._injected_db = db
        self._engine = None
        self._session_factory = None

    # ----- session plumbing -----

    def _session(self):
        if self._injected_db is not None:
            class _Ctx:
                def __init__(self, s): self.s = s
                async def __aenter__(self): return self.s
                async def __aexit__(self, *exc): return False
            return _Ctx(self._injected_db)

        if self._session_factory is None:
            self._engine = create_async_engine(settings.async_database_url, pool_size=5)
            self._session_factory = async_sessionmaker(
                self._engine, class_=AsyncSession, expire_on_commit=False,
            )
        return self._session_factory()

    # ----- learning -----

    async def run_learning_cycle(self, workspace_id: str) -> dict:
        """Run all learners and persist into UserLearningProfile."""
        async with self._session() as db:
            icp = await ICPRefiner().analyze(db, workspace_id)
            patterns = await PatternDetector().detect(db, workspace_id)
            rejection = await RejectionLearner().analyze_rejections(db, workspace_id)
            timing = await TimingLearner().analyze(db, workspace_id)
            messaging = await MessageLearner().analyze(db, workspace_id)

            profile = await _get_or_create_profile(db, workspace_id)
            prev_confidence = profile.icp_confidence or 0.0
            prev_patterns = profile.patterns_discovered or []

            profile.refined_icp = icp.get("real_icp")
            profile.negative_filters = rejection.get("adjusted_filters")
            profile.best_send_times = timing.get("best_send_times")
            profile.message_preferences = messaging
            profile.patterns_discovered = patterns
            profile.icp_confidence = float(icp.get("confidence") or 0.0)
            profile.last_learning_run = datetime.utcnow()
            profile.score = _compute_user_score(db, profile)

            _log_learning_notes(
                db, workspace_id,
                new_patterns=patterns or [],
                old_patterns=prev_patterns or [],
                new_confidence=profile.icp_confidence,
                old_confidence=prev_confidence,
                icp=icp,
            )

            await db.commit()

            return {
                "icp": icp,
                "patterns": patterns,
                "rejection": rejection,
                "timing": timing,
                "messaging": messaging,
            }

    # ----- recommending -----

    async def run_recommendation_cycle(self, workspace_id: str,
                                       types: list[str] | None = None) -> dict[str, list[dict]]:
        """Run all recommenders, score, persist Recommendation rows. Returns per-type lists."""
        async with self._session() as db:
            profile = await _get_or_create_profile(db, workspace_id)
            refined_icp = profile.refined_icp
            negative_filters = profile.negative_filters
            competitors = await _load_competitor_watchlist(db, workspace_id)

            wanted = set(types) if types else None
            jobs = {}

            def maybe(name, coro):
                if wanted is None or name in wanted:
                    jobs[name] = coro

            maybe("lookalike", LookalikeRecommender().recommend(db, workspace_id, refined_icp))
            maybe("signal_triggered", SignalTriggeredRecommender().recommend(db, workspace_id, refined_icp))
            maybe("warm_intro", WarmIntroRecommender().recommend(db, workspace_id, refined_icp))
            maybe("seasonal", SeasonalRecommender().recommend(db, workspace_id, refined_icp))
            maybe("comeback", ComebackRecommender().recommend(db, workspace_id))
            maybe("adjacent", AdjacentRecommender().recommend(db, workspace_id))
            maybe("competitor_lost", CompetitorLostRecommender().recommend(
                db, workspace_id, competitors=competitors, refined_icp=refined_icp))
            maybe("expansion", ExpansionRecommender().recommend(db, workspace_id))

            results = await asyncio.gather(*jobs.values(), return_exceptions=True)
            by_type: dict[str, list[dict]] = {}
            for (name, _), res in zip(jobs.items(), results):
                if isinstance(res, Exception):
                    logger.exception(f"Recommender {name} raised: {res}")
                    by_type[name] = []
                else:
                    by_type[name] = res or []

            # Persist each as a Recommendation row + score them
            for rec_type, items in by_type.items():
                for item in items:
                    _persist(db, workspace_id, rec_type, item, refined_icp, negative_filters)

            await db.commit()
            return by_type


# ----- helpers -----

async def _load_competitor_watchlist(db: AsyncSession, workspace_id: str) -> list[str]:
    """Pull the user's competitor watchlist out of WorkspaceSettings.

    Stored under key 'competitor_watchlist' as a list of strings (names) or a list
    of dicts with at least a 'name' key. Returns an empty list if unset.
    """
    q = select(WorkspaceSettings).where(
        WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
        WorkspaceSettings.key == "competitor_watchlist",
    )
    row = (await db.execute(q)).scalar_one_or_none()
    if not row or not row.value:
        return []
    val = row.value
    if isinstance(val, list):
        out = []
        for entry in val:
            if isinstance(entry, str) and entry.strip():
                out.append(entry.strip())
            elif isinstance(entry, dict):
                name = entry.get("name") or entry.get("competitor")
                if name:
                    out.append(str(name).strip())
        return out
    return []


async def _get_or_create_profile(db: AsyncSession, workspace_id: str) -> UserLearningProfile:
    q = select(UserLearningProfile).where(
        UserLearningProfile.workspace_id == uuid.UUID(workspace_id)
    )
    p = (await db.execute(q)).scalar_one_or_none()
    if p:
        return p
    p = UserLearningProfile(
        id=uuid.uuid4(),
        workspace_id=uuid.UUID(workspace_id),
        total_feedback_events=0,
    )
    db.add(p)
    await db.commit()
    return p


def _compute_user_score(db: AsyncSession, profile: UserLearningProfile) -> float:
    """Simple gamified score, 0-100. Mixes ICP clarity, feedback volume, learning recency."""
    s = 0.0
    s += 30 * (profile.icp_confidence or 0.0)            # 0-30
    s += min(30, (profile.total_feedback_events or 0))   # 0-30
    s += 20 if profile.refined_icp else 0                 # 0-20
    if profile.last_learning_run:
        age_hours = (datetime.utcnow() - profile.last_learning_run).total_seconds() / 3600
        s += max(0, 20 - age_hours / 6)                   # decays over 5 days
    return round(min(100.0, s), 1)


def _persist(db: AsyncSession, workspace_id: str, rec_type: str, item: dict,
             refined_icp: dict | None, negative_filters: dict | None) -> None:
    """Convert one recommender output into a Recommendation row."""
    lead = item.get("lead") or item.get("existing_client") or item
    urgency = item.get("urgency") or _urgency_for_type(rec_type, item)

    # Composite score from heuristics
    signal_age = _approx_signal_age(item.get("signal_date"))
    has_warm_intro = rec_type == "warm_intro"
    scores = composite_score(
        lead if isinstance(lead, dict) else {},
        refined_icp,
        negative_filters,
        urgency_hint=urgency,
        signal_age_days=signal_age,
        has_warm_intro=has_warm_intro,
    )

    title = _title_for(rec_type, item)
    explanation = _explanation_for(rec_type, item, scores)

    db.add(Recommendation(
        id=uuid.uuid4(),
        workspace_id=uuid.UUID(workspace_id),
        lead_id=_extract_existing_lead_id(item),
        recommendation_type=rec_type,
        urgency=urgency,
        title=title,
        explanation=explanation,
        signal_data=_safe_json(item),
        score=scores["composite"],
        status="pending",
        expires_at=_expires_for(rec_type, urgency),
    ))


def _title_for(rec_type: str, item: dict) -> str:
    lead = item.get("lead") or item.get("existing_client") or {}
    co = lead.get("company_name") or item.get("industry") or "Lead"
    if rec_type == "signal_triggered":
        return f"{co} — {item.get('signal', 'signal detected')}"
    if rec_type == "lookalike":
        return f"{co} (lookalike)"
    if rec_type == "comeback":
        return f"{co} — comeback opportunity"
    if rec_type == "warm_intro":
        return f"{co} — warm intro via {item.get('connector', 'your network')}"
    if rec_type == "expansion":
        return f"{co} — upsell: {item.get('upsell_opportunity', 'expansion')}"
    if rec_type == "competitor_lost":
        return f"{co} — competitor weak spot"
    if rec_type == "adjacent":
        return f"New market: {item.get('industry')}"
    if rec_type == "seasonal":
        return f"Season: {item.get('event')}"
    return co


def _explanation_for(rec_type: str, item: dict, scores: dict) -> str:
    why_blocks = []
    for key in ("why_match", "why_now", "why_it_fits", "re_engagement_angle",
                "intro_path", "expansion_signal", "competitor_issue", "pitch_angle"):
        if item.get(key):
            why_blocks.append(item[key])
    why_blocks.append(
        f"Scores → relevance {scores['relevance']}, timing {scores['timing']}, "
        f"effort {scores['effort']}, value {scores['value']} → composite {scores['composite']}."
    )
    return " ".join(why_blocks)


def _extract_existing_lead_id(item: dict) -> uuid.UUID | None:
    raw = (
        (item.get("lead") or {}).get("id")
        or (item.get("existing_client") or {}).get("id")
        or item.get("lead_id")
        or item.get("client_id")
    )
    try:
        return uuid.UUID(raw) if raw else None
    except (ValueError, TypeError):
        return None


def _urgency_for_type(rec_type: str, item: dict) -> str | None:
    if rec_type == "signal_triggered":
        return item.get("urgency") or "orange"
    if rec_type == "comeback":
        return "yellow"
    if rec_type == "competitor_lost":
        return "orange"
    if rec_type == "warm_intro":
        return "yellow"
    if rec_type == "expansion":
        return "green"
    if rec_type == "adjacent":
        return "green"
    if rec_type == "seasonal":
        return "green"
    if rec_type == "lookalike":
        return "green"
    return None


def _expires_for(rec_type: str, urgency: str | None) -> datetime | None:
    if rec_type == "signal_triggered" and urgency == "red":
        return datetime.utcnow() + timedelta(days=3)
    if rec_type == "signal_triggered":
        return datetime.utcnow() + timedelta(days=14)
    if rec_type == "comeback":
        return datetime.utcnow() + timedelta(days=30)
    if rec_type == "competitor_lost":
        return datetime.utcnow() + timedelta(days=21)
    return None


def _approx_signal_age(signal_date: str | None) -> int | None:
    if not signal_date:
        return None
    try:
        dt = datetime.fromisoformat(signal_date.replace("Z", "+00:00"))
        return (datetime.utcnow().replace(tzinfo=dt.tzinfo) - dt).days
    except Exception:
        return None


def _log_learning_notes(db, workspace_id: str, new_patterns: list, old_patterns: list,
                        new_confidence: float, old_confidence: float, icp: dict) -> None:
    """Write an Activity row for genuinely new learning — surfaced as chips on /recommendations."""
    ws_uuid = uuid.UUID(workspace_id)

    def _signature(p):
        if isinstance(p, dict):
            return (p.get("pattern") or p.get("recommendation") or "").strip().lower()
        return ""

    old_sigs = {_signature(p) for p in old_patterns if _signature(p)}

    for p in new_patterns[:3]:
        sig = _signature(p)
        if not sig or sig in old_sigs:
            continue
        db.add(Activity(
            id=uuid.uuid4(),
            workspace_id=ws_uuid,
            agent_name="learning_brain",
            action="pattern_discovered",
            details={
                "pattern": p.get("pattern") if isinstance(p, dict) else str(p),
                "recommendation": p.get("recommendation") if isinstance(p, dict) else None,
                "category": p.get("category") if isinstance(p, dict) else None,
                "confidence": p.get("confidence") if isinstance(p, dict) else None,
                "evidence": p.get("evidence") if isinstance(p, dict) else None,
            },
        ))

    # ICP confidence jumped by 10+ points → also worth telling the user
    if new_confidence and (new_confidence - (old_confidence or 0)) >= 0.10:
        gaps = (icp or {}).get("icp_vs_reality_gaps") or []
        headline = (
            gaps[0].get("recommendation")
            if gaps and isinstance(gaps[0], dict)
            else f"ICP confidence is now {round(new_confidence * 100)}%."
        )
        db.add(Activity(
            id=uuid.uuid4(),
            workspace_id=ws_uuid,
            agent_name="learning_brain",
            action="icp_evolved",
            details={
                "confidence": new_confidence,
                "delta": round(new_confidence - (old_confidence or 0), 3),
                "headline": headline,
                "gaps": gaps[:3],
            },
        ))


def _safe_json(item: dict) -> dict:
    """Strip non-serialisable values; we already pass mostly primitives."""
    try:
        json.dumps(item)
        return item
    except TypeError:
        return {k: v for k, v in item.items() if isinstance(v, (str, int, float, bool, list, dict, type(None)))}
