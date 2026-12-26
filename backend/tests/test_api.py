"""Integration tests for the thin FastAPI backend (POST /analyze, privacy headers, caps, rate limit)."""

from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.config import Settings
from app.main import create_app


def _test_settings(**overrides: object) -> Settings:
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
        "rate_limit_requests_per_minute": 3,
        "trust_proxy_headers": False,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _sample_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (600, 480), (145, 102, 76))
    draw = ImageDraw.Draw(img)
    for x in range(10, 590, 24):
        draw.line((x, 0, x, 480), fill=(108, 72, 52), width=3)
    draw.ellipse((200, 140, 400, 340), fill=(112, 66, 48))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def test_health_and_privacy_headers() -> None:
    client = TestClient(create_app(settings=_test_settings()))
    for url in ("/health", "/api/health"):
        resp = client.get(url)
        assert resp.status_code == 200
        assert resp.json()["in_memory_only"] is True
        assert resp.json()["taxonomy_count"] == 16
        assert resp.headers["cache-control"] == "no-store"
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["referrer-policy"] == "no-referrer"


def test_analyze_endpoint_happy_path_and_consent_gate() -> None:
    client = TestClient(create_app(settings=_test_settings()))
    jpeg = _sample_jpeg_bytes()

    no_consent = client.post(
        "/analyze",
        files={"image": ("skin.jpg", jpeg, "image/jpeg")},
        data={"context_json": json.dumps({"consent_accepted": False})},
    )
    assert no_consent.status_code == 400

    ok = client.post(
        "/analyze",
        files={"image": ("skin.jpg", jpeg, "image/jpeg")},
        data={
            "context_json": json.dumps(
                {
                    "duration": "2_to_7_days",
                    "body_location": "arms_or_hands",
                    "symptoms": ["itchy", "dry_or_flaky"],
                    "spreading": False,
                    "consent_accepted": True,
                }
            )
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["image_quality"]["metrics"]["exif_stripped"] is True
    assert body["possible_conditions"][0]["category_id"] == "eczema_atopic_dermatitis"


def test_analyze_enforces_payload_cap_and_rate_limit() -> None:
    client = TestClient(create_app(settings=_test_settings(max_upload_bytes=120_000, rate_limit_requests_per_minute=2)))
    ctx = json.dumps({"consent_accepted": True})

    oversized = b"x" * 130_000
    cap_resp = client.post(
        "/analyze",
        files={"image": ("big.jpg", oversized, "image/jpeg")},
        data={"context_json": ctx},
    )
    assert cap_resp.status_code == 413

    jpeg = _sample_jpeg_bytes()
    second = client.post(
        "/analyze",
        files={"image": ("skin.jpg", jpeg, "image/jpeg")},
        data={"context_json": ctx},
    )
    assert second.status_code == 200

    third = client.post(
        "/analyze",
        files={"image": ("skin.jpg", jpeg, "image/jpeg")},
        data={"context_json": ctx},
    )
    assert third.status_code == 429
    assert "retry-after" in third.headers


def test_demo_access_code_and_daily_quota_guard() -> None:
    client = TestClient(
        create_app(
            settings=_test_settings(
                demo_access_code="DC-TEST-2026",
                max_daily_scans=1,
                rate_limit_requests_per_minute=10,
            )
        )
    )
    health = client.get("/api/health").json()
    assert health["access_code_required"] is True
    assert health["daily_scans_remaining"] == 1

    bad_verify = client.post("/api/auth/verify", json={"code": "wrong"})
    assert bad_verify.status_code == 401
    good_verify = client.post("/api/auth/verify", json={"code": "DC-TEST-2026"})
    assert good_verify.status_code == 200
    assert good_verify.json() == {"ok": True}

    jpeg = _sample_jpeg_bytes()
    ctx = json.dumps({"consent_accepted": True})

    no_header = client.post(
        "/api/analyze",
        files={"image": ("skin.jpg", jpeg, "image/jpeg")},
        data={"context_json": ctx},
    )
    assert no_header.status_code == 401

    first_ok = client.post(
        "/api/analyze",
        headers={"X-Demo-Code": "DC-TEST-2026"},
        files={"image": ("skin.jpg", jpeg, "image/jpeg")},
        data={"context_json": ctx},
    )
    assert first_ok.status_code == 200
    assert client.get("/api/health").json()["daily_scans_remaining"] == 0

    over_daily = client.post(
        "/api/analyze",
        headers={"X-Demo-Code": "DC-TEST-2026"},
        files={"image": ("skin.jpg", jpeg, "image/jpeg")},
        data={"context_json": ctx},
    )
    assert over_daily.status_code == 429
    assert "Daily demo scan limit" in over_daily.json()["detail"]
