"""ICP decomposer — turn a freeform ICP into discrete, checkable criteria."""
import json
import logging

from app.agents.conviction.schema import Criterion

logger = logging.getLogger(__name__)


class ICPDecomposer:
    def __init__(self, client):
        self.client = client

    async def decompose(self, icp_description: str) -> list[Criterion]:
        system = """You convert a freeform B2B Ideal Customer Profile into a list of DISCRETE,
CHECKABLE criteria. Each criterion must be something you could verify about a company or
person with evidence (a fact, not a vibe).

Return STRICT JSON:
{
  "criteria": [
    {"key": "short_slug", "description": "checkable statement", "must_have": true|false}
  ]
}

Rules:
- 4 to 8 criteria. No more.
- Each 'description' must be verifiable (e.g. "Company has 15-30 employees", "Located in Pune/Mumbai", "Hiring for sales roles in the last 90 days"). NOT "good fit" or "growing fast" unless you make it concrete ("posted >=2 jobs in 60 days").
- Mark must_have=true ONLY for non-negotiables (usually 1-2). Everything else false.
- keys are lowercase snake_case slugs."""
        try:
            text = await self.client.complete_text(
                system=system, user_message=icp_description, max_tokens=900,
            )
            data = self.client.extract_json(text)
            raw = data.get("criteria") if isinstance(data, dict) else None
            criteria = _coerce_criteria(raw)
            if criteria:
                return criteria
        except Exception as e:
            logger.warning(f"ICP decompose failed, using fallback: {e}")
        return _fallback_criteria(icp_description)


def _coerce_criteria(raw) -> list[Criterion]:
    out: list[Criterion] = []
    if not isinstance(raw, list):
        return out
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        desc = (item.get("description") or "").strip()
        if not desc:
            continue
        key = (item.get("key") or f"c{i}").strip().lower().replace(" ", "_")
        out.append(Criterion(
            key=key,
            description=desc,
            weight=1.0,
            must_have=bool(item.get("must_have")),
        ))
    return out[:8]


def _fallback_criteria(icp: str) -> list[Criterion]:
    """Deterministic minimal rubric so the pipeline never stalls."""
    return [
        Criterion(key="industry_match", description=f"Operates in the target space: {icp[:80]}", must_have=True),
        Criterion(key="geography", description="Located in the target geography", must_have=False),
        Criterion(key="decision_maker", description="Identified an actual decision maker (founder/MD/head)", must_have=True),
        Criterion(key="buying_signal", description="Shows a recent buying or growth signal", must_have=False),
        Criterion(key="contactable", description="Has a reachable email or LinkedIn", must_have=False),
    ]
