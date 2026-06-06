"""Red-team — an adversarial agent that TRIES to disqualify a candidate.

This is the 'self-debate' half of the engine. The evidence hunter argues FOR the
candidate; the red-team argues AGAINST. Only candidates that survive both make it
to the gate. Pure agentic: generator vs. critic.
"""
import json
import logging

from app.agents.conviction.schema import (
    Criterion, Disqualifier, DisqualifierSeverity, EvidenceItem,
)

logger = logging.getLogger(__name__)


class RedTeam:
    def __init__(self, client):
        self.client = client

    async def challenge(self, candidate: dict, criteria: list[Criterion],
                        evidence: list[EvidenceItem]) -> list[Disqualifier]:
        system = """You are a skeptical sales director. Your job is to find reasons this lead is
a BAD use of the rep's time. Be adversarial but fair — only raise real, defensible concerns.

Severity guide:
- "fatal": a dealbreaker (wrong country, company shut down, not actually a decision maker,
           competitor-owned, obviously out of ICP, no real business).
- "major": a serious doubt (evidence is thin, signals are stale, role mismatch).
- "minor": a small caveat (hard to reach, smaller than ideal).

If you genuinely cannot find a real problem, return an empty list. Do NOT invent concerns.

Return STRICT JSON:
{
  "disqualifiers": [
    {"severity": "fatal|major|minor", "reason": "one specific sentence"}
  ]
}"""
        payload = json.dumps({
            "candidate": candidate,
            "criteria": [{"key": c.key, "description": c.description} for c in criteria],
            "evidence_found": [
                {"criterion_key": e.criterion_key, "strength": e.strength.value,
                 "fact": e.fact, "source_url": e.source_url}
                for e in evidence
            ],
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=payload, max_tokens=1200,
            )
            data = self.client.extract_json(text)
            raw = data.get("disqualifiers") if isinstance(data, dict) else data
            return _coerce_disqualifiers(raw)
        except Exception as e:
            logger.warning(f"Red-team failed for {candidate.get('company_name')}: {e}")
            # On failure, raise no disqualifiers — let the evidence gate decide alone.
            return []


def _coerce_disqualifiers(raw) -> list[Disqualifier]:
    out: list[Disqualifier] = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        reason = (item.get("reason") or "").strip()
        if not reason:
            continue
        out.append(Disqualifier(
            severity=DisqualifierSeverity.coerce(item.get("severity")),
            reason=reason,
        ))
    return out
