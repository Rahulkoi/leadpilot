"""Campaign orchestrator — runs the full agent pipeline."""
import uuid
import logging
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import settings
from app.models import Campaign, CampaignStatus, Lead, LeadStatus, Message, Activity

logger = logging.getLogger(__name__)


class CampaignOrchestrator:
    """Runs the full agent pipeline for a campaign."""

    def __init__(self):
        self.engine = create_async_engine(settings.async_database_url, pool_size=5)
        self.session_factory = async_sessionmaker(self.engine, class_=AsyncSession, expire_on_commit=False)

    async def _log_activity(self, db: AsyncSession, campaign_id: str, lead_id: str | None,
                            agent_name: str, action: str, details: dict, workspace_id: str):
        activity = Activity(
            id=uuid.uuid4(),
            campaign_id=uuid.UUID(campaign_id) if campaign_id else None,
            lead_id=uuid.UUID(lead_id) if lead_id else None,
            workspace_id=uuid.UUID(workspace_id),
            agent_name=agent_name,
            action=action,
            details=details,
        )
        db.add(activity)
        await db.commit()

    async def run(self, campaign_id: str, workspace_id: str):
        """Execute the full pipeline."""
        try:
            async with self.session_factory() as db:
                await self._log_activity(
                    db, campaign_id, None, "orchestrator", "pipeline_started",
                    {"message": "Campaign pipeline started"}, workspace_id
                )

                # Step 1: Find leads
                result = await db.execute(
                    select(Campaign).where(Campaign.id == uuid.UUID(campaign_id))
                )
                campaign = result.scalar_one_or_none()
                if not campaign:
                    logger.error(f"Campaign {campaign_id} not found")
                    return

                campaign.status = CampaignStatus.finding_leads
                await db.commit()

                from app.agents.lead_finder import LeadFinder
                finder = LeadFinder()
                max_leads = (campaign.settings or {}).get("max_leads", 10)

                try:
                    found_leads = await finder.find(campaign.icp_description, max_leads=max_leads)
                except Exception as e:
                    logger.error(f"Lead finding failed: {e}")
                    found_leads = []
                    await self._log_activity(
                        db, campaign_id, None, "lead_finder", "error",
                        {"error": str(e)}, workspace_id
                    )

                # Save found leads
                lead_records = []
                for lead_data in found_leads:
                    lead = Lead(
                        id=uuid.uuid4(),
                        campaign_id=uuid.UUID(campaign_id),
                        workspace_id=uuid.UUID(workspace_id),
                        full_name=lead_data.get("full_name", "Unknown"),
                        title=lead_data.get("title"),
                        company_name=lead_data.get("company_name"),
                        email=lead_data.get("email"),
                        linkedin_url=lead_data.get("linkedin_url"),
                        location=lead_data.get("location"),
                        industry=lead_data.get("industry"),
                        source=lead_data.get("source"),
                        status=LeadStatus.found,
                        raw_data=lead_data,
                    )
                    db.add(lead)
                    lead_records.append(lead)

                await db.commit()

                await self._log_activity(
                    db, campaign_id, None, "lead_finder", "leads_found",
                    {"count": len(lead_records)}, workspace_id
                )

                # Step 2: Research leads
                campaign.status = CampaignStatus.researching
                await db.commit()

                from app.agents.lead_researcher import LeadResearcher
                researcher = LeadResearcher()

                for lead in lead_records:
                    try:
                        research = await researcher.research(
                            {
                                "full_name": lead.full_name,
                                "title": lead.title,
                                "company_name": lead.company_name,
                                "linkedin_url": lead.linkedin_url,
                                "location": lead.location,
                                "industry": lead.industry,
                            },
                            campaign.icp_description,
                        )

                        lead.research_summary = research.get("summary", "")
                        lead.company_info = research.get("company_overview", "")
                        lead.signals = research.get("signals", [])
                        lead.icp_score = research.get("icp_score", 0)
                        lead.status = LeadStatus.scored
                        await db.commit()

                        await self._log_activity(
                            db, campaign_id, str(lead.id), "researcher", "lead_researched",
                            {"score": lead.icp_score, "signals": lead.signals}, workspace_id
                        )
                    except Exception as e:
                        logger.error(f"Research failed for {lead.full_name}: {e}")
                        await self._log_activity(
                            db, campaign_id, str(lead.id), "researcher", "error",
                            {"error": str(e)}, workspace_id
                        )

                # Step 3: Draft messages for qualified leads
                campaign.status = CampaignStatus.drafting
                await db.commit()

                from app.agents.message_drafter import MessageDrafter
                drafter = MessageDrafter()

                for lead in lead_records:
                    if lead.icp_score and lead.icp_score >= 60:
                        try:
                            draft = await drafter.draft(
                                {
                                    "full_name": lead.full_name,
                                    "title": lead.title,
                                    "company_name": lead.company_name,
                                    "email": lead.email,
                                },
                                {
                                    "summary": lead.research_summary,
                                    "company_overview": lead.company_info,
                                    "signals": lead.signals,
                                },
                                campaign.settings or {},
                            )

                            # Create opener
                            msg = Message(
                                id=uuid.uuid4(),
                                lead_id=lead.id,
                                campaign_id=uuid.UUID(campaign_id),
                                workspace_id=uuid.UUID(workspace_id),
                                channel="email",
                                message_type="opener",
                                subject=draft.get("subject", ""),
                                body=draft.get("body", ""),
                                personalization_notes=draft.get("personalization_notes", ""),
                            )
                            db.add(msg)

                            # Create followups (followup_1 day 5, followup_2 day 10, followup_3 breakup day 15)
                            for fu_key, fu_type in [
                                ("followup_1", "followup_1"),
                                ("followup_2", "followup_2"),
                                ("followup_3", "followup_3"),
                            ]:
                                fu = draft.get(fu_key)
                                if fu:
                                    fu_msg = Message(
                                        id=uuid.uuid4(),
                                        lead_id=lead.id,
                                        campaign_id=uuid.UUID(campaign_id),
                                        workspace_id=uuid.UUID(workspace_id),
                                        channel="email",
                                        message_type=fu_type,
                                        subject=fu.get("subject", draft.get("subject", "")),
                                        body=fu.get("body", ""),
                                        personalization_notes=fu.get("personalization_notes", ""),
                                    )
                                    db.add(fu_msg)

                            lead.status = LeadStatus.outreach_drafted
                            await db.commit()

                            await self._log_activity(
                                db, campaign_id, str(lead.id), "message_drafter", "message_drafted",
                                {"subject": draft.get("subject", "")}, workspace_id
                            )
                        except Exception as e:
                            logger.error(f"Drafting failed for {lead.full_name}: {e}")
                            await self._log_activity(
                                db, campaign_id, str(lead.id), "message_drafter", "error",
                                {"error": str(e)}, workspace_id
                            )

                # Pipeline complete
                campaign.status = CampaignStatus.ready_for_review
                await db.commit()

                await self._log_activity(
                    db, campaign_id, None, "orchestrator", "pipeline_completed",
                    {"leads_found": len(lead_records)}, workspace_id
                )

        except Exception as e:
            logger.error(f"Pipeline failed: {e}")
            try:
                async with self.session_factory() as db:
                    result = await db.execute(
                        select(Campaign).where(Campaign.id == uuid.UUID(campaign_id))
                    )
                    campaign = result.scalar_one_or_none()
                    if campaign:
                        campaign.status = CampaignStatus.draft
                        await db.commit()
            except Exception:
                pass
