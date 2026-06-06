"""Message drafter agent — writes personalized outreach using Claude."""
import logging
from app.agents.claude_client import ClaudeClient

logger = logging.getLogger(__name__)


class MessageDrafter:
    """Drafts personalized outreach messages."""

    def __init__(self):
        self.client = ClaudeClient()

    async def draft(self, lead: dict, research: dict, campaign_settings: dict) -> dict:
        """Draft personalized outreach based on research."""

        tone = campaign_settings.get("tone", "professional but human")
        channel = campaign_settings.get("channel", "email")

        system = f"""You are an expert B2B copywriter specializing in cold outreach.

Write a personalized {channel} message to this prospect.

RULES:
- Keep it under 150 words
- Lead with THEIR pain/situation, not your product
- Reference something specific from research (a recent post, company news, etc.)
- One clear CTA (suggest a specific time frame for a call)
- No buzzwords, no "I hope this finds you well", no "leverage", no "synergy"
- Sound like a real human who did their homework, not a sales bot
- If email: include a subject line (under 8 words, curiosity-driven)
- Tone: {tone}

Return a JSON object with FOUR messages — opener, followup_1 (sent day 5),
followup_2 (sent day 10), and followup_3 (breakup, sent day 15). Each followup must
hit a fresh angle; followup_3 is the final "closing the loop" touch — extremely short,
no ask, leaves the door open.

```json
{{
  "subject": "Email subject line",
  "body": "The email body text",
  "personalization_notes": "Why this was personalized this way",
  "followup_1": {{
    "subject": "Follow-up subject",
    "body": "Follow-up body (shorter, different angle)",
    "personalization_notes": "..."
  }},
  "followup_2": {{
    "subject": "Second follow-up subject",
    "body": "Second follow-up body (different angle, shorter still)",
    "personalization_notes": "..."
  }},
  "followup_3": {{
    "subject": "Closing the loop",
    "body": "Final breakup message (2-3 sentences, no ask, leaves door open)",
    "personalization_notes": "..."
  }}
}}
```"""

        user_message = f"""Write outreach for this prospect:

PROSPECT:
Name: {lead.get('full_name', 'Unknown')}
Title: {lead.get('title', 'Unknown')}
Company: {lead.get('company_name', 'Unknown')}
Email: {lead.get('email', 'Not available')}

RESEARCH:
{research.get('summary', 'No research available')}

Company: {research.get('company_overview', '')}
Signals: {', '.join(research.get('signals', []))}
Pain Points: {', '.join(research.get('pain_points', []))}
Personalization Hooks: {', '.join(research.get('personalization_hooks', []))}

Write the opener email, followup_1, followup_2, and followup_3 (breakup). Return as JSON."""

        try:
            response_text = await self.client.complete_text(
                system=system,
                user_message=user_message,
                max_tokens=2048,
            )

            draft = self.client.extract_json(response_text)
            logger.info(f"Drafted message for {lead.get('full_name')}: {draft.get('subject', '')[:50]}")
            return draft

        except Exception as e:
            logger.error(f"Drafting failed for {lead.get('full_name')}: {e}")
            raise
