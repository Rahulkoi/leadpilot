"""Lead researcher agent — deep research on each lead using Claude + web search."""
import logging
from app.agents.claude_client import ClaudeClient

logger = logging.getLogger(__name__)


class LeadResearcher:
    """Deep-researches a lead to build context for personalization."""

    def __init__(self):
        self.client = ClaudeClient()

    async def research(self, lead: dict, icp_description: str) -> dict:
        """Research a specific lead/company using Claude with web search."""

        system = """You are a sales research analyst. Research this person and company thoroughly.

Find and summarize:
1. COMPANY OVERVIEW — what they do, size, founding year, recent news
2. DECISION MAKER — their background, how long in role, career history
3. SIGNALS — any recent events (hiring, funding, product launches, awards, job changes)
4. PAIN POINTS — based on their industry and role, what likely keeps them up at night
5. PERSONALIZATION HOOKS — specific things to reference in outreach (posts, articles, company news)
6. ICP SCORE — rate 0-100 how well they match the ICP:
   - 90-100: Perfect match, strong signals
   - 70-89: Good match, some signals
   - 50-69: Partial match
   - Below 50: Weak match

Return your analysis as JSON:
```json
{
  "company_overview": "...",
  "decision_maker_background": "...",
  "signals": ["signal 1", "signal 2"],
  "pain_points": ["pain 1", "pain 2"],
  "personalization_hooks": ["hook 1", "hook 2"],
  "icp_score": 75,
  "score_reasoning": "...",
  "summary": "Brief overall summary..."
}
```"""

        user_message = f"""Research this lead:

Person: {lead.get('full_name', 'Unknown')}, {lead.get('title', 'Unknown Title')} at {lead.get('company_name', 'Unknown Company')}
LinkedIn: {lead.get('linkedin_url', 'Not available')}
Location: {lead.get('location', 'Unknown')}
Industry: {lead.get('industry', 'Unknown')}

ICP to score against: {icp_description}

Search the web for detailed information about this person and their company. Return your analysis as JSON."""

        try:
            response_text = await self.client.complete_with_search(
                system=system,
                user_message=user_message,
                max_tokens=4096,
            )

            research = self.client.extract_json(response_text)
            logger.info(f"Researched {lead.get('full_name')}: score={research.get('icp_score')}")
            return research

        except Exception as e:
            logger.error(f"Research failed for {lead.get('full_name')}: {e}")
            # Return minimal research data
            return {
                "company_overview": "",
                "summary": f"Research failed: {str(e)}",
                "signals": [],
                "icp_score": 50,
                "score_reasoning": "Research failed, default score assigned",
            }
