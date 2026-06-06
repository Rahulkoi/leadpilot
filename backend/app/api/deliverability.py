"""Deliverability API — lint content, check domain auth, view warmup status, tune config."""
from fastapi import APIRouter, Body, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace
from app.services import deliverability as dl

router = APIRouter(prefix="/api/deliverability", tags=["deliverability"])


@router.post("/lint")
async def lint(
    payload: dict = Body(...),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Score a draft's content for spam/deliverability risk (no network, instant)."""
    return dl.lint_content(payload.get("subject", ""), payload.get("body", ""))


@router.get("/status")
async def status(
    domain: str | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Warmup status + (optionally) domain SPF/DKIM/DMARC check."""
    cfg = await dl.get_config(db, str(workspace.id))
    age = await dl._account_age_days(db, str(workspace.id))
    cap = dl.warmup_cap(cfg, age)
    used = await dl.sends_today(db, str(workspace.id))
    out = {
        "config": cfg,
        "warmup": {
            "account_age_days": age,
            "daily_cap": cap,
            "used_today": used,
            "remaining_today": max(0, cap - used),
            "fully_warmed": age >= cfg.get("warmup_ramp_days", 21),
        },
    }
    if domain:
        out["domain_auth"] = dl.check_domain_auth(domain)
    return out


@router.put("/config")
async def update_config(
    patch: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return {"config": await dl.set_config(db, str(workspace.id), patch)}


@router.post("/preflight")
async def preflight(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Full send-decision preview for a draft (content + warmup + optional domain)."""
    return await dl.preflight(
        db, str(workspace.id),
        payload.get("subject", ""), payload.get("body", ""),
        payload.get("from_domain"),
    )
