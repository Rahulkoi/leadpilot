"""Deterministic self-test for the Conviction Engine.

Runs the FULL engine against a built-in fixture using a stub LLM that returns canned
responses — no API calls, no network. Proves the contract live: the engine produces a
qualified, evidence-backed lead for a known-good fixture, and rejects a known-bad one.

Exposed via GET /api/agents/conviction/self-test so you can see a green/red result.
"""
import json

from app.agents.conviction.engine import ConvictionEngine


class StubClient:
    """A deterministic stand-in for ClaudeClient.

    It inspects the system/user prompt to decide which canned JSON to return, so the
    same stub serves the decomposer, evidence hunter, and red-team.
    """

    def __init__(self, evidence_map: dict, disqualifier_map: dict):
        # maps company_name -> list[evidence dict] / list[disqualifier dict]
        self.evidence_map = evidence_map
        self.disqualifier_map = disqualifier_map

    @staticmethod
    def extract_json(text):
        return json.loads(text)

    async def complete_text(self, system: str, user_message: str, max_tokens: int = 1000) -> str:
        # Decomposer
        if "checkable criteria" in system or "DISCRETE" in system:
            return json.dumps({"criteria": [
                {"key": "industry_match", "description": "Operates in B2B SaaS", "must_have": True},
                {"key": "geography", "description": "Based in India", "must_have": False},
                {"key": "buying_signal", "description": "Hiring or funded recently", "must_have": False},
                {"key": "decision_maker", "description": "Is a founder/MD/head", "must_have": True},
            ]})
        # Red-team
        if "skeptical sales director" in system or "disqualify" in system:
            payload = json.loads(user_message)
            company = (payload.get("candidate") or {}).get("company_name", "")
            return json.dumps({"disqualifiers": self.disqualifier_map.get(company, [])})
        return json.dumps({})

    async def complete_with_search(self, system: str, user_message: str, max_tokens: int = 2000) -> str:
        # Evidence hunter
        payload = json.loads(user_message)
        company = (payload.get("candidate") or {}).get("company_name", "")
        return json.dumps({"evidence": self.evidence_map.get(company, [])})


def _fixture_candidates():
    return [
        {  # GOOD — strong cited evidence, contactable, no fatal flaw
            "full_name": "Asha Rao", "title": "Founder", "company_name": "GoodFit Labs",
            "email": "asha@goodfitlabs.in", "linkedin_url": "https://linkedin.com/in/asharao",
            "location": "Bengaluru", "industry": "B2B SaaS",
        },
        {  # BAD — fatal disqualifier (out of business)
            "full_name": "Raj Mehta", "title": "Founder", "company_name": "DeadCo",
            "email": "raj@deadco.in", "location": "Mumbai", "industry": "B2B SaaS",
        },
        {  # BAD — no strong evidence
            "full_name": "Sam Iyer", "title": "Manager", "company_name": "VagueCorp",
            "email": "sam@vaguecorp.in", "location": "Pune", "industry": "B2B SaaS",
        },
    ]


def _fixture_stub():
    evidence_map = {
        "GoodFit Labs": [
            {"criterion_key": "industry_match", "strength": "strong",
             "fact": "Listed as B2B SaaS on their site", "source_url": "https://goodfitlabs.in/about"},
            {"criterion_key": "geography", "strength": "strong",
             "fact": "HQ Bengaluru", "source_url": "https://goodfitlabs.in/contact"},
            {"criterion_key": "buying_signal", "strength": "strong",
             "fact": "Posted 3 sales roles in May 2026", "source_url": "https://linkedin.com/jobs/goodfit"},
            {"criterion_key": "decision_maker", "strength": "strong",
             "fact": "Asha Rao is the founder", "source_url": "https://linkedin.com/in/asharao"},
        ],
        "DeadCo": [
            {"criterion_key": "industry_match", "strength": "strong",
             "fact": "Was a B2B SaaS", "source_url": "https://deadco.in"},
            {"criterion_key": "decision_maker", "strength": "strong",
             "fact": "Raj was founder", "source_url": "https://linkedin.com/in/rajmehta"},
        ],
        "VagueCorp": [
            {"criterion_key": "industry_match", "strength": "weak",
             "fact": "Maybe SaaS, unclear", "source_url": None},
            {"criterion_key": "decision_maker", "strength": "weak",
             "fact": "Sam is a manager, not a decision maker", "source_url": None},
        ],
    }
    disqualifier_map = {
        "DeadCo": [{"severity": "fatal", "reason": "Company ceased operations in 2025."}],
    }
    return StubClient(evidence_map, disqualifier_map)


async def run_self_test() -> dict:
    """Run the engine on the fixture; assert the contract; return a report."""
    stub = _fixture_stub()

    async def source(icp, n):
        return _fixture_candidates()

    engine = ConvictionEngine(client=stub, candidate_source=source)
    result = await engine.run("B2B SaaS founders in India who are hiring", max_candidates=3)

    qualified_names = [d.candidate.get("company_name") for d in result.qualified]
    rejected_names = [d.candidate.get("company_name") for d in result.rejected]

    checks = {
        "produces_at_least_one_qualified": len(result.qualified) >= 1,
        "goodfit_qualified": "GoodFit Labs" in qualified_names,
        "deadco_rejected_fatal": "DeadCo" in rejected_names,
        "vaguecorp_rejected_no_evidence": "VagueCorp" in rejected_names,
        "qualified_has_citations": all(
            any(e.source_url for e in d.evidence) for d in result.qualified
        ),
        "qualified_conviction_above_bar": all(
            d.conviction >= result.threshold for d in result.qualified
        ),
    }
    passed = all(checks.values())
    return {
        "passed": passed,
        "checks": checks,
        "result": result.to_dict(),
        "summary": (
            f"{'PASS' if passed else 'FAIL'} — "
            f"{len(result.qualified)} qualified, {len(result.rejected)} rejected. "
            f"Qualified: {qualified_names}. Rejected: {rejected_names}."
        ),
    }
