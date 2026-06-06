"""Conviction Engine — evidence-gated, self-debating, self-learning lead generation.

Flow:  decompose ICP → generate candidates → (per candidate) gather cited evidence
       → red-team → deterministic score+gate → keep only qualified → learn.

Design contract (proven by tests):
  * Always returns a structured ConvictionResult — never raises to the caller.
  * Every qualified lead carries a full ProofDossier (criteria, cited evidence, conviction).
  * Candidates without strong cited evidence OR with a fatal disqualifier are rejected.
  * If nothing qualifies, returns qualified=[] plus honest 'why' + 'what_to_change'.
"""
import asyncio
import logging
from dataclasses import dataclass, field

from app.agents.conviction.calibrator import (
    apply_outcome, default_calibration, weighted_criteria,
)
from app.agents.conviction.decomposer import ICPDecomposer
from app.agents.conviction.evidence import EvidenceHunter
from app.agents.conviction.red_team import RedTeam
from app.agents.conviction.schema import (
    Criterion, ProofDossier, score_dossier,
)

logger = logging.getLogger(__name__)


@dataclass
class ConvictionResult:
    qualified: list[ProofDossier] = field(default_factory=list)
    rejected: list[ProofDossier] = field(default_factory=list)
    criteria: list[Criterion] = field(default_factory=list)
    threshold: float = 65.0
    why_none: str | None = None
    what_to_change: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "qualified": [d.to_dict() for d in self.qualified],
            "rejected": [d.to_dict() for d in self.rejected],
            "criteria": [c.to_dict() for c in self.criteria],
            "threshold": round(self.threshold, 1),
            "qualified_count": len(self.qualified),
            "rejected_count": len(self.rejected),
            "why_none": self.why_none,
            "what_to_change": self.what_to_change,
        }


class ConvictionEngine:
    """Inject a `client` (ClaudeClient or a stub) and optional `candidate_source`."""

    def __init__(self, client, candidate_source=None, calibration: dict | None = None,
                 require_contact: bool = True, require_strong_evidence: bool = True):
        self.client = client
        self.candidate_source = candidate_source  # async callable(icp, n) -> list[dict]
        self.calibration = calibration or default_calibration()
        self.require_contact = require_contact
        self.require_strong_evidence = require_strong_evidence
        self.decomposer = ICPDecomposer(client)
        self.hunter = EvidenceHunter(client)
        self.red_team = RedTeam(client)

    async def run(self, icp_description: str, max_candidates: int = 8) -> ConvictionResult:
        threshold = float(self.calibration.get("threshold", 65.0))

        # 1. Decompose ICP → criteria, apply learned weights
        try:
            criteria = await self.decomposer.decompose(icp_description)
        except Exception as e:
            logger.exception(f"Decompose failed hard: {e}")
            criteria = []
        criteria = weighted_criteria(criteria, self.calibration)

        # 2. Generate candidates
        candidates = await self._candidates(icp_description, max_candidates)
        if not candidates:
            return ConvictionResult(
                qualified=[], rejected=[], criteria=criteria, threshold=threshold,
                why_none="No candidates returned by the search step.",
                what_to_change=[
                    "Broaden the ICP geography or industry slightly.",
                    "Check that web search / API key is configured.",
                ],
            )

        # 3+4. For each candidate: gather evidence + red-team (concurrently per candidate)
        dossiers: list[ProofDossier] = []
        sem = asyncio.Semaphore(4)

        async def process(cand: dict) -> ProofDossier:
            async with sem:
                evidence = await self.hunter.gather(cand, criteria)
                disq = await self.red_team.challenge(cand, criteria, evidence)
            return ProofDossier(candidate=cand, evidence=evidence, disqualifiers=disq)

        results = await asyncio.gather(
            *[process(c) for c in candidates], return_exceptions=True
        )
        for r in results:
            if isinstance(r, Exception):
                logger.warning(f"Candidate processing error: {r}")
                continue
            dossiers.append(r)

        # 5+6. Deterministic score + gate
        qualified, rejected = [], []
        for d in dossiers:
            score_dossier(
                d, criteria,
                threshold=threshold,
                require_contact=self.require_contact,
                require_strong_evidence=self.require_strong_evidence,
            )
            (qualified if d.qualified else rejected).append(d)

        # Sort qualified by conviction desc — best first
        qualified.sort(key=lambda d: d.conviction, reverse=True)

        result = ConvictionResult(
            qualified=qualified, rejected=rejected, criteria=criteria, threshold=threshold,
        )
        if not qualified:
            result.why_none = self._diagnose(rejected, threshold)
            result.what_to_change = self._suggest_changes(rejected, criteria)
        return result

    async def _candidates(self, icp: str, n: int) -> list[dict]:
        if self.candidate_source is not None:
            try:
                cands = await self.candidate_source(icp, n)
                return cands or []
            except Exception as e:
                logger.warning(f"Custom candidate source failed: {e}")
                return []
        # Default: reuse the existing LeadFinder
        try:
            from app.agents.lead_finder import LeadFinder
            finder = LeadFinder()
            return await finder.find(icp, max_leads=n)
        except Exception as e:
            logger.warning(f"LeadFinder candidate gen failed: {e}")
            return []

    def _diagnose(self, rejected: list[ProofDossier], threshold: float) -> str:
        if not rejected:
            return "No candidates made it to scoring."
        n_fatal = sum(1 for d in rejected if any("FATAL" in r for r in d.gate_reasons))
        n_lowconv = sum(1 for d in rejected if any("below bar" in r for r in d.gate_reasons))
        n_noevid = sum(1 for d in rejected if any("No strong cited" in r for r in d.gate_reasons))
        return (
            f"{len(rejected)} candidates evaluated, 0 passed the bar ({threshold:.0f}). "
            f"{n_fatal} had fatal disqualifiers, {n_lowconv} scored too low, "
            f"{n_noevid} lacked any strong cited evidence."
        )

    def _suggest_changes(self, rejected: list[ProofDossier], criteria: list[Criterion]) -> list[str]:
        tips = []
        # Which criteria are chronically unmatched?
        unmatched_counts: dict[str, int] = {}
        for d in rejected:
            for k in d.unmatched_criteria:
                unmatched_counts[k] = unmatched_counts.get(k, 0) + 1
        if unmatched_counts and rejected:
            worst = max(unmatched_counts, key=unmatched_counts.get)
            desc = next((c.description for c in criteria if c.key == worst), worst)
            tips.append(f"Criterion '{desc}' was unmet for most candidates — consider relaxing it.")
        tips.append("Lower the conviction bar in calibration if you want more (lower-quality) leads.")
        tips.append("Or broaden the ICP and re-run — the gate keeps quality high regardless.")
        return tips

    # ----- learning -----

    def learn(self, outcome: str, proven_criteria: list[str] | None = None) -> dict:
        """Update in-memory calibration. Caller persists via Calibrator."""
        self.calibration = apply_outcome(self.calibration, outcome, proven_criteria)
        return self.calibration
