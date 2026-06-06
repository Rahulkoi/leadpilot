"""Typed structures + the PURE-PYTHON conviction scorer and quality gate.

The whole point of this module: the *gate decision* is deterministic and provable.
LLMs supply judgment (criteria, evidence strength, disqualifiers) upstream, but the
moment that judgment is turned into "qualified / rejected" is plain arithmetic with
no model in the loop — which is what the test suite pins down.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class EvidenceStrength(str, Enum):
    none = "none"          # 0.0 — no evidence found for this criterion
    weak = "weak"          # 0.5 — indirect/inferred, no hard source
    strong = "strong"      # 1.0 — explicit, cited fact

    @property
    def value_num(self) -> float:
        return {"none": 0.0, "weak": 0.5, "strong": 1.0}[self.value]

    @classmethod
    def coerce(cls, raw: Any) -> "EvidenceStrength":
        if isinstance(raw, cls):
            return raw
        s = str(raw or "none").strip().lower()
        if s in ("strong", "high", "confirmed", "explicit"):
            return cls.strong
        if s in ("weak", "medium", "inferred", "indirect", "partial"):
            return cls.weak
        return cls.none


class DisqualifierSeverity(str, Enum):
    fatal = "fatal"        # auto-reject regardless of score
    major = "major"        # subtract a big penalty
    minor = "minor"        # subtract a small penalty

    @classmethod
    def coerce(cls, raw: Any) -> "DisqualifierSeverity":
        s = str(raw or "minor").strip().lower()
        if s in ("fatal", "dealbreaker", "blocker"):
            return cls.fatal
        if s in ("major", "serious", "high"):
            return cls.major
        return cls.minor


@dataclass
class Criterion:
    key: str                     # short slug, e.g. "company_size"
    description: str             # human description, e.g. "15-30 employees"
    weight: float = 1.0          # learned weight; default equal
    must_have: bool = False      # if True and unmet → fatal

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class EvidenceItem:
    criterion_key: str
    strength: EvidenceStrength
    fact: str                    # the specific cited fact
    source_url: str | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["strength"] = self.strength.value
        return d


@dataclass
class Disqualifier:
    severity: DisqualifierSeverity
    reason: str

    def to_dict(self) -> dict:
        d = asdict(self)
        d["severity"] = self.severity.value
        return d


@dataclass
class ProofDossier:
    """Everything needed to PROVE (or refute) a candidate's fit."""
    candidate: dict                              # name/title/company/etc.
    evidence: list[EvidenceItem] = field(default_factory=list)
    disqualifiers: list[Disqualifier] = field(default_factory=list)
    # filled by the scorer:
    conviction: float = 0.0
    qualified: bool = False
    gate_reasons: list[str] = field(default_factory=list)
    matched_criteria: list[str] = field(default_factory=list)
    unmatched_criteria: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "candidate": self.candidate,
            "evidence": [e.to_dict() for e in self.evidence],
            "disqualifiers": [d.to_dict() for d in self.disqualifiers],
            "conviction": round(self.conviction, 1),
            "qualified": self.qualified,
            "gate_reasons": self.gate_reasons,
            "matched_criteria": self.matched_criteria,
            "unmatched_criteria": self.unmatched_criteria,
        }


# ---------- the deterministic core ----------

# Penalty applied to conviction per disqualifier severity.
DISQUALIFIER_PENALTY = {
    DisqualifierSeverity.fatal: 100.0,   # effectively zeroes it (also hard-rejected)
    DisqualifierSeverity.major: 25.0,
    DisqualifierSeverity.minor: 8.0,
}


def score_dossier(
    dossier: ProofDossier,
    criteria: list[Criterion],
    *,
    threshold: float,
    require_contact: bool = True,
    require_strong_evidence: bool = True,
) -> ProofDossier:
    """Compute conviction + qualify/reject. Pure function — no I/O, no model.

    Rules (all deterministic):
      1. conviction = 100 * Σ(weight_i · strength_i) / Σ(weight_i), using the BEST
         evidence found per criterion.
      2. Apply disqualifier penalties.
      3. A must_have criterion with no strong evidence → fatal.
      4. Qualified iff: conviction >= threshold AND no fatal disqualifier AND
         (>=1 strong cited evidence if require_strong_evidence) AND
         (a contact handle exists if require_contact).
    """
    by_key = {c.key: c for c in criteria}
    total_weight = sum(max(0.0, c.weight) for c in criteria) or 1.0

    # Best strength per criterion
    best: dict[str, EvidenceStrength] = {}
    has_citation_for: dict[str, bool] = {}
    for ev in dossier.evidence:
        if ev.criterion_key not in by_key:
            continue
        cur = best.get(ev.criterion_key, EvidenceStrength.none)
        if ev.strength.value_num > cur.value_num:
            best[ev.criterion_key] = ev.strength
        if ev.source_url and ev.strength == EvidenceStrength.strong:
            has_citation_for[ev.criterion_key] = True

    weighted = 0.0
    matched, unmatched = [], []
    fatal_reasons: list[str] = []
    for c in criteria:
        strength = best.get(c.key, EvidenceStrength.none)
        weighted += c.weight * strength.value_num
        if strength.value_num >= 1.0:
            matched.append(c.key)
        elif strength.value_num <= 0.0:
            unmatched.append(c.key)
        # must-have unmet → fatal
        if c.must_have and strength.value_num < 1.0:
            fatal_reasons.append(f"Required criterion unmet: {c.description}")

    conviction = 100.0 * (weighted / total_weight)

    # Disqualifier penalties + fatal detection
    has_fatal = bool(fatal_reasons)
    for d in dossier.disqualifiers:
        conviction -= DISQUALIFIER_PENALTY.get(d.severity, 0.0)
        if d.severity == DisqualifierSeverity.fatal:
            has_fatal = True
            fatal_reasons.append(d.reason)
    conviction = max(0.0, min(100.0, conviction))

    # Strong-evidence + contact gates
    has_strong = any(s == EvidenceStrength.strong for s in best.values())
    cand = dossier.candidate or {}
    has_contact = bool(cand.get("email") or cand.get("linkedin_url") or cand.get("phone"))

    reasons: list[str] = []
    qualified = True
    if has_fatal:
        qualified = False
        reasons.extend(f"FATAL: {r}" for r in fatal_reasons)
    if conviction < threshold:
        qualified = False
        reasons.append(f"Conviction {conviction:.0f} below bar {threshold:.0f}")
    if require_strong_evidence and not has_strong:
        qualified = False
        reasons.append("No strong cited evidence for any criterion")
    if require_contact and not has_contact:
        qualified = False
        reasons.append("No contactable handle (email/linkedin/phone)")
    if qualified:
        reasons.append(f"Passed: conviction {conviction:.0f} ≥ {threshold:.0f}, "
                       f"{len(matched)} criteria proven, survived red-team")

    dossier.conviction = conviction
    dossier.qualified = qualified
    dossier.gate_reasons = reasons
    dossier.matched_criteria = matched
    dossier.unmatched_criteria = unmatched
    return dossier
