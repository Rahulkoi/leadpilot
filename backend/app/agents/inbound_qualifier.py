"""Inbound qualifier — our "Aaron" equivalent.

An inbound signal (form fill, inbound email/WhatsApp reply, chat) is auto-qualified by
the SAME Conviction Engine used for outbound — so inbound and outbound hold the identical
quality bar. Qualified inbounds are routed hot (Recommendation, urgency=red); unqualified
ones are stored with the reason so reps don't waste time.
"""
import logging
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.agents.conviction.engine import ConvictionEngine
from app.agents.conviction.calibrator import Calibrator
from app.models import (
    Campaign, Lead, LeadStatus, Recommendation, UserLearningProfile,
)

logger = logging.getLogger(__name__)


class InboundQualifier:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def qualify(self, workspace_id: str, inbound: dict) -> dict:
        """inbound: {full_name, company_name, email, phone, title, message, source}"""
        ws = uuid.UUID(workspace_id)
        icp = await self._icp_for(workspace_id)

        # Build the single candidate from the inbound payload.
        candidate = {
            "full_name": inbound.get("full_name") or "Unknown",
            "title": inbound.get("title"),
            "company_name": inbound.get("company_name"),
            "email": inbound.get("email"),
            "phone": inbound.get("phone"),
            "location": inbound.get("location"),
            "industry": inbound.get("industry"),
            "source": inbound.get("source") or "inbound",
            # Hand the engine the inbound message as context for evidence gathering.
            "inbound_message": (inbound.get("message") or "")[:1000],
        }

        async def _single_source(_icp, _n):
            return [candidate]

        cal = await Calibrator(self.db).load(workspace_id)
        engine = ConvictionEngine(
            client=ClaudeClient(),
            candidate_source=_single_source,
            calibration=cal,
            # Inbound already raised their hand — don't hard-require a discovered contact.
            require_contact=False,
        )
        result = await engine.run(icp, max_candidates=1)

        qualified = bool(result.qualified)
        dossier = (result.qualified or result.rejected or [None])[0]
        conviction = getattr(dossier, "conviction", 0) if dossier else 0

        # Persist as a Lead so it enters the pipeline (None if no campaign exists yet).
        lead = await self._upsert_lead(ws, inbound, conviction, qualified)
        persisted = lead is not None and lead.campaign_id is not None
        lead_id = lead.id if persisted else None

        # Route: qualified inbound = hot recommendation (act today).
        if qualified:
            self.db.add(Recommendation(
                id=uuid.uuid4(),
                workspace_id=ws,
                lead_id=lead_id,
                recommendation_type="signal_triggered",
                urgency="red",
                title=f"🔥 Inbound: {inbound.get('company_name') or inbound.get('full_name') or 'lead'} qualified",
                explanation=(
                    f"Inbound lead passed the conviction bar ({conviction:.0f}). "
                    f"They raised their hand — respond TODAY."
                ),
                signal_data={"inbound": inbound, "conviction": conviction,
                             "lead": ({"id": str(lead_id)} if lead_id else inbound)},
                score=float(conviction),
                status="pending",
                expires_at=datetime.utcnow() + timedelta(days=2),
            ))
        await self.db.commit()

        return {
            "qualified": qualified,
            "conviction": conviction,
            "threshold": result.threshold,
            "lead_id": str(lead_id) if lead_id else None,
            "why": (None if qualified else (result.why_none or "Did not meet the conviction bar.")),
            "dossier": (dossier.to_dict() if dossier and hasattr(dossier, "to_dict") else None),
        }

    async def _icp_for(self, workspace_id: str) -> str:
        # Prefer the learned/refined ICP; fall back to the most recent campaign's ICP.
        prof = (await self.db.execute(
            select(UserLearningProfile).where(
                UserLearningProfile.workspace_id == uuid.UUID(workspace_id)
            )
        )).scalar_one_or_none()
        if prof and prof.refined_icp:
            import json
            try:
                return json.dumps(prof.refined_icp)
            except Exception:
                pass
        camp = (await self.db.execute(
            select(Campaign).where(Campaign.workspace_id == uuid.UUID(workspace_id))
            .order_by(Campaign.created_at.desc()).limit(1)
        )).scalar_one_or_none()
        return camp.icp_description if camp else "B2B decision makers relevant to our offering."

    async def _upsert_lead(self, ws, inbound: dict, conviction: float, qualified: bool) -> Lead:
        # Match an existing lead by email/phone to avoid duplicates.
        existing = None
        if inbound.get("email"):
            existing = (await self.db.execute(
                select(Lead).where(Lead.workspace_id == ws, Lead.email.ilike(inbound["email"]))
            )).scalar_one_or_none()
        if existing:
            existing.icp_score = max(existing.icp_score or 0, conviction)
            raw = dict(existing.raw_data or {})
            raw["inbound"] = inbound
            existing.raw_data = raw
            return existing  # already has a campaign_id (persisted)

        # Find any campaign to attach to (Lead.campaign_id is NOT NULL).
        camp = (await self.db.execute(
            select(Campaign).where(Campaign.workspace_id == ws)
            .order_by(Campaign.created_at.desc()).limit(1)
        )).scalar_one_or_none()
        lead = Lead(
            id=uuid.uuid4(),
            campaign_id=camp.id if camp else None,
            workspace_id=ws,
            full_name=inbound.get("full_name") or "Inbound lead",
            title=inbound.get("title"),
            company_name=inbound.get("company_name"),
            email=inbound.get("email"),
            phone=inbound.get("phone"),
            location=inbound.get("location"),
            industry=inbound.get("industry"),
            icp_score=conviction,
            source=f"inbound:{inbound.get('source', 'form')}",
            status=LeadStatus.scored if qualified else LeadStatus.found,
            signals=[f"inbound: {(inbound.get('message') or '')[:120]}"] if inbound.get("message") else [],
            raw_data={"inbound": inbound, "conviction": conviction, "qualified": qualified},
        )
        if lead.campaign_id:
            self.db.add(lead)
        return lead
