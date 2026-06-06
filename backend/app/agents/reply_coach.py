"""Reply quality coach — grades a user's draft reply against learned best practices.

Inputs: the inbound reply (context), the user's draft response, and the workspace's
learned MessagePreferences. Outputs: a grade (0-100), top issues, and a tightened
rewrite the user can copy.
"""
import json
import logging
import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import UserLearningProfile

logger = logging.getLogger(__name__)


class ReplyCoach:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def grade(self, workspace_id: str, inbound_reply: str,
                    user_draft: str, lead_context: dict | None = None) -> dict:
        if not user_draft or not user_draft.strip():
            return {"grade": 0, "issues": ["Empty draft"], "rewrite": None}

        profile = (await self.db.execute(
            select(UserLearningProfile).where(
                UserLearningProfile.workspace_id == uuid.UUID(workspace_id)
            )
        )).scalar_one_or_none()
        prefs = (profile.message_preferences if profile else {}) or {}

        system = """You grade a salesperson's draft reply to a prospect. Be a tough but fair coach.

Return STRICT JSON:
{
  "grade": 0-100,
  "verdict": "send_it | tighten_first | rewrite",
  "issues": [
    "specific issues, each one sentence. examples: 'Too long — 320 words; your top-replied responses are <100.', 'Buries the ask — move CTA to the second sentence.', 'No reference to their actual reply — feels templated.'"
  ],
  "wins": [
    "what's working in the draft (be honest, even if short)"
  ],
  "rewrite": "a tightened version the user can copy-paste. Preserve their voice. Aim for under 100 words unless the prospect's reply demands depth.",
  "next_micro_step": "one tiny thing they could do after sending — e.g., 'set a 3-day follow-up reminder'"
}

Calibrate to the user's LEARNED preferences when available. If their winning messages are short, push for short. If they win with questions, suggest a question opener."""

        payload = json.dumps({
            "inbound_reply_from_prospect": inbound_reply,
            "user_draft_reply": user_draft,
            "lead_context": lead_context or {},
            "learned_winning_patterns": prefs.get("winning_patterns") if isinstance(prefs, dict) else None,
            "learned_losing_patterns": prefs.get("losing_patterns") if isinstance(prefs, dict) else None,
            "optimal_template": prefs.get("optimal_template") if isinstance(prefs, dict) else None,
        }, default=str)

        try:
            text = await self.client.complete_text(
                system=system, user_message=payload, max_tokens=1200,
            )
            data = self.client.extract_json(text)
            if not isinstance(data, dict):
                raise ValueError("non-object grade")
            # Light sanity check on the grade
            g = data.get("grade")
            if not isinstance(g, (int, float)):
                data["grade"] = 60
            else:
                data["grade"] = max(0, min(100, int(g)))
            return data
        except Exception as e:
            logger.exception(f"Reply coach failed: {e}")
            return {
                "grade": 60,
                "verdict": "tighten_first",
                "issues": ["Couldn't score it — try again."],
                "wins": [],
                "rewrite": user_draft.strip(),
                "next_micro_step": "Send when ready and set a 3-day follow-up reminder.",
            }
