"""Conviction Engine API — evidence-gated lead generation + self-test + calibration."""
import logging
import uuid
from datetime import datetime
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace
from app.models import Campaign, Lead, LeadStatus, Activity
from app.agents.claude_client import ClaudeClient
from app.agents.conviction.engine import ConvictionEngine
from app.agents.conviction.calibrator import Calibrator
from app.agents.conviction.selftest import run_self_test

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/conviction", tags=["conviction"])


@router.get("/self-test")
async def self_test(
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Run the deterministic self-test (no API calls). Proves the gate contract live."""
    return await run_self_test()


@router.get("/sources")
async def data_sources(
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Which India data sources are live right now (config-driven)."""
    from app.agents.sources import source_status
    return {"sources": source_status()}


@router.get("/key-check")
async def key_check(
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Live preflight: confirms the Anthropic key is valid and web_search works.

    Makes TWO tiny real calls (a few cents at most) so you can verify your setup
    BEFORE spending a full conviction run. Returns a clear pass/fail per check.
    """
    from app.config import settings

    result = {
        "anthropic_key_present": bool(settings.ANTHROPIC_API_KEY),
        "model": settings.ANTHROPIC_MODEL,
        "basic_completion": {"ok": False, "detail": None},
        "web_search": {"ok": False, "detail": None},
        "ready_for_real_run": False,
    }

    if not settings.ANTHROPIC_API_KEY:
        result["basic_completion"]["detail"] = "ANTHROPIC_API_KEY is not set in .env"
        return result

    client = ClaudeClient()

    # Check 1 — basic completion (validates the key + model)
    try:
        text = await client.complete_text(
            system="You are a health check. Reply with exactly: OK",
            user_message="Say OK.",
            max_tokens=10,
        )
        if "ok" in (text or "").lower():
            result["basic_completion"] = {"ok": True, "detail": "Key valid, model responding."}
        else:
            result["basic_completion"] = {"ok": True, "detail": f"Responded: {text[:60]}"}
    except Exception as e:
        result["basic_completion"] = {"ok": False, "detail": str(e)[:300]}
        return result  # no point testing search if basic call failed

    # Check 2 — web search (validates the tool is enabled on your account)
    try:
        text = await client.complete_with_search(
            system="Use web_search to answer in one short sentence with a source.",
            user_message="What is the capital of India?",
            max_tokens=300,
        )
        ok = bool(text and len(text.strip()) > 0)
        result["web_search"] = {
            "ok": ok,
            "detail": (text[:160] if ok else "Empty response from web search."),
        }
    except Exception as e:
        result["web_search"] = {"ok": False, "detail": str(e)[:300]}

    result["ready_for_real_run"] = (
        result["basic_completion"]["ok"] and result["web_search"]["ok"]
    )
    return result


@router.get("/calibration")
async def get_calibration(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    cal = await Calibrator(db).load(str(workspace.id))
    return cal


@router.post("/calibration")
async def patch_calibration(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Manual override (e.g. set threshold). Merged into stored calibration."""
    cal = await Calibrator(db).load(str(workspace.id))
    if "threshold" in payload:
        try:
            cal["threshold"] = float(payload["threshold"])
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="threshold must be numeric")
    if isinstance(payload.get("criterion_weights"), dict):
        cal["criterion_weights"].update(payload["criterion_weights"])
    saved = await Calibrator(db).save(str(workspace.id), cal)
    return saved


@router.post("/preview-criteria")
async def preview_criteria(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Show how an ICP decomposes into checkable criteria (no lead search)."""
    icp = payload.get("icp_description", "")
    if not icp.strip():
        raise HTTPException(status_code=400, detail="icp_description required")
    from app.agents.conviction.decomposer import ICPDecomposer
    crits = await ICPDecomposer(ClaudeClient()).decompose(icp)
    return {"criteria": [c.to_dict() for c in crits]}


@router.post("/run")
async def run_conviction(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Run the Conviction Engine for a campaign (or raw ICP). Persists ONLY qualified
    leads, each with its proof dossier in raw_data['conviction'].

    payload: { campaign_id?: str, icp_description?: str, max_candidates?: int,
               require_contact?: bool, persist?: bool (default true) }
    """
    campaign = None
    icp = (payload.get("icp_description") or "").strip()
    if payload.get("campaign_id"):
        campaign = (await db.execute(
            select(Campaign).where(
                Campaign.id == uuid.UUID(payload["campaign_id"]),
                Campaign.workspace_id == workspace.id,
            )
        )).scalar_one_or_none()
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        icp = icp or campaign.icp_description
    if not icp:
        raise HTTPException(status_code=400, detail="Provide campaign_id or icp_description")

    cal = await Calibrator(db).load(str(workspace.id))
    from app.agents.sources import build_candidate_source
    engine = ConvictionEngine(
        client=ClaudeClient(),
        candidate_source=build_candidate_source(use_web_fallback=True),
        calibration=cal,
        require_contact=payload.get("require_contact", True),
    )
    max_candidates = int(payload.get("max_candidates", 8))
    result = await engine.run(icp, max_candidates=max_candidates)

    persist = payload.get("persist", True) and campaign is not None
    persisted_ids = []
    if persist:
        for d in result.qualified:
            cand = d.candidate or {}
            lead = Lead(
                id=uuid.uuid4(),
                campaign_id=campaign.id,
                workspace_id=workspace.id,
                full_name=cand.get("full_name") or "Unknown",
                title=cand.get("title"),
                company_name=cand.get("company_name"),
                email=cand.get("email"),
                linkedin_url=cand.get("linkedin_url"),
                location=cand.get("location"),
                industry=cand.get("industry"),
                icp_score=d.conviction,
                signals=[e.fact for e in d.evidence if e.source_url][:6],
                source="conviction_engine",
                status=LeadStatus.scored,
                research_summary="; ".join(d.gate_reasons),
                raw_data={**cand, "conviction": d.to_dict()},
            )
            db.add(lead)
            persisted_ids.append(str(lead.id))

        db.add(Activity(
            id=uuid.uuid4(),
            campaign_id=campaign.id,
            workspace_id=workspace.id,
            agent_name="conviction_engine",
            action="qualified_leads",
            details={
                "qualified": len(result.qualified),
                "rejected": len(result.rejected),
                "threshold": result.threshold,
            },
        ))
        await db.commit()

    out = result.to_dict()
    out["persisted_lead_ids"] = persisted_ids
    return out


@router.post("/outcome")
async def record_outcome(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Feed an outcome to the self-learning calibrator.

    payload: { outcome: 'approved'|'rejected'|'replied'|'met'|'qualified',
               proven_criteria?: [str], lead_id?: str }
    If lead_id is given and proven_criteria omitted, derive them from the lead's dossier.
    """
    outcome = (payload.get("outcome") or "").lower()
    if outcome not in ("approved", "rejected", "replied", "met", "qualified"):
        raise HTTPException(status_code=400, detail="invalid outcome")

    proven = payload.get("proven_criteria")
    if proven is None and payload.get("lead_id"):
        lead = (await db.execute(
            select(Lead).where(
                Lead.id == uuid.UUID(payload["lead_id"]),
                Lead.workspace_id == workspace.id,
            )
        )).scalar_one_or_none()
        if lead and isinstance(lead.raw_data, dict):
            dossier = lead.raw_data.get("conviction") or {}
            proven = dossier.get("matched_criteria") or []

    cal = await Calibrator(db).record_outcome(str(workspace.id), outcome, proven or [])
    return {"calibration": cal}
