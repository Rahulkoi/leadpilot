"""WhatsApp Cloud API — connect, send, and the Meta webhook (verify + inbound)."""
import logging
import uuid
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.auth.dependencies import get_current_user, get_current_workspace
from app.auth.models import User, Workspace
from app.models import Message, MessageStatus
from app.services.whatsapp_service import WhatsAppService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/whatsapp", tags=["whatsapp"])


@router.get("/status")
async def status(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    return await WhatsAppService(db).get_status(str(workspace.id))


@router.post("/connect")
async def connect(
    payload: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Store WhatsApp Cloud API credentials for this workspace.

    Required: access_token, phone_number_id.
    Optional: waba_id, app_secret, default_template, default_lang.
    """
    token = payload.get("access_token")
    pnid = payload.get("phone_number_id")
    if not token or not pnid:
        raise HTTPException(status_code=400, detail="access_token and phone_number_id are required")
    return await WhatsAppService(db).connect(
        str(workspace.id),
        access_token=token,
        phone_number_id=pnid,
        waba_id=payload.get("waba_id"),
        app_secret=payload.get("app_secret"),
        default_template=payload.get("default_template"),
        default_lang=payload.get("default_lang", "en"),
    )


@router.post("/send/{message_id}")
async def send(
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
    workspace: Workspace = Depends(get_current_workspace),
):
    """Send an approved channel=whatsapp message to its lead now."""
    msg = (await db.execute(
        select(Message).where(Message.id == message_id, Message.workspace_id == workspace.id)
    )).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")
    ok = await WhatsAppService(db).send_message_record(str(message_id), str(workspace.id))
    if not ok:
        raise HTTPException(status_code=502, detail="WhatsApp send failed (check connection, template, or opt-out)")
    return {"status": "sent"}


# ---------- Meta webhook (single endpoint, multi-tenant by phone_number_id) ----------

@router.get("/webhook")
async def webhook_verify(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    """Meta calls this once to verify the webhook URL."""
    challenge = WhatsAppService.verify_challenge(hub_mode, hub_verify_token, hub_challenge)
    if challenge is None:
        raise HTTPException(status_code=403, detail="verification failed")
    return PlainTextResponse(content=challenge)


@router.post("/webhook")
async def webhook_receive(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Inbound messages + delivery statuses from Meta."""
    raw = await request.body()
    sig = request.headers.get("X-Hub-Signature-256")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid JSON")

    svc = WhatsAppService(db)

    # Signature check against the matching workspace's app_secret (best-effort).
    # We look up by phone_number_id in the payload to find the right app_secret.
    pnid = None
    try:
        pnid = body["entry"][0]["changes"][0]["value"]["metadata"]["phone_number_id"]
    except Exception:
        pass
    if pnid:
        integ = await svc._integration_by_pnid(pnid)
        app_secret = (integ.metadata_ or {}).get("app_secret") if integ else None
        if not WhatsAppService.verify_signature(app_secret, raw, sig):
            raise HTTPException(status_code=403, detail="bad signature")

    handled = await svc.handle_webhook(body)
    return {"handled": handled}
