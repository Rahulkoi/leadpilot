"""A/B experiment runner — auto-tests two message variants per campaign.

Lightweight: stored entirely in WorkspaceSettings under key 'experiments' as a list.
Each experiment has:
  {
    id, campaign_id, hypothesis, variants: [ {label, opener_pattern}, ... ],
    sends_per_variant: int, target_per_variant: int, started_at, winner?, concluded_at?
  }

Variant assignment happens at draft time: when MessageDrafter generates a draft for a
campaign with an active experiment, it tags the message.personalization_notes with
`experiment:<id>:<variant_label>`. Outcomes (replies) are pulled from Message rows and
compared. When a variant has at least `target_per_variant` sends AND statistically meaningful
gap, the runner picks a winner and ends the experiment.
"""
import json
import logging
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import Message, MessageStatus, WorkspaceSettings, Campaign

logger = logging.getLogger(__name__)

DEFAULT_TARGET_PER_VARIANT = 10


class ExperimentRunner:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    # ----- storage helpers -----

    async def _load(self, workspace_id: str) -> list[dict]:
        row = (await self.db.execute(
            select(WorkspaceSettings).where(
                WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
                WorkspaceSettings.key == "experiments",
            )
        )).scalar_one_or_none()
        if not row or not isinstance(row.value, list):
            return []
        return row.value

    async def _save(self, workspace_id: str, experiments: list[dict]) -> None:
        row = (await self.db.execute(
            select(WorkspaceSettings).where(
                WorkspaceSettings.workspace_id == uuid.UUID(workspace_id),
                WorkspaceSettings.key == "experiments",
            )
        )).scalar_one_or_none()
        if row:
            row.value = experiments
        else:
            self.db.add(WorkspaceSettings(
                id=uuid.uuid4(),
                workspace_id=uuid.UUID(workspace_id),
                key="experiments",
                value=experiments,
            ))
        await self.db.commit()

    async def list_experiments(self, workspace_id: str) -> list[dict]:
        return await self._load(workspace_id)

    async def start_for_campaign(self, workspace_id: str, campaign_id: str,
                                 hypothesis: str | None = None) -> dict:
        """Generate 2 variant strategies for the given campaign and start tracking."""
        existing = await self._load(workspace_id)
        active = [e for e in existing if e.get("campaign_id") == campaign_id and not e.get("concluded_at")]
        if active:
            return active[0]

        campaign = (await self.db.execute(
            select(Campaign).where(Campaign.id == uuid.UUID(campaign_id))
        )).scalar_one_or_none()
        if not campaign:
            return {"error": "campaign_not_found"}

        variants = await self._design_variants(campaign, hypothesis)
        exp = {
            "id": str(uuid.uuid4()),
            "campaign_id": campaign_id,
            "hypothesis": hypothesis or "Find which opener style gets more replies.",
            "variants": variants,
            "target_per_variant": DEFAULT_TARGET_PER_VARIANT,
            "started_at": datetime.utcnow().isoformat(),
        }
        existing.append(exp)
        await self._save(workspace_id, existing)
        return exp

    async def _design_variants(self, campaign: Campaign, hypothesis: str | None) -> list[dict]:
        system = """You design 2 opener strategies for a B2B email A/B test. Each variant must be
DISTINCTLY different — not just a word change. Return STRICT JSON:

{
  "variants": [
    {"label": "A", "name": "short name", "opener_pattern": "describe the strategy in 1-2 sentences for the drafter to follow", "example_first_line": "..."},
    {"label": "B", "name": "short name", "opener_pattern": "...", "example_first_line": "..."}
  ]
}

Examples of contrasting strategies: question-opening vs. stat-opening; flattery vs. provocation;
direct ask vs. consultative; short vs. detailed; their-pain-first vs. your-result-first."""
        payload = json.dumps({
            "campaign_name": campaign.name,
            "icp_description": campaign.icp_description,
            "hypothesis": hypothesis,
        })
        try:
            text = await self.client.complete_text(
                system=system, user_message=payload, max_tokens=900,
            )
            data = self.client.extract_json(text)
            variants = data.get("variants") if isinstance(data, dict) else None
            if not isinstance(variants, list) or len(variants) < 2:
                raise ValueError("bad variants")
            return variants[:2]
        except Exception as e:
            logger.warning(f"Variant design fallback: {e}")
            return [
                {"label": "A", "name": "Question opener",
                 "opener_pattern": "Open with a specific question about a recent pain point or news.",
                 "example_first_line": "How is the new GST rollout affecting your manufacturing margins?"},
                {"label": "B", "name": "Stat opener",
                 "opener_pattern": "Open with a specific industry stat or our internal benchmark.",
                 "example_first_line": "Manufacturers in Pune save ~12% on logistics by switching to X."},
            ]

    # ----- evaluation -----

    async def evaluate(self, workspace_id: str) -> list[dict]:
        """Check active experiments; if a winner is statistically obvious, pick it."""
        experiments = await self._load(workspace_id)
        for exp in experiments:
            if exp.get("concluded_at"):
                continue
            stats = await self._collect_stats(workspace_id, exp)
            exp["stats"] = stats
            if self._should_conclude(exp, stats):
                winner = max(stats, key=lambda v: v.get("reply_rate") or 0)
                exp["winner"] = winner["label"]
                exp["concluded_at"] = datetime.utcnow().isoformat()
                logger.info(f"Experiment {exp['id']} → winner {winner['label']}")
        await self._save(workspace_id, experiments)
        return experiments

    async def _collect_stats(self, workspace_id: str, exp: dict) -> list[dict]:
        out = []
        for v in exp.get("variants", []):
            tag = f"experiment:{exp['id']}:{v['label']}"
            rows = (await self.db.execute(
                select(Message).where(
                    Message.workspace_id == uuid.UUID(workspace_id),
                    Message.personalization_notes.ilike(f"%{tag}%"),
                )
            )).scalars().all()
            sends = sum(1 for m in rows if m.sent_at)
            replies = sum(1 for m in rows if m.status == MessageStatus.replied)
            out.append({
                "label": v["label"],
                "name": v.get("name"),
                "sends": sends,
                "replies": replies,
                "reply_rate": round((replies / sends * 100), 1) if sends else 0,
            })
        return out

    def _should_conclude(self, exp: dict, stats: list[dict]) -> bool:
        target = exp.get("target_per_variant", DEFAULT_TARGET_PER_VARIANT)
        if any(s["sends"] < target for s in stats):
            return False
        if len(stats) < 2:
            return False
        rates = sorted([s["reply_rate"] for s in stats], reverse=True)
        # 8pp gap = call it
        return rates[0] - rates[1] >= 8.0

    async def assign_variant_label(self, workspace_id: str, campaign_id: str) -> dict | None:
        """When the drafter is creating a new message, pick the variant with fewer sends."""
        experiments = await self._load(workspace_id)
        active = [e for e in experiments
                  if e.get("campaign_id") == campaign_id and not e.get("concluded_at")]
        if not active:
            return None
        exp = active[0]
        stats = await self._collect_stats(workspace_id, exp)
        # Pick the variant with fewer sends so we keep both arms balanced
        stats.sort(key=lambda s: s["sends"])
        chosen_label = stats[0]["label"] if stats else exp["variants"][0]["label"]
        variant = next((v for v in exp["variants"] if v["label"] == chosen_label), exp["variants"][0])
        return {
            "experiment_id": exp["id"],
            "label": variant["label"],
            "opener_pattern": variant.get("opener_pattern"),
            "name": variant.get("name"),
        }
