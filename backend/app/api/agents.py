"""Agent control surface — trust config + per-agent endpoints."""
from fastapi import APIRouter, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace
from app.services.trust import get_trust_config, set_trust_config, DEFAULTS
from app.agents.onboarding import OnboardingAgent, is_onboarded
from app.agents.quota_tracker import (
    compute_progress, get_quota_target, set_quota_target,
)
from app.agents.deal_coach import DealCoach
from app.agents.meeting_briefer import MeetingBriefer
from app.agents.reply_coach import ReplyCoach
from app.agents.enricher import LeadEnricher
from app.agents.reactivator import Reactivator
from app.agents.experiment_runner import ExperimentRunner
from app.agents.network_miner import NetworkMiner
from app.agents.self_critic import SelfCritic
from app.agents.autopilot import Autopilot
from app.services.calendar_service import CalendarService

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("/trust-config")
async def read_trust_config(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Current autopilot/trust settings for this workspace."""
    cfg = await get_trust_config(db, str(workspace.id))
    return {"config": cfg, "defaults": DEFAULTS}


@router.put("/trust-config")
async def update_trust_config(
    patch: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    merged = await set_trust_config(db, str(workspace.id), patch)
    return {"config": merged}


# ----- Onboarding (D1) -----

@router.get("/onboarding/status")
async def onboarding_status(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return {"onboarded": await is_onboarded(db, str(workspace.id))}


@router.post("/onboarding")
async def run_onboarding(
    answers: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Take the wizard's 5 answers, bootstrap a clean workspace.

    Expected answers: industry, what_we_sell, target_market, deal_size_inr,
    tone, calendar_link, monthly_meeting_target (all optional but recommended).
    """
    return await OnboardingAgent(db).bootstrap(str(workspace.id), answers)


# ----- Quota tracker (D2) -----

@router.get("/quota")
async def quota_status(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    progress = await compute_progress(db, str(workspace.id))
    target = await get_quota_target(db, str(workspace.id))
    return {"progress": progress, "target": target}


@router.get("/calendar/propose-slots")
async def calendar_propose(
    count: int = 3,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Return N proposed meeting slots that don't clash with the user's Google Calendar."""
    slots = await CalendarService(db).propose_slots(str(workspace.id), count=count)
    # JSON-friendly
    return [
        {
            "start_utc": s["start_utc"].isoformat(),
            "end_utc": s["end_utc"].isoformat(),
            "ist_label": s["ist_label"],
        }
        for s in slots
    ]


@router.post("/autopilot/run")
async def autopilot_run(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Trigger one autopilot pass on demand. Honors trust_config."""
    return await Autopilot(db).run(str(workspace.id))


# ----- Trust ledger -----

@router.get("/ledger")
async def list_ledger(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Every autonomous action taken on this workspace, newest first."""
    from sqlalchemy import select
    from app.models import AgentAction
    rows = (await db.execute(
        select(AgentAction)
        .where(AgentAction.workspace_id == workspace.id)
        .order_by(AgentAction.created_at.desc())
        .limit(min(200, limit))
    )).scalars().all()
    return [
        {
            "id": str(a.id),
            "agent": a.agent,
            "action_type": a.action_type,
            "target_type": a.target_type,
            "target_id": str(a.target_id) if a.target_id else None,
            "reasoning": a.reasoning,
            "payload": a.payload,
            "status": a.status,
            "reversible": a.reversible,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "reverted_at": a.reverted_at.isoformat() if a.reverted_at else None,
        }
        for a in rows
    ]


@router.post("/ledger/{action_id}/revert")
async def revert_ledger_action(
    action_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Undo an autonomous action where possible (un-queue a send, etc.)."""
    from app.services.ledger import revert_action
    return await revert_action(db, str(workspace.id), action_id)


@router.post("/self-critic/run")
async def self_critic_run(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Trigger the weekly self-improvement report (D3) on demand."""
    return await SelfCritic(db).reflect(str(workspace.id))


@router.post("/network-miner/run")
async def network_miner_run(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Manually trigger a network-mining pass (C2). Results land in the warm-intros section."""
    found = await NetworkMiner(db).run(str(workspace.id))
    return {"found": len(found), "candidates": found}


@router.get("/experiments")
async def list_experiments(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await ExperimentRunner(db).list_experiments(str(workspace.id))


@router.post("/experiments/start")
async def start_experiment(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    campaign_id = payload.get("campaign_id")
    if not campaign_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="campaign_id required")
    return await ExperimentRunner(db).start_for_campaign(
        str(workspace.id), campaign_id, payload.get("hypothesis"),
    )


@router.post("/experiments/evaluate")
async def evaluate_experiments(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await ExperimentRunner(db).evaluate(str(workspace.id))


@router.post("/reactivate/run")
async def reactivate_run(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Manually trigger the reactivation cadence for cold leads."""
    return await Reactivator(db).run_for_workspace(str(workspace.id))


@router.post("/enrich/lead/{lead_id}")
async def enrich_lead(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Deep-research a single lead and stash hooks into Lead.raw_data (C1)."""
    return await LeadEnricher(db).enrich(lead_id)


@router.post("/inbound/qualify")
async def inbound_qualify(
    inbound: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Qualify an inbound lead through the SAME Conviction bar as outbound (G6).

    Body: {full_name, company_name, email, phone, title, message, source}
    Qualified inbounds become a red-urgency 'act today' recommendation + a scored lead.
    """
    from app.agents.inbound_qualifier import InboundQualifier
    return await InboundQualifier(db).qualify(str(workspace.id), inbound)


@router.post("/waterfall/lead/{lead_id}")
async def waterfall_lead(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Deterministic contact waterfall (website → pattern → MX) with per-field confidence (G3)."""
    import uuid as _uuid
    from sqlalchemy import select as _select
    from app.models import Lead
    from app.agents.enrichment.waterfall import enrich_contact

    lead = (await db.execute(
        _select(Lead).where(Lead.id == _uuid.UUID(lead_id), Lead.workspace_id == workspace.id)
    )).scalar_one_or_none()
    if not lead:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Lead not found")

    domain = None
    if lead.email and "@" in lead.email:
        domain = lead.email.split("@")[-1]
    result = await enrich_contact(
        full_name=lead.full_name, company_name=lead.company_name,
        company_domain=domain, existing_email=lead.email, existing_phone=lead.phone,
    )

    # Persist + auto-fill empty contact fields when confident enough.
    raw = dict(lead.raw_data or {})
    raw["contact_waterfall"] = result
    lead.raw_data = raw
    best = result["best"]
    fld = result["fields"]
    if not lead.email and best.get("email") and fld["email"]["confidence"] >= 0.8:
        lead.email = best["email"]
    if not lead.phone and best.get("phone") and fld["phone"]["confidence"] >= 0.7:
        lead.phone = best["phone"]
    await db.commit()
    return result


@router.post("/reply-coach")
async def grade_reply(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Grade a user's draft reply (B3). payload = {inbound_reply, user_draft, lead_context?}"""
    return await ReplyCoach(db).grade(
        str(workspace.id),
        payload.get("inbound_reply", ""),
        payload.get("user_draft", ""),
        payload.get("lead_context"),
    )


@router.get("/briefing/meeting/{meeting_id}")
async def meeting_briefing(
    meeting_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Pre-meeting one-pager (B2)."""
    return await MeetingBriefer(db).brief(str(workspace.id), meeting_id)


@router.get("/coach/lead/{lead_id}")
async def coach_lead(
    lead_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Next-move suggestion for a single lead (B1 deal coach)."""
    return await DealCoach(db).coach(str(workspace.id), lead_id)


@router.put("/quota")
async def quota_update(
    target: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    if "target" not in target or not isinstance(target.get("target"), int):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="target field (int) is required")
    target.setdefault("kind", "meetings")
    target.setdefault("period", "monthly")
    saved = await set_quota_target(db, str(workspace.id), target)
    progress = await compute_progress(db, str(workspace.id))
    return {"target": saved, "progress": progress}
