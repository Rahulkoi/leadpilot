"""Monitor snoozed recommendations and re-activate them when the condition fires.

Examples of conditions the user can attach when snoozing:
- when_funding         — re-activate when the lead's company announces funding
- when_hiring          — re-activate when they post new job openings
- when_product_launch  — re-activate when they launch a new product
- when_office_expansion — re-activate when they open a new office/branch
- when_leadership_change — re-activate when a relevant decision maker joins

A snoozed rec is also auto-activated when `snoozed_until` passes, with no condition
check needed — that path is handled directly in this module too.
"""
import json
import logging
import uuid
from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import Recommendation

logger = logging.getLogger(__name__)

# Per-cycle cap so a workspace with hundreds of snoozed recs doesn't burn the LLM quota.
MAX_CHECKS_PER_CYCLE = 10
# Don't re-check a conditional snooze more often than this.
MIN_RECHECK_HOURS = 12


CONDITION_PROMPTS = {
    "when_funding": (
        "raised new funding, closed an investment round, or announced an investor"
    ),
    "when_hiring": (
        "posted new job openings, especially decision-maker or growth roles"
    ),
    "when_product_launch": (
        "launched a new product, opened pre-orders, or announced an upcoming launch"
    ),
    "when_office_expansion": (
        "opened a new office, expanded to a new city, or announced a branch"
    ),
    "when_leadership_change": (
        "hired a new senior leader or had a decision maker join/leave"
    ),
    "when_award_or_certification": (
        "won an award, certification, or recognition relevant to growth or compliance"
    ),
}


class SnoozeMonitor:
    """Find conditional snoozes that should wake up and re-activate them."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def run(self) -> dict:
        """Scan snoozed recs, re-activate ones whose condition has fired or whose
        time-snooze has elapsed. Returns a small summary for logging."""
        now = datetime.utcnow()

        # Time-based wakes — no LLM call needed.
        time_wakes = await self._reactivate_expired_time_snoozes(now)

        # Conditional wakes — LLM-checked, capped per cycle.
        conditional_wakes = await self._check_conditional_snoozes(now)

        return {
            "time_wakes": time_wakes,
            "conditional_wakes": conditional_wakes,
        }

    async def _reactivate_expired_time_snoozes(self, now: datetime) -> int:
        q = select(Recommendation).where(
            Recommendation.status == "snoozed",
            Recommendation.snoozed_until.isnot(None),
            Recommendation.snoozed_until <= now,
            Recommendation.snooze_condition.is_(None),
        )
        rows = (await self.db.execute(q)).scalars().all()
        for rec in rows:
            rec.status = "pending"
            rec.snoozed_until = None
        if rows:
            await self.db.commit()
        return len(rows)

    async def _check_conditional_snoozes(self, now: datetime) -> int:
        cutoff = now - timedelta(hours=MIN_RECHECK_HOURS)

        q = (
            select(Recommendation)
            .where(
                Recommendation.status == "snoozed",
                Recommendation.snooze_condition.isnot(None),
            )
            .order_by(Recommendation.snoozed_until.asc().nullsfirst())
            .limit(MAX_CHECKS_PER_CYCLE * 4)  # over-fetch; we filter by signal_data below
        )
        rows = (await self.db.execute(q)).scalars().all()

        # Filter to ones we haven't checked recently. We track last-check timestamp
        # inside signal_data['_snooze_last_check'] to avoid a schema migration.
        candidates = []
        for rec in rows:
            sd = rec.signal_data or {}
            last = sd.get("_snooze_last_check")
            if last:
                try:
                    last_dt = datetime.fromisoformat(last)
                    if last_dt > cutoff:
                        continue
                except (TypeError, ValueError):
                    pass
            candidates.append(rec)
            if len(candidates) >= MAX_CHECKS_PER_CYCLE:
                break

        if not candidates:
            return 0

        woke = 0
        for rec in candidates:
            try:
                fired = await self._condition_fired(rec)
            except Exception as e:
                logger.warning(f"Snooze condition check failed for {rec.id}: {e}")
                fired = False

            sd = dict(rec.signal_data or {})
            sd["_snooze_last_check"] = now.isoformat()
            rec.signal_data = sd

            if fired:
                rec.status = "pending"
                rec.snoozed_until = None
                # Stamp the wake-up reason so the UI/email brief can explain it.
                rec.explanation = (
                    (rec.explanation or "")
                    + f" [auto-woke: condition '{rec.snooze_condition}' fired]"
                ).strip()
                woke += 1

        await self.db.commit()
        return woke

    async def _condition_fired(self, rec: Recommendation) -> bool:
        sd = rec.signal_data or {}
        lead_data = sd.get("lead") or sd.get("existing_client") or sd
        company = (
            lead_data.get("company_name")
            or lead_data.get("company")
            or (rec.title or "").split("—")[0].strip()
        )
        if not company:
            return False

        cond = rec.snooze_condition or ""
        instruction = CONDITION_PROMPTS.get(cond, cond)

        system = (
            "You verify whether a specific corporate event has occurred for a single "
            "company in the last 21 days. Search the web. Be conservative: only return "
            "true if there is concrete, dated evidence. Return strict JSON: "
            '{"fired": true|false, "evidence": "one sentence with source"}.'
        )
        user = json.dumps({
            "company_name": company,
            "industry": lead_data.get("industry"),
            "city": lead_data.get("city") or lead_data.get("location"),
            "country": lead_data.get("country") or "India",
            "condition": cond,
            "instruction": (
                f"Has {company} {instruction} in the last 21 days? "
                "Only say true with a dated public source."
            ),
        })

        text = await self.client.complete_with_search(
            system=system, user_message=user, max_tokens=600,
        )
        try:
            data = self.client.extract_json(text)
        except Exception:
            return False

        if isinstance(data, dict):
            return bool(data.get("fired"))
        return False
