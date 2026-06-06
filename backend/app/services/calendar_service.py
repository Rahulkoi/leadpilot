"""Google Calendar — free/busy lookup + slot proposal.

Re-uses the existing Gmail OAuth integration row (Integration.provider='gmail') and
expects the calendar.events / calendar.freebusy scope to have been granted. If not,
falls back to deterministic suggestions (next 3 business days, 10/14/16 IST).

NOTE: to enable the real Calendar path, add the scope when initiating Gmail OAuth:
    https://www.googleapis.com/auth/calendar.events
    https://www.googleapis.com/auth/calendar.freebusy
The user has to re-consent.
"""
import logging
import uuid
from datetime import datetime, time, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Integration

logger = logging.getLogger(__name__)

CAL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.freebusy",
]

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_SLOT_HOURS_IST = [10, 14, 16]  # 10am, 2pm, 4pm IST
SLOT_DURATION_MIN = 30


class CalendarService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def propose_slots(self, workspace_id: str,
                            count: int = 3) -> list[dict]:
        """Return `count` proposed slots in the next 5 business days that don't clash
        with the user's Calendar (when wiring is available) — else deterministic defaults."""
        slots = self._candidate_slots(count=count * 3)
        busy = await self._fetch_busy(workspace_id, slots[0]["start_utc"], slots[-1]["end_utc"])
        if busy is None:
            # No calendar access — return the first `count` candidates as-is
            return slots[:count]

        free = [s for s in slots if not self._overlaps_any(s, busy)]
        return free[:count] or slots[:count]

    async def create_event(self, workspace_id: str, summary: str,
                           description: str, attendee_email: str,
                           start_utc: datetime, end_utc: datetime) -> dict | None:
        """Create a Calendar event with a Google Meet link. Returns the event payload."""
        try:
            service = await self._build_service(workspace_id)
            if service is None:
                return None
            body = {
                "summary": summary,
                "description": description,
                "start": {"dateTime": start_utc.isoformat(), "timeZone": "UTC"},
                "end": {"dateTime": end_utc.isoformat(), "timeZone": "UTC"},
                "attendees": [{"email": attendee_email}],
                "conferenceData": {
                    "createRequest": {
                        "requestId": uuid.uuid4().hex,
                        "conferenceSolutionKey": {"type": "hangoutsMeet"},
                    },
                },
            }
            ev = service.events().insert(
                calendarId="primary",
                body=body,
                conferenceDataVersion=1,
                sendUpdates="all",
            ).execute()
            return ev
        except Exception as e:
            logger.exception(f"Calendar event create failed: {e}")
            return None

    # ---------- internals ----------

    def _candidate_slots(self, count: int) -> list[dict]:
        slots = []
        now_ist = datetime.now(IST)
        day = now_ist + timedelta(days=1)  # start tomorrow
        # Skip to weekday
        while len(slots) < count:
            if day.weekday() < 5:  # Mon-Fri
                for h in DEFAULT_SLOT_HOURS_IST:
                    s_ist = day.replace(hour=h, minute=0, second=0, microsecond=0)
                    e_ist = s_ist + timedelta(minutes=SLOT_DURATION_MIN)
                    slots.append({
                        "start_utc": s_ist.astimezone(timezone.utc),
                        "end_utc": e_ist.astimezone(timezone.utc),
                        "ist_label": s_ist.strftime("%A %d %b · %I:%M %p IST"),
                    })
                    if len(slots) >= count:
                        break
            day += timedelta(days=1)
            if (day - now_ist).days > 7:
                break
        return slots

    async def _fetch_busy(self, workspace_id: str, since: datetime,
                          until: datetime) -> list[dict] | None:
        """Return list of {start_utc, end_utc} busy windows from Google Calendar."""
        try:
            service = await self._build_service(workspace_id)
            if service is None:
                return None
            req = {
                "timeMin": since.isoformat(),
                "timeMax": until.isoformat(),
                "items": [{"id": "primary"}],
            }
            res = service.freebusy().query(body=req).execute()
            busy = res.get("calendars", {}).get("primary", {}).get("busy", [])
            return [
                {
                    "start_utc": datetime.fromisoformat(b["start"].replace("Z", "+00:00")),
                    "end_utc": datetime.fromisoformat(b["end"].replace("Z", "+00:00")),
                }
                for b in busy
            ]
        except Exception as e:
            logger.warning(f"Calendar free/busy lookup failed: {e}")
            return None

    @staticmethod
    def _overlaps_any(slot: dict, busy: list[dict]) -> bool:
        s, e = slot["start_utc"], slot["end_utc"]
        for b in busy:
            if s < b["end_utc"] and e > b["start_utc"]:
                return True
        return False

    async def _build_service(self, workspace_id: str):
        """Build a Google Calendar service from the workspace's gmail integration tokens."""
        try:
            from googleapiclient.discovery import build
            from google.oauth2.credentials import Credentials
            from google.auth.transport.requests import Request as GoogleRequest
        except ImportError:
            logger.warning("Google Calendar client libraries not installed.")
            return None

        integration = (await self.db.execute(
            select(Integration).where(
                Integration.workspace_id == uuid.UUID(workspace_id),
                Integration.provider == "gmail",
            )
        )).scalar_one_or_none()
        if not integration:
            return None

        creds = Credentials(
            token=integration.access_token,
            refresh_token=integration.refresh_token,
            client_id=settings.GOOGLE_CLIENT_ID,
            client_secret=settings.GOOGLE_CLIENT_SECRET,
            token_uri="https://oauth2.googleapis.com/token",
            scopes=CAL_SCOPES,
        )
        try:
            if creds.expired and creds.refresh_token:
                creds.refresh(GoogleRequest())
                integration.access_token = creds.token
                integration.token_expiry = creds.expiry
                await self.db.commit()
        except Exception as e:
            logger.warning(f"Calendar token refresh failed: {e}")
            return None
        try:
            return build("calendar", "v3", credentials=creds, cache_discovery=False)
        except Exception as e:
            logger.warning(f"Calendar service build failed: {e}")
            return None
