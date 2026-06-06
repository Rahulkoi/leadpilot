# LeadPilot — QA summary, features, and known gaps

This document records what was exercised in the backend, bugs that were fixed, how to re-run checks, and what is **not** fully wired yet.

## Automated API test

From `leadpilot/backend` with PostgreSQL running and migrations applied:

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest tests/ -v
```

The suite runs **one async integration flow** (see `tests/test_api_flow.py`) so SQLAlchemy/asyncpg use a single event loop and connection behavior stays consistent.

Covered in that flow:

- `GET /api/health`
- `POST /api/auth/register` and duplicate-email rejection (`400`)
- `GET /api/dashboard/stats`, `/api/dashboard/activity`
- `POST /api/campaigns`, `GET /api/campaigns`, `GET /api/campaigns/{id}`
- `GET /api/leads`, invalid `?status=` → `400`
- `GET /api/messages`
- `GET /api/analytics/overview`
- `GET /api/settings/gmail/status`

## Bugs fixed during this pass

1. **PostgreSQL type mismatch (registration / any workspace write)**  
   Alembic `001` stores enum-like fields as `VARCHAR`, while SQLAlchemy used **native PostgreSQL `ENUM` types** (e.g. `workspaceplan`), which do not exist in migrated databases.  
   **Fix:** all such columns now use `Enum(..., native_enum=False)` so values persist as strings and match the schema.

2. **`GET /api/leads` / `GET /api/messages` filters**  
   Query params were compared to enum columns as raw strings.  
   **Fix:** validate and coerce via `LeadStatus(...)` / `MessageStatus(...)`, with `400` on invalid values.

3. **Message JSON serialization**  
   Building `MessageResponse` from ORM `__dict__` was brittle with enums.  
   **Fix:** `message_to_response()` in `app/schemas/message.py` used by list/detail endpoints.

4. **Reply classification on inbound replies**  
   Assigning a raw string into `ReplyClassification` could break on invalid model output.  
   **Fix:** try/except `ReplyClassification(value)` and set `None` when invalid.

5. **`PUT /api/settings/workspace`**  
   Request body is now explicitly `Body(...)` so JSON maps reliably to a dict.

6. **Frontend API errors**  
   FastAPI often returns `detail` as a **list** (validation errors).  
   **Fix:** `formatErrorPayload()` in `frontend/src/api.js` so the UI shows readable text.

7. **Dev observability**  
   Unhandled exceptions log a full traceback when `APP_ENV=development`.

## Manual / browser flows (not automated here)

Run **backend** (`uvicorn`) and **frontend** (`npm run dev`), then walk through:

| Area | Suggested checks |
|------|-------------------|
| Landing | `/` renders; links to login/register |
| Register / login | Session stored; redirect to dashboard |
| Campaigns | Create campaign (ICP ≥ 10 chars); list/detail |
| Run campaign | Needs valid `ANTHROPIC_API_KEY`; long-running pipeline |
| Leads / messages | List; lead detail; approve/reject message (API-backed) |
| Settings | Gmail/HubSpot status; workspace key/value save |
| Analytics | Charts load when `GET /api/analytics/*` succeed |

## Known product gaps (by design / not finished)

- **Gmail send:** `EmailService.send_email` exists but is **not** called from approve, campaign run, or `SequenceRunner` (runner only logs “ready to send”).
- **Background scheduler:** `Scheduler` is **not** started in `app/main.py` `lifespan`, so sequence advancement does not run on an hourly timer unless you start it yourself.
- **Inbound Gmail / webhooks:** Reply handling is implemented in code paths such as `SequenceRunner.handle_reply` but there is **no** poller/webhook hooked to Gmail in the routes reviewed here.

Use this section when scoping the next milestone (e.g. “wire send on approve” + “start scheduler in lifespan” + “Gmail push or poll”).

## Environment reminders

- **Postgres + Redis** via `docker compose` in `leadpilot/`.
- **Migrations:** `alembic upgrade head` from `backend/`.
- **Secrets:** `ANTHROPIC_API_KEY`, `JWT_SECRET`, Google/HubSpot client IDs in `backend/.env` for full integration behavior.
