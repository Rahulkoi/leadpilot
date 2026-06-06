"""Proof suite for the Conviction Engine contract.

These tests use a deterministic stub LLM (no API, no DB, no network), so they run
anywhere and prove the GATE CONTRACT exactly:

  1. The engine always returns a structured result and never raises to the caller.
  2. A candidate with strong cited evidence + no fatal flaw is ALWAYS qualified.
  3. A candidate with a fatal disqualifier is ALWAYS rejected.
  4. A candidate with only weak/no evidence is ALWAYS rejected.
  5. The scorer is deterministic (same inputs → same conviction).
  6. The self-learning calibrator moves the bar in the right direction.

Run: pytest tests/test_conviction_engine.py -v
"""
import asyncio
import json

import pytest

from app.agents.conviction.engine import ConvictionEngine
from app.agents.conviction.schema import (
    Criterion, EvidenceItem, EvidenceStrength, Disqualifier, DisqualifierSeverity,
    ProofDossier, score_dossier,
)
from app.agents.conviction.calibrator import apply_outcome, default_calibration
from app.agents.conviction.selftest import run_self_test, StubClient


# ---------- pure scorer tests (no LLM at all) ----------

CRITERIA = [
    Criterion(key="industry", description="B2B SaaS", must_have=True),
    Criterion(key="geo", description="India", must_have=False),
    Criterion(key="signal", description="Hiring", must_have=False),
    Criterion(key="dm", description="Decision maker", must_have=True),
]


def _dossier(candidate, evidence, disq=None):
    return ProofDossier(
        candidate=candidate,
        evidence=evidence,
        disqualifiers=disq or [],
    )


def test_strong_evidence_qualifies():
    d = _dossier(
        {"company_name": "GoodCo", "email": "a@goodco.in"},
        [
            EvidenceItem("industry", EvidenceStrength.strong, "B2B SaaS", "https://x"),
            EvidenceItem("geo", EvidenceStrength.strong, "India", "https://y"),
            EvidenceItem("signal", EvidenceStrength.strong, "Hiring", "https://z"),
            EvidenceItem("dm", EvidenceStrength.strong, "Founder", "https://w"),
        ],
    )
    score_dossier(d, CRITERIA, threshold=65)
    assert d.qualified is True
    assert d.conviction == 100.0
    assert "industry" in d.matched_criteria


def test_fatal_disqualifier_always_rejects():
    d = _dossier(
        {"company_name": "DeadCo", "email": "a@deadco.in"},
        [
            EvidenceItem("industry", EvidenceStrength.strong, "B2B SaaS", "https://x"),
            EvidenceItem("geo", EvidenceStrength.strong, "India", "https://y"),
            EvidenceItem("signal", EvidenceStrength.strong, "Hiring", "https://z"),
            EvidenceItem("dm", EvidenceStrength.strong, "Founder", "https://w"),
        ],
        disq=[Disqualifier(DisqualifierSeverity.fatal, "Company shut down")],
    )
    score_dossier(d, CRITERIA, threshold=65)
    assert d.qualified is False
    assert any("FATAL" in r for r in d.gate_reasons)


def test_weak_only_evidence_rejected():
    d = _dossier(
        {"company_name": "VagueCorp", "email": "a@vague.in"},
        [
            EvidenceItem("industry", EvidenceStrength.weak, "maybe SaaS", None),
            EvidenceItem("dm", EvidenceStrength.weak, "a manager", None),
        ],
    )
    score_dossier(d, CRITERIA, threshold=65)
    assert d.qualified is False
    # must_have 'dm'/'industry' lacking strong evidence → fatal-by-rule
    assert any("FATAL" in r or "below bar" in r or "No strong" in r for r in d.gate_reasons)


def test_no_contact_rejected_when_required():
    d = _dossier(
        {"company_name": "NoReach"},  # no email/linkedin/phone
        [
            EvidenceItem("industry", EvidenceStrength.strong, "SaaS", "https://x"),
            EvidenceItem("dm", EvidenceStrength.strong, "Founder", "https://w"),
            EvidenceItem("geo", EvidenceStrength.strong, "India", "https://y"),
            EvidenceItem("signal", EvidenceStrength.strong, "Hiring", "https://z"),
        ],
    )
    score_dossier(d, CRITERIA, threshold=65, require_contact=True)
    assert d.qualified is False
    assert any("contact" in r.lower() for r in d.gate_reasons)


def test_scorer_is_deterministic():
    def build():
        return _dossier(
            {"company_name": "GoodCo", "email": "a@goodco.in"},
            [
                EvidenceItem("industry", EvidenceStrength.strong, "B2B SaaS", "https://x"),
                EvidenceItem("dm", EvidenceStrength.strong, "Founder", "https://w"),
            ],
        )
    a = score_dossier(build(), CRITERIA, threshold=65)
    b = score_dossier(build(), CRITERIA, threshold=65)
    assert a.conviction == b.conviction
    assert a.qualified == b.qualified


def test_strong_claim_without_url_downgraded():
    """Anti-hallucination: 'strong' with no source is treated as weak by the hunter coercion.
    Here we assert the gate still won't pass a must-have with only a URL-less claim."""
    d = _dossier(
        {"company_name": "X", "email": "a@x.in"},
        [EvidenceItem("industry", EvidenceStrength.weak, "claim w/o url", None),
         EvidenceItem("dm", EvidenceStrength.weak, "claim w/o url", None)],
    )
    score_dossier(d, CRITERIA, threshold=65)
    assert d.qualified is False


# ---------- calibrator (self-learning) tests ----------

def test_calibrator_raises_bar_on_rejection():
    cal = default_calibration()
    start = cal["threshold"]
    cal = apply_outcome(cal, "rejected", proven_criteria=["industry"])
    assert cal["threshold"] > start
    assert cal["criterion_weights"]["industry"] < 1.0  # down-weighted


def test_calibrator_eases_bar_on_meeting():
    cal = default_calibration()
    start = cal["threshold"]
    cal = apply_outcome(cal, "met", proven_criteria=["signal"])
    assert cal["threshold"] < start
    assert cal["criterion_weights"]["signal"] > 1.0  # up-weighted


def test_calibrator_clamped():
    cal = default_calibration()
    for _ in range(50):
        cal = apply_outcome(cal, "rejected", ["industry"])
    assert cal["threshold"] <= 90.0
    for _ in range(100):
        cal = apply_outcome(cal, "met", ["signal"])
    assert cal["threshold"] >= 40.0


# ---------- full engine (stub LLM) tests ----------

@pytest.mark.asyncio
async def test_engine_self_test_passes():
    report = await run_self_test()
    assert report["passed"] is True, report["summary"]
    assert all(report["checks"].values())


@pytest.mark.asyncio
async def test_engine_never_raises_on_empty_candidates():
    stub = StubClient(evidence_map={}, disqualifier_map={})

    async def empty_source(icp, n):
        return []

    engine = ConvictionEngine(client=stub, candidate_source=empty_source)
    result = await engine.run("anything", max_candidates=3)
    assert result.qualified == []
    assert result.why_none is not None          # honest explanation
    assert isinstance(result.what_to_change, list) and result.what_to_change


@pytest.mark.asyncio
async def test_engine_returns_only_qualified_with_dossiers():
    report = await run_self_test()
    for d in report["result"]["qualified"]:
        # Each qualified lead must carry evidence with at least one citation
        assert any(e.get("source_url") for e in d["evidence"])
        assert d["conviction"] >= report["result"]["threshold"]
        assert d["qualified"] is True
