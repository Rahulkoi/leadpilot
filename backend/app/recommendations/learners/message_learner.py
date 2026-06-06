"""Learn what MESSAGING works — opener style, length, CTA, tone, etc."""
import json
import logging
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.recommendations._data import workspace_messages, truncate_list
from app.models import MessageStatus, ReplyClassification

logger = logging.getLogger(__name__)


class MessageLearner:
    """Analyse message body vs outcome and surface winning copywriting patterns."""

    MIN_DATA_POINTS = 8

    def __init__(self):
        self.client = ClaudeClient()

    async def analyze(self, db: AsyncSession, workspace_id: str) -> dict:
        msgs = await workspace_messages(db, workspace_id)
        if len(msgs) < self.MIN_DATA_POINTS:
            return {
                "winning_patterns": [],
                "losing_patterns": [],
                "optimal_template": None,
                "ab_test_suggestions": [],
                "note": f"Need {self.MIN_DATA_POINTS}+ messages. Have {len(msgs)}.",
            }

        positive_classes = {ReplyClassification.interested, ReplyClassification.question}
        positives = []
        negatives = []
        for m in msgs:
            payload = {
                "subject": m.subject,
                "body": m.body,
                "type": m.message_type.value if m.message_type else None,
                "status": m.status.value if m.status else None,
                "reply_classification": m.reply_classification.value if m.reply_classification else None,
            }
            if m.status == MessageStatus.replied and m.reply_classification in positive_classes:
                positives.append(payload)
            elif m.status in (MessageStatus.sent, MessageStatus.delivered) and not m.replied_at:
                negatives.append(payload)

        system = """You are a world-class sales copywriting analyst. Find what works and what
doesn't in this user's outreach. Return strict JSON:

{
  "winning_patterns": [
    {"pattern": "...", "example": "...", "sample_size": int, "confidence": "high|medium|low"}
  ],
  "losing_patterns": [
    {"pattern": "...", "recommendation": "..."}
  ],
  "optimal_template": {
    "subject_line_formula": "...",
    "opening_line_formula": "...",
    "body_structure": "...",
    "cta_formula": "...",
    "ideal_length": "...",
    "language_recommendation": "..."
  },
  "ab_test_suggestions": ["..."]
}

Analyse: openers, subjects, CTAs, tone, length, personalisation type, questions vs statements,
social proof, competitor mentions. Cite numbers from the data."""

        user_message = json.dumps({
            "messages_with_positive_outcome": truncate_list(positives, 25),
            "messages_with_no_reply": truncate_list(negatives, 25),
            "total_messages": len(msgs),
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=user_message, max_tokens=2500,
            )
            return self.client.extract_json(text)
        except Exception as e:
            logger.exception(f"Message learning failed: {e}")
            return {
                "winning_patterns": [],
                "losing_patterns": [],
                "optimal_template": None,
                "ab_test_suggestions": [],
                "error": str(e),
            }
