"""Feedback loop — every action becomes a signal for the learning cycle."""
import uuid
import logging
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FeedbackEvent, Recommendation, UserLearningProfile

logger = logging.getLogger(__name__)


# Outcome → signed weight. Used to compute acceptance rate + score nudges.
IMPLICIT_WEIGHTS = {
    "lead_approved": 1.0,
    "lead_rejected": -1.0,
    "message_approved": 0.5,
    "message_rejected": -0.5,
    "message_replied": 2.0,
    "message_unsubscribed": -2.0,
    "meeting_booked": 5.0,
    "deal_won": 10.0,
    "deal_lost": -3.0,
    "recommendation_clicked": 0.3,
    "recommendation_ignored": -0.2,
    "recommendation_accepted": 1.5,
    "recommendation_rejected": -1.0,
}

EXPLICIT_WEIGHTS = {
    "thumbs_up": 1.0,
    "thumbs_down": -1.0,
    "more_like_this": 1.5,
    "less_like_this": -1.5,
}


class FeedbackLoop:
    """Read + write user feedback signals."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def record_implicit(self, workspace_id: str, event_type: str,
                              recommendation_id: str | None = None,
                              lead_id: str | None = None,
                              meta: dict | None = None) -> None:
        ev = FeedbackEvent(
            id=uuid.uuid4(),
            workspace_id=uuid.UUID(workspace_id),
            recommendation_id=uuid.UUID(recommendation_id) if recommendation_id else None,
            lead_id=uuid.UUID(lead_id) if lead_id else None,
            event_type=event_type,
            implicit=True,
            meta=meta or {},
        )
        self.db.add(ev)
        await self.db.commit()
        await self._bump_profile_counter(workspace_id)

    async def record_explicit(self, workspace_id: str, recommendation_id: str,
                              feedback: str, meta: dict | None = None) -> None:
        # Update the Recommendation row's feedback column too
        rq = select(Recommendation).where(
            Recommendation.id == uuid.UUID(recommendation_id),
            Recommendation.workspace_id == uuid.UUID(workspace_id),
        )
        rec = (await self.db.execute(rq)).scalar_one_or_none()
        if rec:
            rec.feedback = feedback

        ev = FeedbackEvent(
            id=uuid.uuid4(),
            workspace_id=uuid.UUID(workspace_id),
            recommendation_id=uuid.UUID(recommendation_id),
            lead_id=rec.lead_id if rec else None,
            event_type=f"explicit:{feedback}",
            implicit=False,
            meta=meta or {},
        )
        self.db.add(ev)
        await self.db.commit()
        await self._bump_profile_counter(workspace_id)

    async def _bump_profile_counter(self, workspace_id: str) -> None:
        q = select(UserLearningProfile).where(
            UserLearningProfile.workspace_id == uuid.UUID(workspace_id)
        )
        profile = (await self.db.execute(q)).scalar_one_or_none()
        if not profile:
            profile = UserLearningProfile(
                id=uuid.uuid4(),
                workspace_id=uuid.UUID(workspace_id),
                total_feedback_events=0,
            )
            self.db.add(profile)
        profile.total_feedback_events = (profile.total_feedback_events or 0) + 1
        await self.db.commit()

    async def get_learning_summary(self, workspace_id: str) -> dict:
        events_q = select(FeedbackEvent).where(
            FeedbackEvent.workspace_id == uuid.UUID(workspace_id)
        )
        events = list((await self.db.execute(events_q)).scalars().all())

        total = len(events)
        positives = []
        negatives = []
        per_type = {}
        for ev in events:
            etype = ev.event_type
            per_type[etype] = per_type.get(etype, 0) + 1
            w = IMPLICIT_WEIGHTS.get(etype, 0.0)
            if etype.startswith("explicit:"):
                w = EXPLICIT_WEIGHTS.get(etype.split(":", 1)[1], 0.0)
            if w > 0:
                positives.append(ev)
            elif w < 0:
                negatives.append(ev)

        accept_q = select(func.count(Recommendation.id)).where(
            Recommendation.workspace_id == uuid.UUID(workspace_id),
            Recommendation.status == "accepted",
        )
        all_q = select(func.count(Recommendation.id)).where(
            Recommendation.workspace_id == uuid.UUID(workspace_id),
        )
        accepted = (await self.db.execute(accept_q)).scalar() or 0
        total_recs = (await self.db.execute(all_q)).scalar() or 0
        acceptance_rate = (accepted / total_recs) if total_recs else 0.0

        # Pick most/least appreciated rec_type by acceptance count
        per_type_accept_q = select(
            Recommendation.recommendation_type,
            func.count(Recommendation.id),
        ).where(
            Recommendation.workspace_id == uuid.UUID(workspace_id),
            Recommendation.status == "accepted",
        ).group_by(Recommendation.recommendation_type)
        per_type_accept = dict((await self.db.execute(per_type_accept_q)).all())

        per_type_reject_q = select(
            Recommendation.recommendation_type,
            func.count(Recommendation.id),
        ).where(
            Recommendation.workspace_id == uuid.UUID(workspace_id),
            Recommendation.status == "rejected",
        ).group_by(Recommendation.recommendation_type)
        per_type_reject = dict((await self.db.execute(per_type_reject_q)).all())

        most = max(per_type_accept, key=per_type_accept.get) if per_type_accept else None
        least = max(per_type_reject, key=per_type_reject.get) if per_type_reject else None

        confidence = "low" if total < 20 else "medium" if total < 60 else "high"

        return {
            "positive_signals": len(positives),
            "negative_signals": len(negatives),
            "total_feedback_events": total,
            "events_by_type": per_type,
            "recommendation_acceptance_rate": round(acceptance_rate, 3),
            "most_appreciated_rec_type": most,
            "least_appreciated_rec_type": least,
            "learning_confidence": confidence,
        }
