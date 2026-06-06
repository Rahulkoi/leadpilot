"""Discover the user's REAL ICP from behaviour (which often differs from stated)."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import (
    positive_leads, rejected_leads, workspace_summary, truncate_list,
)

logger = logging.getLogger(__name__)


class ICPRefiner:
    """Analyse behaviour to surface the actual ICP, not the stated one."""

    MIN_DATA_POINTS = 5

    def __init__(self):
        self.client = ClaudeClient()

    async def analyze(self, db: AsyncSession, workspace_id: str) -> dict:
        positives = truncate_list(await positive_leads(db, workspace_id), 40)
        negatives = truncate_list(await rejected_leads(db, workspace_id), 40)
        summary = await workspace_summary(db, workspace_id)

        # Collect stated ICPs from campaigns
        stated_icps = [c["icp_description"] for c in summary["campaigns"]]

        total_interactions = len(positives) + len(negatives)
        if total_interactions < self.MIN_DATA_POINTS:
            return {
                "real_icp": None,
                "icp_vs_reality_gaps": [],
                "confidence": 0.1,
                "data_points_analyzed": total_interactions,
                "note": (
                    f"Need at least {self.MIN_DATA_POINTS} positive/negative lead interactions. "
                    f"Have {total_interactions}. Showing preliminary signals only."
                ),
            }

        system = """You are a sales data scientist. Analyse this user's actual behaviour to
discover their REAL Ideal Customer Profile — which often diverges from what they stated.

Return strict JSON:
{
  "real_icp": {
    "ideal_company_size": "the actual sweet spot",
    "ideal_industries": ["ranked by conversion"],
    "ideal_cities": ["ranked by success"],
    "ideal_company_age": "years-in-business sweet spot or null",
    "ideal_decision_maker_title": "who actually says yes",
    "ideal_revenue_range": "or null if unknown",
    "key_signals_that_predict_conversion": ["..."],
    "hidden_patterns": ["non-obvious things the user probably doesn't realise"]
  },
  "icp_vs_reality_gaps": [
    {"stated": "...", "actual": "...", "recommendation": "..."}
  ],
  "confidence": 0.0-1.0,
  "data_points_analyzed": int
}

Be SPECIFIC. Use numbers. Never say "medium-sized companies"; say "15-30 employees based on
8 of 12 positive interactions in this range". If a field can't be inferred, set it to null."""

        user_message = json.dumps({
            "stated_icps": stated_icps,
            "approved_or_positive_leads": [
                _lead_for_prompt(l) for l in positives
            ],
            "rejected_leads": [_lead_for_prompt(l) for l in negatives],
            "meeting_count": summary["meeting_count"],
            "total_leads": summary["total_leads"],
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=user_message, max_tokens=2500,
            )
            result = self.client.extract_json(text)
            result.setdefault("data_points_analyzed", total_interactions)
            return result
        except Exception as e:
            logger.exception(f"ICP refinement failed: {e}")
            return {
                "real_icp": None,
                "icp_vs_reality_gaps": [],
                "confidence": 0.0,
                "data_points_analyzed": total_interactions,
                "error": str(e),
            }


def _lead_for_prompt(lead) -> dict:
    return {
        "company": lead.company_name,
        "industry": lead.industry,
        "city": lead.location,
        "title": lead.title,
        "icp_score": lead.icp_score,
        "signals": lead.signals or [],
        "status": lead.status.value if lead.status else None,
        "source": lead.source,
    }
