"""Offline unit & integration tests for the OpenBSP (open-bsp-api) WhatsApp webhook adapter."""

from __future__ import annotations

import io
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.config import Settings
from app.main import create_app
from app.openbsp import (
    BTN_ANALYZE_NOW,
    BTN_CONSENT_NO,
    BTN_CONSENT_YES,
    BTN_SYM_URGENT,
    OpenBSPSessionStore,
    _is_safe_media_url,
    verify_webhook_secret,
)


def _sample_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (480, 400), (150, 108, 82))
    draw = ImageDraw.Draw(img)
    for x in range(10, 470, 24):
        draw.line((x, 0, x, 400), fill=(110, 72, 54), width=3)
    draw.ellipse((150, 110, 320, 280), fill=(112, 66, 48))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def _openbsp_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "vlm_provider": "mock",
        "vlm_base_url": "http://localhost:11434/v1",
        "vlm_api_key": "",
        "vlm_model": "mock-offline-v1",
        "vlm_input_cost_per_1m": 1.5,
        "vlm_output_cost_per_1m": 7.5,
        "vlm_step1_model": "",
        "vlm_step1_input_cost_per_1m": 0.3,
        "vlm_step1_output_cost_per_1m": 2.5,
        "vlm_structured_output_mode": "json_object",
        "vlm_service_tier": "standard",
        "vlm_max_retries": 0,
        "vlm_send_image_on_escalation": True,
        "vlm_always_escalate_step2": True,
        "vlm_timeout_seconds": 10.0,
        "environment": "test",
        "log_level": "WARNING",
        "cors_origins": ("http://localhost:5173",),
        "max_upload_bytes": 3 * 1024 * 1024,
        "rate_limit_requests_per_minute": 30,
        "trust_proxy_headers": False,
        "openbsp_enabled": True,
        "openbsp_base_url": "https://demo.supabase.co",
        "openbsp_supabase_anon_key": "anon-test",
        "openbsp_api_key": "org-test",
        "openbsp_webhook_secret": "whsec-test-123",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


class _FakeMessenger:
    def __init__(self, media_bytes: bytes) -> None:
        self.sent: list[dict[str, Any]] = []
        self._media_bytes = media_bytes

    async def send_message(
        self,
        *,
        organization_id: str,
        conversation_id: str,
        contact_id: str,
        payload: dict[str, Any],
        organization_address: str = "",
        conversation_address: str = "",
        handoff_recommended: bool = False,
    ) -> None:
        self.sent.append(
            {
                "organization_id": organization_id,
                "conversation_id": conversation_id,
                "contact_id": contact_id,
                "organization_address": organization_address,
                "conversation_address": conversation_address,
                "payload": payload,
                "handoff_recommended": handoff_recommended,
            }
        )

    async def download_media(self, url: str, *, max_bytes: int) -> bytes:
        assert url.startswith("https://")
        assert max_bytes > 0
        return self._media_bytes


def test_webhook_secret_and_media_url_guards() -> None:
    assert verify_webhook_secret("abc", "abc") is True
    assert verify_webhook_secret("abc", "xyz") is False
    assert verify_webhook_secret("abc", "") is False
    assert _is_safe_media_url("https://example.supabase.co/storage/v1/object/a.jpg") is True
    assert _is_safe_media_url("http://host.docker.internal:54321/obj.jpg") is True
    assert _is_safe_media_url("http://169.254.169.254/latest/meta-data") is False


def test_openbsp_endpoint_disabled_and_unauthorized_gates() -> None:
    disabled_client = TestClient(create_app(settings=_openbsp_settings(openbsp_enabled=False)))
    assert disabled_client.post("/api/integrations/openbsp/webhook", json={}).status_code == 503

    enabled_client = TestClient(
        create_app(
            settings=_openbsp_settings(),
            openbsp_messenger=_FakeMessenger(_sample_jpeg_bytes()),
        )
    )
    bad = enabled_client.post(
        "/api/integrations/openbsp/webhook",
        headers={"X-OpenBSP-Secret": "wrong"},
        json={"conversation_id": "conv-1", "text": "hi"},
    )
    assert bad.status_code == 401


