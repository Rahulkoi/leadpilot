"""Reply classifier agent — classifies email replies and suggests next actions."""
import logging
from app.agents.claude_client import ClaudeClient

logger = logging.getLogger(__name__)


class ReplyClassifier:
    """Classifies email replies and suggests next actions."""

    def __init__(self):
        self.client = ClaudeClient()

    async def classify(self, original_message: str, reply_text: str, lead_context: dict) -> dict:
        """Classify a reply and suggest next action."""

        system = """You are a sales reply analyst. Classify this email reply and recommend the next action.

Classify the reply into exactly one category:
- INTERESTED: They want to learn more or meet
- OBJECTION: They have a specific concern (identify it)
- NOT_NOW: Timing isn't right but not a hard no
- UNSUBSCRIBE: They want to stop receiving messages
- OUT_OF_OFFICE: Auto-reply / OOO
- WRONG_PERSON: Not the right contact (may refer someone else)
- QUESTION: They're asking for more info before committing

Return JSON:
```json
{
  "classification": "INTERESTED",
  "confidence": 0.9,
  "summary": "brief summary of their reply",
  "sentiment": "positive",
  "suggested_action": "what to do next",
  "draft_response": "if applicable, a draft reply",
  "extracted_info": {
    "referred_person": null,
    "objection_type": null,
    "preferred_time": null,
    "questions_asked": []
  }
}
```"""

        user_message = f"""ORIGINAL MESSAGE WE SENT:
{original_message}

THEIR REPLY:
{reply_text}

LEAD CONTEXT:
Name: {lead_context.get('full_name', 'Unknown')}
Title: {lead_context.get('title', '')}
Company: {lead_context.get('company_name', '')}

Classify this reply and suggest next action. Return as JSON."""

        try:
            response_text = await self.client.complete_text(
                system=system,
                user_message=user_message,
                max_tokens=1024,
            )

            result = self.client.extract_json(response_text)
            logger.info(f"Classified reply: {result.get('classification')}")
            return result

        except Exception as e:
            logger.error(f"Reply classification failed: {e}")
            return {
                "classification": "QUESTION",
                "confidence": 0.3,
                "summary": "Classification failed",
                "sentiment": "neutral",
                "suggested_action": "Review manually",
                "draft_response": None,
                "extracted_info": {},
            }
