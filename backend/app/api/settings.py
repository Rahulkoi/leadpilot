import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Integration, WorkspaceSettings
from app.services.email_service import EmailService
from app.services.hubspot_service import HubSpotService
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace

router = APIRouter(prefix="/api/settings", tags=["settings"])


# Gmail
@router.get("/gmail/auth-url")
async def gmail_auth_url(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    service = EmailService(db)
    url = await service.get_oauth_url(str(workspace.id))
    return {"auth_url": url}


@router.get("/gmail/callback")
async def gmail_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    service = EmailService(db)
    await service.handle_callback(code, state)
    return {"status": "connected"}


@router.get("/gmail/status")
async def gmail_status(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    service = EmailService(db)
    return await service.get_status(str(workspace.id))


# HubSpot
@router.get("/hubspot/auth-url")
async def hubspot_auth_url(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    service = HubSpotService(db)
    url = await service.get_oauth_url(str(workspace.id))
    return {"auth_url": url}


@router.get("/hubspot/callback")
async def hubspot_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    service = HubSpotService(db)
    await service.handle_callback(code, state)
    return {"status": "connected"}


@router.get("/hubspot/status")
async def hubspot_status(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    service = HubSpotService(db)
    return await service.get_status(str(workspace.id))


@router.post("/hubspot/sync/{campaign_id}")
async def hubspot_sync(
    campaign_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    service = HubSpotService(db)
    result = await service.push_all_campaign_leads(campaign_id, str(workspace.id))
    return result


# Workspace settings
@router.get("/workspace")
async def get_workspace_settings(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(WorkspaceSettings).where(WorkspaceSettings.workspace_id == workspace.id)
    )
    settings_list = result.scalars().all()
    return {s.key: s.value for s in settings_list}


@router.put("/workspace")
async def update_workspace_settings(
    data: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    for key, value in data.items():
        result = await db.execute(
            select(WorkspaceSettings).where(
                WorkspaceSettings.workspace_id == workspace.id,
                WorkspaceSettings.key == key,
            )
        )
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = value
        else:
            setting = WorkspaceSettings(
                id=uuid.uuid4(),
                workspace_id=workspace.id,
                key=key,
                value=value,
            )
            db.add(setting)

    await db.flush()
    return {"status": "updated"}
