"""Simple background task scheduler using asyncio."""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.config import settings
from app.models import Integration, Workspace, Recommendation

logger = logging.getLogger(__name__)

# 8:30 AM IST == 03:00 UTC
DAILY_BRIEF_UTC_HOUR = 3
DAILY_BRIEF_UTC_MINUTE = 0


class Scheduler:
    """Runs periodic tasks."""

    def __init__(self):
        self.running = False
        self.tasks = []
        self.engine = None
        self.session_factory = None

    async def _run_daily_at_utc(self, name: str, coro_fn, hour: int, minute: int):
        """Fire `coro_fn` once per day at the given UTC hour/minute.

        Sleeps until the next occurrence on every iteration, so a single missed tick
        (e.g., a reboot at 03:01 UTC) just slides to tomorrow rather than spamming.
        """
        while self.running:
            now = datetime.utcnow()
            target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
            wait_s = max(1, (target - now).total_seconds())
            try:
                await asyncio.sleep(wait_s)
            except asyncio.CancelledError:
                raise
            if not self.running:
                return
            try:
                await coro_fn()
            except Exception as e:
                logger.exception(f"Daily task '{name}' failed: {e}")

    async def _run_periodic(self, name: str, coro_fn, interval_seconds: int,
                            run_on_start: bool = False):
        """Run a coroutine periodically.

        By default we sleep one interval BEFORE the first run — important on the
        free LLM tier, where firing every recommender on every uvicorn reboot
        burns the per-minute quota. Pass run_on_start=True for fast-moving tasks
        (reply polling, sequence advancement) that need to fire immediately.
        """
        if not run_on_start:
            await asyncio.sleep(interval_seconds)
        while self.running:
            try:
                await coro_fn()
            except Exception as e:
                logger.exception(f"Scheduler task '{name}' failed: {e}")
            await asyncio.sleep(interval_seconds)

    async def _all_workspace_ids(self) -> list[str]:
        async with self.session_factory() as db:
            rows = (await db.execute(select(Workspace.id))).scalars().all()
        return [str(wid) for wid in rows]

    async def _expire_recommendations(self):
        """Mark expired recommendations so they stop showing up."""
        async with self.session_factory() as db:
            await db.execute(
                Recommendation.__table__
                .update()
                .where(
                    Recommendation.status == "pending",
                    Recommendation.expires_at.isnot(None),
                    Recommendation.expires_at < datetime.utcnow(),
                )
                .values(status="expired")
            )
            await db.commit()

    async def _run_recommendation_engine_all(self):
        """Run learning + recommendation cycle for every workspace."""
        from app.recommendations.engine import RecommendationEngine
        ws_ids = await self._all_workspace_ids()
        for wid in ws_ids:
            try:
                engine = RecommendationEngine()
                await engine.run_learning_cycle(wid)
                await engine.run_recommendation_cycle(wid)
            except Exception as e:
                logger.exception(f"Recommendation cycle failed for {wid}: {e}")

    async def _run_pattern_detection_all(self):
        """Cheaper subset — only refresh patterns + ICP, no web-search recommenders."""
        from app.recommendations.learners import ICPRefiner, PatternDetector
        from app.recommendations.engine import _get_or_create_profile

        ws_ids = await self._all_workspace_ids()
        for wid in ws_ids:
            try:
                async with self.session_factory() as db:
                    icp = await ICPRefiner().analyze(db, wid)
                    patterns = await PatternDetector().detect(db, wid)
                    profile = await _get_or_create_profile(db, wid)
                    profile.refined_icp = icp.get("real_icp") or profile.refined_icp
                    profile.icp_confidence = float(icp.get("confidence") or profile.icp_confidence or 0.0)
                    profile.patterns_discovered = patterns or profile.patterns_discovered
                    profile.last_learning_run = datetime.utcnow()
                    await db.commit()
            except Exception as e:
                logger.exception(f"Pattern refresh failed for {wid}: {e}")

    async def _send_daily_briefs(self):
        """Generate and email the morning brief to every workspace owner."""
        from app.recommendations.daily_brief import DailyBrief
        from app.services.email_service import EmailService
        from app.auth.models import User

        async with self.session_factory() as db:
            ws_rows = (await db.execute(
                select(Workspace.id, Workspace.owner_id)
            )).all()

        for ws_id, owner_id in ws_rows:
            try:
                async with self.session_factory() as db:
                    owner = (await db.execute(
                        select(User).where(User.id == owner_id)
                    )).scalar_one_or_none()
                    if not owner or not owner.email:
                        continue

                    brief = DailyBrief(db)
                    body = await brief.generate_email_brief(str(ws_id))
                    if not body.strip():
                        continue

                    # Only deliver if there's actually anything actionable
                    payload = await brief.generate(str(ws_id))
                    nothing_to_say = (
                        not payload["act_today"]
                        and not payload["comeback_opportunities"]
                        and not payload["lookalike_leads"]
                        and not payload["warm_intros"]
                        and not payload["expansion_alerts"]
                        and not payload["competitor_alerts"]
                    )
                    if nothing_to_say:
                        continue

                    integration = (await db.execute(
                        select(Integration).where(
                            Integration.workspace_id == ws_id,
                            Integration.provider == "gmail",
                        )
                    )).scalar_one_or_none()
                    if not integration:
                        # No Gmail wired up — skip silently. The brief is still
                        # available in-app at /recommendations.
                        continue

                    service = EmailService(db)
                    # Use a synthetic message_id since the brief is not a Message row.
                    import uuid as _uuid
                    pseudo_id = str(_uuid.uuid4())
                    subject = "Your LeadPilot morning brief"
                    await service.send_email(
                        to=owner.email,
                        subject=subject,
                        body=body,
                        message_id=pseudo_id,
                        workspace_id=str(ws_id),
                    )
            except Exception as e:
                logger.exception(f"Daily brief delivery failed for {ws_id}: {e}")

    async def _autopilot_pass(self):
        """Auto-approve drafts and auto-reply to positives, gated by trust config."""
        from app.agents.autopilot import Autopilot

        ws_ids = await self._all_workspace_ids()
        for wid in ws_ids:
            try:
                async with self.session_factory() as db:
                    summary = await Autopilot(db).run(wid)
                    if summary.get("auto_approved") or summary.get("auto_replied"):
                        logger.info(f"Autopilot {wid}: {summary}")
            except Exception as e:
                logger.exception(f"Autopilot pass failed for {wid}: {e}")

    async def _self_critique_all(self):
        """Weekly Monday 8 AM IST: self-improvement report."""
        from app.agents.self_critic import SelfCritic

        ws_ids = await self._all_workspace_ids()
        for wid in ws_ids:
            try:
                async with self.session_factory() as db:
                    await SelfCritic(db).reflect(wid)
            except Exception as e:
                logger.exception(f"Self-critique failed for {wid}: {e}")

    async def _mine_networks(self):
        """Weekly network-mining pass for each workspace."""
        from app.agents.network_miner import NetworkMiner

        ws_ids = await self._all_workspace_ids()
        for wid in ws_ids:
            try:
                async with self.session_factory() as db:
                    await NetworkMiner(db).run(wid)
            except Exception as e:
                logger.exception(f"Network mining failed for {wid}: {e}")

    async def _evaluate_experiments(self):
        """Pick A/B winners when the data is strong enough."""
        from app.agents.experiment_runner import ExperimentRunner
        from app.services.trust import get_trust_config, should_auto_experiment

        ws_ids = await self._all_workspace_ids()
        for wid in ws_ids:
            try:
                async with self.session_factory() as db:
                    cfg = await get_trust_config(db, wid)
                    if not should_auto_experiment(cfg):
                        continue
                    await ExperimentRunner(db).evaluate(wid)
            except Exception as e:
                logger.exception(f"Experiment evaluation failed for {wid}: {e}")

    async def _run_reactivation(self):
        """Auto-cadence cold leads when auto_reactivation is on."""
        from app.agents.reactivator import Reactivator
        from app.services.trust import get_trust_config, should_auto_reactivate

        ws_ids = await self._all_workspace_ids()
        for wid in ws_ids:
            try:
                async with self.session_factory() as db:
                    cfg = await get_trust_config(db, wid)
                    if not should_auto_reactivate(cfg):
                        continue
                    summary = await Reactivator(db).run_for_workspace(wid)
                    if summary["drafted"]:
                        logger.info(f"Reactivator drafted {summary['drafted']} touches for {wid}")
            except Exception as e:
                logger.exception(f"Reactivation pass failed for {wid}: {e}")

    async def _enrich_new_leads(self):
        """Enrich up to N leads per workspace that don't have enrichment yet.

        Capped to be polite to the LLM quota. Only fires for workspaces where the
        auto_enrichment trust toggle is on (master autopilot must also be on).
        """
        from app.agents.enricher import LeadEnricher
        from app.services.trust import get_trust_config, should_auto_enrich
        from app.models import Lead

        async with self.session_factory() as db:
            ws_ids = await self._all_workspace_ids()

        per_workspace_cap = 3
        for wid in ws_ids:
            try:
                async with self.session_factory() as db:
                    cfg = await get_trust_config(db, wid)
                    if not should_auto_enrich(cfg):
                        continue
                    rows = (await db.execute(
                        select(Lead).where(
                            Lead.workspace_id == uuid.UUID(wid),
                        ).order_by(Lead.created_at.desc()).limit(50)
                    )).scalars().all()
                    todo = [
                        l for l in rows
                        if not (l.raw_data or {}).get("enrichment")
                    ][:per_workspace_cap]
                    for lead in todo:
                        try:
                            await LeadEnricher(db).enrich(str(lead.id))
                        except Exception as e:
                            logger.warning(f"Enrichment failed for {lead.id}: {e}")
            except Exception as e:
                logger.exception(f"Auto-enrichment pass failed for {wid}: {e}")

    async def _monitor_snoozed_recommendations(self):
        """Wake up snoozed recs whose timer ran out or whose condition has fired."""
        from app.recommendations.snooze_monitor import SnoozeMonitor

        async with self.session_factory() as db:
            try:
                summary = await SnoozeMonitor(db).run()
                if summary["time_wakes"] or summary["conditional_wakes"]:
                    logger.info(
                        f"Snooze monitor woke {summary['time_wakes']} time-based "
                        f"and {summary['conditional_wakes']} conditional recs"
                    )
            except Exception as e:
                logger.exception(f"Snooze monitor failed: {e}")

    async def _poll_replies_all_workspaces(self):
        """Poll Gmail replies for every workspace that has Gmail connected."""
        from app.services.email_service import EmailService

        async with self.session_factory() as db:
            result = await db.execute(
                select(Integration).where(Integration.provider == "gmail")
            )
            integrations = result.scalars().all()

            for integ in integrations:
                workspace_id = str(integ.workspace_id)
                try:
                    service = EmailService(db)
                    processed = await service.poll_replies(workspace_id)
                    if processed:
                        logger.info(f"Polled {processed} replies for workspace {workspace_id}")
                except Exception as e:
                    logger.exception(f"Reply poll failed for workspace {workspace_id}: {e}")

    async def start(self):
        """Start all periodic tasks."""
        self.running = True
        self.engine = create_async_engine(settings.async_database_url, pool_size=5)
        self.session_factory = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )
        logger.info("Scheduler started")

        from app.agents.sequence_runner import SequenceRunner
        runner = SequenceRunner()

        self.tasks = [
            # Email sequence + reply polling: fast loops that need to be live immediately.
            asyncio.create_task(
                self._run_periodic("advance_sequences", runner.check_and_advance_sequences,
                                   600, run_on_start=True)
            ),
            asyncio.create_task(
                self._run_periodic("poll_replies", self._poll_replies_all_workspaces,
                                   120, run_on_start=True)
            ),
            asyncio.create_task(
                self._run_periodic("expire_recs", self._expire_recommendations,
                                   30 * 60, run_on_start=True)
            ),
            # LLM-heavy tasks: do NOT fire on boot — would torch the free-tier
            # rate limit on every uvicorn reload. They run on their interval instead,
            # and the user can trigger ad-hoc via POST /api/recommendations/run-engine.
            asyncio.create_task(
                self._run_periodic("recommendation_engine",
                                   self._run_recommendation_engine_all, 6 * 3600)
            ),
            asyncio.create_task(
                self._run_periodic("pattern_refresh",
                                   self._run_pattern_detection_all, 24 * 3600)
            ),
            # 8:30 AM IST = 03:00 UTC daily brief email
            asyncio.create_task(
                self._run_daily_at_utc("daily_brief",
                                       self._send_daily_briefs,
                                       DAILY_BRIEF_UTC_HOUR, DAILY_BRIEF_UTC_MINUTE)
            ),
            # Hourly: re-activate snoozed recommendations whose condition has fired
            asyncio.create_task(
                self._run_periodic("snooze_monitor",
                                   self._monitor_snoozed_recommendations,
                                   60 * 60, run_on_start=False)
            ),
            # Every 4h: auto-enrich new leads (when autopilot + auto_enrichment on)
            asyncio.create_task(
                self._run_periodic("auto_enrich",
                                   self._enrich_new_leads,
                                   4 * 3600, run_on_start=False)
            ),
            # Every 12h: reactivation cadence
            asyncio.create_task(
                self._run_periodic("reactivation",
                                   self._run_reactivation,
                                   12 * 3600, run_on_start=False)
            ),
            # Every 6h: evaluate A/B experiments and pick winners
            asyncio.create_task(
                self._run_periodic("experiments",
                                   self._evaluate_experiments,
                                   6 * 3600, run_on_start=False)
            ),
            # Weekly: network mining
            asyncio.create_task(
                self._run_periodic("network_miner",
                                   self._mine_networks,
                                   7 * 24 * 3600, run_on_start=False)
            ),
            # Every 10 min: autopilot — auto-approve drafts + auto-reply
            asyncio.create_task(
                self._run_periodic("autopilot",
                                   self._autopilot_pass,
                                   10 * 60, run_on_start=False)
            ),
            # Monday 8 AM IST = Monday 02:30 UTC — self-improvement report.
            # We approximate with a daily check; SelfCritic itself is idempotent.
            asyncio.create_task(
                self._run_periodic("self_critic",
                                   self._self_critique_all,
                                   7 * 24 * 3600, run_on_start=False)
            ),
        ]

    async def stop(self):
        """Stop all periodic tasks."""
        self.running = False
        for task in self.tasks:
            task.cancel()
        self.tasks = []
        logger.info("Scheduler stopped")


scheduler = Scheduler()
