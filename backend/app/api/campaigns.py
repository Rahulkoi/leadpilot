import asyncio
import uuid
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Campaign, CampaignStatus, Lead
from app.schemas.campaign import CampaignCreate, CampaignUpdate, CampaignResponse
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])


@router.post("", response_model=CampaignResponse)
async def create_campaign(
    data: CampaignCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    campaign = Campaign(
        id=uuid.uuid4(),
        workspace_id=workspace.id,
        name=data.name,
        icp_description=data.icp_description,
        settings=data.settings,
        status=CampaignStatus.draft,
    )
    db.add(campaign)
    await db.flush()

    return CampaignResponse(
        id=campaign.id,
        name=campaign.name,
        icp_description=campaign.icp_description,
        status=campaign.status.value,
        settings=campaign.settings or {},
        lead_count=0,
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
    )


@router.get("", response_model=list[CampaignResponse])
async def list_campaigns(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Campaign)
        .where(Campaign.workspace_id == workspace.id)
        .order_by(Campaign.created_at.desc())
    )
    campaigns = result.scalars().all()

    responses = []
    for c in campaigns:
        count_result = await db.execute(
            select(func.count(Lead.id)).where(Lead.campaign_id == c.id)
        )
        lead_count = count_result.scalar() or 0
        responses.append(CampaignResponse(
            id=c.id,
            name=c.name,
            icp_description=c.icp_description,
            status=c.status.value,
            settings=c.settings or {},
            lead_count=lead_count,
            created_at=c.created_at,
            updated_at=c.updated_at,
        ))

    return responses


@router.get("/{campaign_id}", response_model=CampaignResponse)
async def get_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.workspace_id == workspace.id,
        )
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    count_result = await db.execute(
        select(func.count(Lead.id)).where(Lead.campaign_id == campaign.id)
    )
    lead_count = count_result.scalar() or 0

    return CampaignResponse(
        id=campaign.id,
        name=campaign.name,
        icp_description=campaign.icp_description,
        status=campaign.status.value,
        settings=campaign.settings or {},
        lead_count=lead_count,
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
    )


@router.put("/{campaign_id}", response_model=CampaignResponse)
async def update_campaign(
    campaign_id: uuid.UUID,
    data: CampaignUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.workspace_id == workspace.id,
        )
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if data.name is not None:
        campaign.name = data.name
    if data.icp_description is not None:
        campaign.icp_description = data.icp_description
    if data.settings is not None:
        campaign.settings = data.settings

    await db.flush()

    count_result = await db.execute(
        select(func.count(Lead.id)).where(Lead.campaign_id == campaign.id)
    )
    lead_count = count_result.scalar() or 0

    return CampaignResponse(
        id=campaign.id,
        name=campaign.name,
        icp_description=campaign.icp_description,
        status=campaign.status.value,
        settings=campaign.settings or {},
        lead_count=lead_count,
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
    )


@router.delete("/{campaign_id}")
async def delete_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.workspace_id == workspace.id,
        )
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if campaign.status in (CampaignStatus.finding_leads, CampaignStatus.researching, CampaignStatus.drafting):
        raise HTTPException(status_code=400, detail="Cannot delete a running campaign. Pause it first.")

    # Delete associated leads and messages
    from app.models import Message
    await db.execute(
        select(Message).where(Message.campaign_id == campaign_id)
    )
    # Delete leads
    leads_result = await db.execute(select(Lead).where(Lead.campaign_id == campaign_id))
    for lead in leads_result.scalars().all():
        await db.delete(lead)
    await db.delete(campaign)
    await db.flush()
    return {"status": "deleted"}


@router.post("/{campaign_id}/run")
async def run_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    result = await db.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.workspace_id == workspace.id,
        )
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if campaign.status not in (CampaignStatus.draft, CampaignStatus.paused, CampaignStatus.ready_for_review):
        raise HTTPException(status_code=400, detail=f"Cannot run campaign with status: {campaign.status.value}")

    campaign.status = CampaignStatus.finding_leads
    await db.flush()

    # Launch orchestrator as background task
    from app.agents.orchestrator import CampaignOrchestrator
    orchestrator = CampaignOrchestrator()
    asyncio.create_task(orchestrator.run(str(campaign_id), str(workspace.id)))

    return {"status": "started", "message": "Pipeline running..."}


@router.post("/{campaign_id}/activate")
async def activate_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Move a reviewed campaign into 'active' so the scheduler starts sending."""
    result = await db.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.workspace_id == workspace.id,
        )
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if campaign.status not in (CampaignStatus.ready_for_review, CampaignStatus.paused):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot activate campaign with status: {campaign.status.value}",
        )
    campaign.status = CampaignStatus.active
    await db.flush()
    return {"status": "active"}


@router.post("/{campaign_id}/pause")
async def pause_campaign(
    campaign_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Pause an active campaign so the scheduler stops sending."""
    result = await db.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.workspace_id == workspace.id,
        )
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")
    campaign.status = CampaignStatus.paused
    await db.flush()
    return {"status": "paused"}
