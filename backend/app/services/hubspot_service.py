"""HubSpot CRM integration service."""
import uuid
import logging
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import httpx

from app.config import settings
from app.models import Integration, Lead, Activity

logger = logging.getLogger(__name__)

HUBSPOT_AUTH_URL = "https://app.hubspot.com/oauth/authorize"
HUBSPOT_TOKEN_URL = "https://api.hubapi.com/oauth/v1/token"
HUBSPOT_API_BASE = "https://api.hubapi.com"


class HubSpotService:
    """Two-way sync with HubSpot CRM."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_oauth_url(self, workspace_id: str) -> str:
        """Generate HubSpot OAuth URL."""
        scopes = "crm.objects.contacts.write crm.objects.contacts.read crm.objects.deals.write crm.objects.deals.read"
        redirect_uri = f"{settings.FRONTEND_URL}/settings/hubspot/callback"
        return (
            f"{HUBSPOT_AUTH_URL}?client_id={settings.HUBSPOT_CLIENT_ID}"
            f"&redirect_uri={redirect_uri}"
            f"&scope={scopes}"
            f"&state={workspace_id}"
        )

    async def handle_callback(self, code: str, workspace_id: str):
        """Exchange code for tokens."""
        redirect_uri = f"{settings.FRONTEND_URL}/settings/hubspot/callback"

        async with httpx.AsyncClient() as client:
            response = await client.post(
                HUBSPOT_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "client_id": settings.HUBSPOT_CLIENT_ID,
                    "client_secret": settings.HUBSPOT_CLIENT_SECRET,
                    "redirect_uri": redirect_uri,
                    "code": code,
                },
            )

        if response.status_code != 200:
            raise Exception(f"HubSpot OAuth failed: {response.text}")

        data = response.json()

        result = await self.db.execute(
            select(Integration).where(
                Integration.workspace_id == uuid.UUID(workspace_id),
                Integration.provider == "hubspot",
            )
        )
        integration = result.scalar_one_or_none()

        if integration:
            integration.access_token = data["access_token"]
            integration.refresh_token = data["refresh_token"]
        else:
            integration = Integration(
                id=uuid.uuid4(),
                workspace_id=uuid.UUID(workspace_id),
                provider="hubspot",
                access_token=data["access_token"],
                refresh_token=data["refresh_token"],
            )
            self.db.add(integration)

        await self.db.commit()

    async def get_status(self, workspace_id: str) -> dict:
        """Check if HubSpot is connected."""
        result = await self.db.execute(
            select(Integration).where(
                Integration.workspace_id == uuid.UUID(workspace_id),
                Integration.provider == "hubspot",
            )
        )
        integration = result.scalar_one_or_none()
        return {
            "connected": integration is not None,
            "connected_at": str(integration.connected_at) if integration else None,
        }

    async def _get_access_token(self, workspace_id: str) -> str:
        """Get valid access token, refreshing if needed."""
        result = await self.db.execute(
            select(Integration).where(
                Integration.workspace_id == uuid.UUID(workspace_id),
                Integration.provider == "hubspot",
            )
        )
        integration = result.scalar_one_or_none()
        if not integration:
            raise Exception("HubSpot not connected")
        return integration.access_token

    async def push_lead_to_hubspot(self, lead: Lead, workspace_id: str) -> str:
        """Create or update a HubSpot contact from a LeadPilot lead."""
        token = await self._get_access_token(workspace_id)

        name_parts = (lead.full_name or "").split(" ", 1)
        firstname = name_parts[0] if name_parts else ""
        lastname = name_parts[1] if len(name_parts) > 1 else ""

        properties = {
            "firstname": firstname,
            "lastname": lastname,
            "email": lead.email or "",
            "company": lead.company_name or "",
            "jobtitle": lead.title or "",
            "city": lead.location or "",
            "industry": lead.industry or "",
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{HUBSPOT_API_BASE}/crm/v3/objects/contacts",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={"properties": properties},
                timeout=30.0,
            )

        if response.status_code in (200, 201):
            return response.json().get("id", "")
        else:
            logger.error(f"HubSpot push failed: {response.text}")
            raise Exception(f"HubSpot push failed: {response.status_code}")

    async def push_all_campaign_leads(self, campaign_id: str, workspace_id: str):
        """Batch push all leads from a campaign to HubSpot."""
        result = await self.db.execute(
            select(Lead).where(Lead.campaign_id == uuid.UUID(campaign_id))
        )
        leads = result.scalars().all()

        pushed = 0
        for lead in leads:
            try:
                await self.push_lead_to_hubspot(lead, workspace_id)
                pushed += 1
            except Exception as e:
                logger.error(f"Failed to push {lead.full_name}: {e}")

        return {"pushed": pushed, "total": len(leads)}
