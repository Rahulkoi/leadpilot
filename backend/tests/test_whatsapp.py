"""Proof tests for WhatsApp channel — pure logic (no Meta API calls)."""
import hashlib
import hmac

from app.services.whatsapp_service import (
    _normalize_phone, _digits, WhatsAppService,
)


def test_phone_normalize_adds_india_code():
    assert _normalize_phone("98765 43210") == "919876543210"
    assert _normalize_phone("+91-98765-43210") == "919876543210"
    assert _digits("+91 (987) 654-3210") == "919876543210"


def test_signature_verify_valid():
    body = b'{"entry":[]}'
    secret = "shh"
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert WhatsAppService.verify_signature(secret, body, sig) is True


def test_signature_verify_rejects_bad():
    assert WhatsAppService.verify_signature("shh", b"{}", "sha256=deadbeef") is False
    assert WhatsAppService.verify_signature("shh", b"{}", None) is False


def test_signature_skipped_when_no_secret():
    # No app_secret configured → we don't block (return True)
    assert WhatsAppService.verify_signature(None, b"{}", None) is True


def test_webhook_challenge():
    from app.config import settings
    tok = settings.WHATSAPP_VERIFY_TOKEN
    assert WhatsAppService.verify_challenge("subscribe", tok, "12345") == "12345"
    assert WhatsAppService.verify_challenge("subscribe", "wrong", "12345") is None
