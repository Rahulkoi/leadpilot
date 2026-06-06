"""Onboarding agent — turns 5 quick answers into a bootstrapped workspace.

Given the user's industry, what they sell, target market, deal size, and tone,
Claude generates:
- A polished ICP description
- Recommended tone + channel
- A first campaign config the user can launch immediately
- A starter trust_config (autopilot off; safe defaults)
"""
import json
import logging
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import Campaign, CampaignStatus, WorkspaceSettings

logger = logging.getLogger(__name__)


class OnboardingAgent:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def bootstrap(self, workspace_id: str, answers: dict) -> dict:
        """Given raw answers from the wizard, generate a usable workspace setup.

        `answers` is expected to contain (all optional but recommended):
          industry, what_we_sell, target_market, deal_size_inr, tone,
          calendar_link, monthly_meeting_target
        """
        system = """You are an onboarding specialist for a B2B sales tool used by Indian SMBs.
A new user just answered 5 questions. Convert their answers into a clean workspace setup.

Return STRICT JSON only — no prose, no markdown fences:
{
  "icp_description": "2-3 sentence ICP that's specific enough to drive lead search. Mention industry, size, geography, decision-maker title, and what makes them a fit.",
  "tone": "professional|casual|consultative|direct",
  "channel": "email|linkedin",
  "campaign_name": "punchy 3-6 word campaign name",
  "first_actions": [
    "actionable 1-line nudges the user should do today"
  ],
  "tip": "one sentence of strategic advice tuned to their inputs"
}

Be SPECIFIC. If they said 'manufacturing', narrow it ('light manufacturing in tier-2 cities' is better than 'manufacturing'). If they didn't supply a field, infer a reasonable default from the others.
"""
        user_msg = json.dumps(answers, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=user_msg, max_tokens=1200,
            )
            data = self.client.extract_json(text)
            if not isinstance(data, dict):
                raise ValueError("non-object onboarding response")
        except Exception as e:
            logger.exception(f"Onboarding generation failed: {e}")
            data = self._fallback(answers)

        # Persist workspace settings
        await self._save_setting(workspace_id, "tone", data.get("tone") or "professional")
        await self._save_setting(workspace_id, "channel", data.get("channel") or "email")
        await self._save_setting(workspace_id, "onboarding_completed_at",
                                 datetime.utcnow().isoformat())
        await self._save_setting(workspace_id, "onboarding_answers", answers)
        if answers.get("monthly_meeting_target"):
            await self._save_setting(
                workspace_id, "quota_target",
                {"period": "monthly", "kind": "meetings",
                 "target": int(answers["monthly_meeting_target"])},
            )

        # Create the first campaign (draft state — user can launch it)
        tone = data.get("tone") or "professional"
        channel = data.get("channel") or "email"
        campaign = Campaign(
            id=uuid.uuid4(),
            workspace_id=uuid.UUID(workspace_id),
            name=data.get("campaign_name") or "My first campaign",
            icp_description=data.get("icp_description") or answers.get("target_market") or "",
            status=CampaignStatus.draft,
            settings={"tone": tone, "channel": channel, "source": "onboarding"},
        )
        self.db.add(campaign)
        await self.db.commit()

        return {
            "campaign_id": str(campaign.id),
            "campaign_name": campaign.name,
            "icp_description": campaign.icp_description,
            "tone": tone,
            "channel": channel,
            "first_actions": data.get("first_actions") or [],
            "tip": data.get("tip") or "",
        }

    async def _save_setting(self, workspace_id: str, key: str, value) -> None:
        q = select(WorkspaceSettings).where(
            WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
            WorkspaceSettings.key == key,
        )
        row = (await self.db.execute(q)).scalar_one_or_none()
        if row:
            row.value = value
        else:
            self.db.add(WorkspaceSettings(
                id=uuid.uuid4(),
                workspace_id=uuid.UUID(workspace_id),
                key=key,
                value=value,
            ))
        await self.db.commit()

    def _fallback(self, answers: dict) -> dict:
        industry = answers.get("industry") or "B2B services"
        target = answers.get("target_market") or "small businesses in India"
        return {
            "icp_description": (
                f"Decision makers (founders, MDs, heads) at {target} in the "
                f"{industry} sector. India-based companies with 10-50 employees, "
                f"actively growing, signs of hiring or recent investments."
            ),
            "tone": (answers.get("tone") or "consultative").lower(),
            "channel": "email",
            "campaign_name": "First outreach campaign",
            "first_actions": [
                "Connect your Gmail account in Settings",
                "Review the recommendations LeadPilot generates after the first lead-find run",
                "Approve or reject 5-10 leads — this teaches the system your real ICP",
            ],
            "tip": "Spend your first week approving/rejecting leads. The system gets dramatically sharper after 20+ decisions.",
        }


async def is_onboarded(db: AsyncSession, workspace_id: str) -> bool:
    """Has this workspace gone through the wizard?"""
    q = select(WorkspaceSettings).where(
        WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
        WorkspaceSettings.key == "onboarding_completed_at",
    )
    return (await db.execute(q)).scalar_one_or_none() is not None
