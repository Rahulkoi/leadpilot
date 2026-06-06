"""Learn from leads the user rejected or ignored — negative filters for the recommender."""
import json
import logging
from collections import Counter
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import rejected_leads, positive_leads

logger = logging.getLogger(__name__)


class RejectionLearner:
    """Discover what the user systematically doesn't want."""

    def __init__(self):
        self.client = ClaudeClient()

    async def analyze_rejections(self, db: AsyncSession, workspace_id: str) -> dict:
        negatives = await rejected_leads(db, workspace_id)
        positives = await positive_leads(db, workspace_id)

        if len(negatives) < 3:
            return {
                "negative_signals": [],
                "adjusted_filters": {},
                "note": "Not enough rejection data yet to learn from.",
            }

        # Heuristic baseline from counts — the model refines this with reasoning
        neg_cities = Counter(l.location for l in negatives if l.location)
        pos_cities = Counter(l.location for l in positives if l.location)
        neg_industries = Counter(l.industry for l in negatives if l.industry)
        neg_titles = Counter(l.title for l in negatives if l.title)

        exclude_cities = [c for c, n in neg_cities.items() if n >= 3 and pos_cities.get(c, 0) == 0]
        exclude_industries = [i for i, n in neg_industries.items() if n >= 3]
        exclude_titles = [t for t, n in neg_titles.items() if n >= 3]

        system = """You analyse what a salesperson REJECTED to learn negative filters for future
recommendations. Return strict JSON:

{
  "negative_signals": [
    {
      "pattern": "what the user doesn't want",
      "evidence": "rejected X of Y leads with this attribute",
      "action": "stop recommending leads with this attribute"
    }
  ],
  "adjusted_filters": {
    "exclude_cities": [...],
    "exclude_industries": [...],
    "exclude_titles": [...]
  }
}

Only include filters with strong evidence (3+ rejections AND no positive offsets)."""

        user_message = json.dumps({
            "rejected_examples": [_summary(l) for l in negatives[:30]],
            "positive_examples_for_contrast": [_summary(l) for l in positives[:20]],
            "heuristic_baseline": {
                "exclude_cities": exclude_cities,
                "exclude_industries": exclude_industries,
                "exclude_titles": exclude_titles,
            },
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=user_message, max_tokens=1500,
            )
            result = self.client.extract_json(text)
            # Merge: trust the model but keep heuristic floor
            filters = result.get("adjusted_filters", {}) or {}
            filters.setdefault("exclude_cities", exclude_cities)
            filters.setdefault("exclude_industries", exclude_industries)
            filters.setdefault("exclude_titles", exclude_titles)
            result["adjusted_filters"] = filters
            return result
        except Exception as e:
            logger.exception(f"Rejection learning failed: {e}")
            return {
                "negative_signals": [],
                "adjusted_filters": {
                    "exclude_cities": exclude_cities,
                    "exclude_industries": exclude_industries,
                    "exclude_titles": exclude_titles,
                },
                "error": str(e),
            }


def _summary(lead) -> dict:
    return {
        "company": lead.company_name,
        "industry": lead.industry,
        "city": lead.location,
        "title": lead.title,
        "icp_score": lead.icp_score,
    }
