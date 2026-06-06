"""Evidence hunter — for one candidate, gather cited facts mapping to each criterion."""
import json
import logging

from app.agents.conviction.schema import (
    Criterion, EvidenceItem, EvidenceStrength,
)

logger = logging.getLogger(__name__)


class EvidenceHunter:
    def __init__(self, client):
        self.client = client

    async def gather(self, candidate: dict, criteria: list[Criterion]) -> list[EvidenceItem]:
        crit_block = [{"key": c.key, "description": c.description} for c in criteria]

        system = """You are a rigorous research analyst. For ONE candidate company/person, find
evidence for EACH criterion. Use web_search. Be brutally honest about strength.

For each criterion return one evidence entry:
- strength: "strong" ONLY if you found an explicit, citable fact with a source URL.
            "weak" if it's inferred/indirect with no hard source.
            "none" if you found nothing supporting it.
- fact: the specific fact you found (or "no evidence found")
- source_url: the URL backing a 'strong' claim (null otherwise)

NEVER mark "strong" without a real source_url. NEVER invent facts or URLs.

Return STRICT JSON:
{
  "evidence": [
    {"criterion_key": "...", "strength": "strong|weak|none", "fact": "...", "source_url": "https://... or null"}
  ]
}"""
        payload = json.dumps({
            "candidate": candidate,
            "criteria": crit_block,
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system, user_message=payload, max_tokens=2500,
            )
            data = self.client.extract_json(text)
            raw = data.get("evidence") if isinstance(data, dict) else data
            return _coerce_evidence(raw, {c.key for c in criteria})
        except Exception as e:
            logger.warning(f"Evidence gather failed for {candidate.get('company_name')}: {e}")
            # No evidence → the gate will (correctly) reject. Honest failure.
            return []


def _coerce_evidence(raw, valid_keys: set[str]) -> list[EvidenceItem]:
    out: list[EvidenceItem] = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        key = (item.get("criterion_key") or "").strip().lower().replace(" ", "_")
        if key not in valid_keys:
            continue
        strength = EvidenceStrength.coerce(item.get("strength"))
        url = item.get("source_url")
        if url in ("", "null", "none", "N/A"):
            url = None
        # Guard: a "strong" claim with no URL is downgraded to weak (anti-hallucination).
        if strength == EvidenceStrength.strong and not url:
            strength = EvidenceStrength.weak
        out.append(EvidenceItem(
            criterion_key=key,
            strength=strength,
            fact=(item.get("fact") or "").strip() or "no evidence found",
            source_url=url,
        ))
    return out
