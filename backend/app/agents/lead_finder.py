"""Lead finder agent — finds leads matching an ICP using Claude + web search."""
import logging
from app.agents.claude_client import ClaudeClient

logger = logging.getLogger(__name__)


class LeadFinder:
    """Finds leads matching an ICP description using Claude + web search."""

    def __init__(self):
        self.client = ClaudeClient()

    async def find(self, icp_description: str, max_leads: int = 10) -> list[dict]:
        """Find leads matching the ICP using Claude with web search."""

        system = """You are a B2B lead generation specialist. Given an Ideal Customer Profile (ICP),
your job is to find real people and companies that match this profile.

Use the web_search tool to search for real businesses and professionals.
Search multiple queries to get diverse results.

For each lead found, extract:
- full_name (the decision maker)
- title (their job title)
- company_name
- linkedin_url (if findable)
- email (if publicly available, otherwise null)
- location
- industry
- source (where you found them)
- why_match (brief reason they match the ICP)

IMPORTANT: Return your final answer as a JSON array of lead objects.
Find at least the requested number of leads. Be thorough — search different angles.

Format your final response as:
```json
[
  {
    "full_name": "...",
    "title": "...",
    "company_name": "...",
    "linkedin_url": "...",
    "email": null,
    "location": "...",
    "industry": "...",
    "source": "...",
    "why_match": "..."
  }
]
```"""

        user_message = f"""Find {max_leads} leads matching this Ideal Customer Profile:

{icp_description}

Search the web for real companies and people that match. Use multiple search queries to find diverse results.
Return exactly a JSON array of lead objects."""

        try:
            response_text = await self.client.complete_with_search(
                system=system,
                user_message=user_message,
                max_tokens=8192,
            )

            leads = self.client.extract_json(response_text)
            if isinstance(leads, dict):
                # Maybe wrapped in an object
                leads = leads.get("leads", [leads])
            if not isinstance(leads, list):
                leads = [leads]

            logger.info(f"Found {len(leads)} leads for ICP: {icp_description[:50]}")
            return leads[:max_leads]

        except Exception as e:
            logger.error(f"Lead finding failed: {e}")
            raise