def test_openbsp_full_whatsapp_flow_and_handoff() -> None:
    messenger = _FakeMessenger(_sample_jpeg_bytes())
    client = TestClient(
        create_app(
            settings=_openbsp_settings(),
            openbsp_messenger=messenger,
        )
    )
    headers = {"X-OpenBSP-Secret": "whsec-test-123"}

    # 1. Greeting triggers consent buttons (Supabase INSERT trigger wrapper)
    r1 = client.post(
        "/api/integrations/openbsp/webhook",
        headers=headers,
        json={
            "type": "INSERT",
            "table": "messages",
            "record": {
                "organization_id": "org-1",
                "conversation_id": "conv-1",
                "contact_id": "ct-1",
                "direction": "inbound",
                "type": "text",
                "text": "Hi",
            },
        },
    )
    assert r1.status_code == 200
    assert r1.json()["action"] == "requested_consent"
    assert messenger.sent[-1]["payload"]["type"] == "interactive"

    # 2. User consents via button reply
    r2 = client.post(
        "/api/integrations/openbsp/webhook",
        headers=headers,
        json={
            "organization_id": "org-1",
            "conversation_id": "conv-1",
            "contact_id": "ct-1",
            "content": {"interactive": {"button_reply": {"id": BTN_CONSENT_YES}}},
        },
    )
    assert r2.status_code == 200
    assert r2.json()["action"] == "consent_accepted"

    # 3. User sends skin photo -> EXIF stripped in RAM, offers 3 quick-reply buttons
    r3 = client.post(
        "/api/integrations/openbsp/webhook",
        headers=headers,
        json={
            "organization_id": "org-1",
            "conversation_id": "conv-1",
            "contact_id": "ct-1",
            "media_url": "https://demo.supabase.co/storage/v1/object/skin.jpg",
        },
    )
    assert r3.status_code == 200
    assert r3.json()["action"] == "photo_staged"
    assert len(messenger.sent[-1]["payload"]["interactive"]["action"]["buttons"]) == 3

    # 4. User taps Analyze now -> runs pipeline, clears photo from session, sends formatted summary
    r4 = client.post(
        "/api/integrations/openbsp/webhook",
        headers=headers,
        json={
            "organization_id": "org-1",
            "conversation_id": "conv-1",
            "contact_id": "ct-1",
            "button_id": BTN_ANALYZE_NOW,
        },
    )
    assert r4.status_code == 200
    assert r4.json()["action"] == "triage_sent"
    body = messenger.sent[-1]["payload"]["text"]["body"]
    assert "Non-diagnostic visual observations only" in body


def test_openbsp_urgent_button_triggers_112_and_handoff() -> None:
    messenger = _FakeMessenger(_sample_jpeg_bytes())
    client = TestClient(
        create_app(
            settings=_openbsp_settings(),
            openbsp_messenger=messenger,
        )
    )
    headers = {"X-OpenBSP-Secret": "whsec-test-123"}

    client.post(
        "/api/integrations/openbsp/webhook",
        headers=headers,
        json={"conversation_id": "conv-u", "contact_id": "ct-u", "button_id": BTN_CONSENT_YES},
    )
    client.post(
        "/api/integrations/openbsp/webhook",
        headers=headers,
        json={
            "conversation_id": "conv-u",
            "contact_id": "ct-u",
            "media_url": "https://demo.supabase.co/storage/v1/object/skin.jpg",
        },
    )
    r = client.post(
        "/api/integrations/openbsp/webhook",
        headers=headers,
        json={"conversation_id": "conv-u", "contact_id": "ct-u", "button_id": BTN_SYM_URGENT},
    )
    assert r.status_code == 200
    assert r.json()["urgency_level"] == "urgent_medical_care"
    assert r.json()["handoff_recommended"] is True
    assert messenger.sent[-1]["handoff_recommended"] is True
    assert "112 / 108" in messenger.sent[-1]["payload"]["text"]["body"]


def test_openbsp_opt_out_and_ttl_clear() -> None:
    messenger = _FakeMessenger(_sample_jpeg_bytes())
    client = TestClient(
        create_app(
            settings=_openbsp_settings(),
            openbsp_messenger=messenger,
        )
    )
    headers = {"X-OpenBSP-Secret": "whsec-test-123"}
    r = client.post(
        "/api/integrations/openbsp/webhook",
        headers=headers,
        json={"conversation_id": "conv-d", "contact_id": "ct-d", "button_id": BTN_CONSENT_NO},
    )
    assert r.status_code == 200
    assert r.json()["action"] == "cleared_opt_out"

    store = OpenBSPSessionStore(ttl_seconds=60)
    s = store.get("k1")
    s.updated_at -= 120
    assert store.active_count() == 0


def test_openbsp_native_envelope_and_bearer_auth() -> None:
    messenger = _FakeMessenger(_sample_jpeg_bytes())
    client = TestClient(
        create_app(
            settings=_openbsp_settings(),
            openbsp_messenger=messenger,
        )
    )
    resp = client.post(
        "/api/integrations/openbsp/webhook",
        headers={"Authorization": "Bearer whsec-test-123"},
        json={
            "id": "evt-1",
            "entity": "messages",
            "action": "insert",
            "data": {
                "organization_address": "883123456",
                "conversation_address": "919876543210",
                "direction": "incoming",
                "content": {"text": "Hello"},
            },
        },
    )
    assert resp.status_code == 200
    assert resp.json()["action"] == "requested_consent"
    assert messenger.sent[-1]["organization_address"] == "883123456"
    assert messenger.sent[-1]["conversation_address"] == "919876543210"
