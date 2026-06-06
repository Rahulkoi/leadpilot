"""Pre-meeting briefing agent — generates a one-pager for an upcoming meeting.

Sources: lead profile, conversation history, recent web context about the company,
and the user's prior wins for matching case studies. Outputs talking points, likely
objections, and a suggested opener.
"""
import json
import logging
import uuid
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.claude_client import ClaudeClient
from app.models import Lead, LeadStatus, MeetingRequest, Message

logger = logging.getLogger(__name__)


class MeetingBriefer:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.client = ClaudeClient()

    async def brief(self, workspace_id: str, meeting_id: str) -> dict:
        meeting = (await self.db.execute(
            select(MeetingRequest).where(MeetingRequest.id == uuid.UUID(meeting_id))
        )).scalar_one_or_none()
        if not meeting:
            return {"error": "meeting_not_found"}

        lead = (await self.db.execute(
            select(Lead).where(Lead.id == meeting.lead_id)
        )).scalar_one_or_none()
        if not lead:
            return {"error": "lead_not_found"}

        # Last 5 messages exchanged
        msgs = (await self.db.execute(
            select(Message)
            .where(Message.lead_id == lead.id)
            .order_by(Message.created_at.desc())
            .limit(5)
        )).scalars().all()
        thread = [
            {
                "type": m.message_type.value if m.message_type else None,
                "body": (m.body or "")[:500],
                "reply_text": (m.reply_text or "")[:500] if m.reply_text else None,
                "sent_at": m.sent_at.isoformat() if m.sent_at else None,
            }
            for m in reversed(msgs)
        ]

        # Past wins in same industry for case-study matching
        wins = (await self.db.execute(
            select(Lead).where(
                Lead.workspace_id == uuid.UUID(workspace_id),
                Lead.id != lead.id,
                Lead.status == LeadStatus.meeting_booked,
            ).limit(20)
        )).scalars().all()
        matching_wins = [
            {"company": w.company_name, "industry": w.industry, "city": w.location}
            for w in wins
            if w.industry and lead.industry and w.industry.lower() == lead.industry.lower()
        ][:5]

        system = """You are a senior sales-enablement researcher preparing a one-page briefing
for a salesperson 60 minutes before a meeting. Use web_search to find recent (last 90 days)
news, posts, or signals about the company. Be CRISP — every line should be useful.

Return STRICT JSON:
{
  "headline": "one sentence summary of who you're meeting and why it matters",
  "company_snapshot": {
    "what_they_do": "1-2 sentences",
    "stage_or_size": "...",
    "recent_news": ["bullet 1", "bullet 2"]
  },
  "decision_maker": {
    "background": "1-2 sentence read on the person",
    "likely_priorities": ["bullet 1", "bullet 2"],
    "communication_style_guess": "formal | consultative | direct"
  },
  "likely_objections": [
    {"objection": "...", "your_response": "1-2 sentences"}
  ],
  "case_studies_to_mention": ["Mention X — same industry, similar size"],
  "suggested_opener": "1-2 sentences the salesperson can literally say at the start",
  "questions_to_ask": ["specific discovery question 1", "specific discovery question 2"],
  "watch_outs": "one short sentence about something specific to be careful with"
}
Cite sources implicitly in the recent_news bullets (e.g., 'Hiring 5 sales roles — Naukri, May 2026').
Be conservative — if you don't have data, say so rather than invent.
"""
        payload = json.dumps({
            "lead": {
                "name": lead.full_name,
                "title": lead.title,
                "company_name": lead.company_name,
                "industry": lead.industry,
                "city": lead.location,
                "linkedin_url": lead.linkedin_url,
                "signals": lead.signals or [],
                "company_info": (lead.company_info or "")[:600],
            },
            "recent_thread": thread,
            "user_past_wins_in_same_industry": matching_wins,
            "today": datetime.utcnow().isoformat(),
        }, default=str)

        try:
            text = await self.client.complete_with_search(
                system=system, user_message=payload, max_tokens=2500,
            )
            data = self.client.extract_json(text)
            if not isinstance(data, dict):
                raise ValueError("non-object briefing")
            data["meeting_id"] = str(meeting.id)
            data["lead_id"] = str(lead.id)
            data["generated_at"] = datetime.utcnow().isoformat()
            return data
        except Exception as e:
            logger.exception(f"Meeting briefing failed for {meeting_id}: {e}")
            return self._fallback(lead, meeting)

    def _fallback(self, lead: Lead, meeting: MeetingRequest) -> dict:
        return {
            "headline": f"Meeting with {lead.full_name} at {lead.company_name}",
            "company_snapshot": {
                "what_they_do": lead.company_info or "Research limited — check LinkedIn before the call.",
                "stage_or_size": "",
                "recent_news": [],
            },
            "decision_maker": {
                "background": f"{lead.title or 'Decision maker'} at {lead.company_name or 'their company'}.",
                "likely_priorities": ["Growth", "Cost", "Risk"],
                "communication_style_guess": "consultative",
            },
            "likely_objections": [
                {"objection": "Price/budget concerns", "your_response": "Anchor on ROI: show payback within X months."},
            ],
            "case_studies_to_mention": [],
            "suggested_opener": f"Hi {lead.full_name.split()[0] if lead.full_name else 'there'}, thanks for making time. Mind if I start by understanding what made you take this call?",
            "questions_to_ask": [
                "What prompted you to look at this now?",
                "What does success look like for you in the next 90 days?",
            ],
            "watch_outs": "No recent context — keep the call discovery-heavy, don't pitch too early.",
            "meeting_id": str(meeting.id),
            "lead_id": str(lead.id),
        }
