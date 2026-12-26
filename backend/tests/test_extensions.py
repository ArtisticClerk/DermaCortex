"""Tests for extended intake schema, safety rules, multi-angle API, rate limiter, and clinician export."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.config import Settings
from app.main import create_app
from app.rate_limit import InMemoryRateLimiter, build_rate_limiter
from app.safety import evaluate_red_flags
from app.schemas import UserContext, VisualFeatures
from app.vlm_adapter import MockVLMAdapter
from scripts.export_clinician_review import export_review_sheets


def _settings(rate_limit: int = 20) -> Settings:
    return Settings(
        vlm_provider="mock",
        vlm_base_url="https://example.invalid",
        vlm_api_key="",
        vlm_model="mock-primary-v1",
        vlm_input_cost_per_1m=0.0,
        vlm_output_cost_per_1m=0.0,
        vlm_step1_model="mock-lite-v1",
        vlm_step1_input_cost_per_1m=0.0,
        vlm_step1_output_cost_per_1m=0.0,
        vlm_structured_output_mode="json_schema",
        vlm_service_tier="standard",
        vlm_max_retries=0,
        vlm_send_image_on_escalation=True,
        vlm_always_escalate_step2=True,
        vlm_timeout_seconds=10.0,
        environment="test",
        log_level="WARNING",
        cors_origins=("http://localhost:5173",),
        max_upload_bytes=3 * 1024 * 1024,
        rate_limit_requests_per_minute=rate_limit,
        trust_proxy_headers=False,
        redis_url="",
    )


def _crisp_png_bytes() -> bytes:
    img = Image.new("RGB", (320, 240), (210, 175, 145))
    draw = ImageDraw.Draw(img)
    for x in range(10, 310, 14):
        draw.rectangle([x, 40, x + 6, 200], fill=(120, 72, 56))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_extended_safety_rules_anatomy_abcde_pediatric() -> None:
    vf = VisualFeatures(
        skin_area_visible=True,
        morphology="flat macule",
        border="irregular",
        color_relative_to_skin="darker brown",
        scaling_or_crust="none",
        distribution="solitary",
        visual_red_flag_cues=[],
    )
    ctx = UserContext(
        body_location="eye_or_lip_area",
        age_band="child_under_12",
        symptoms=["painful_or_tender"],
        is_new_or_changing_spot=True,
        abcde_flags=["asymmetry", "color_variation"],
        prior_treatments=["otc_steroid_cream"],
    )
    flags, floor = evaluate_red_flags(ctx, vf)
    ids = {f.flag_id for f in flags}
    assert "high_risk_anatomy" in ids
    assert "abcde_spot_changes" in ids
    assert "pediatric_caution" in ids
    assert floor == "prompt_dermatologist"


def test_multi_angle_analyze_and_steroid_caution_override() -> None:
    app = create_app(
        settings=_settings(),
        adapter=MockVLMAdapter(model_name="mock-primary-v1"),
        step1_adapter=MockVLMAdapter(model_name="mock-lite-v1"),
    )
    client = TestClient(app)
    img_bytes = _crisp_png_bytes()
    ctx = {
        "duration": "1_to_4_weeks",
        "body_location": "arms_or_hands",
        "symptoms": ["itchy", "dry_or_flaky"],
        "prior_treatments": ["otc_steroid_cream"],
        "exposures": ["outdoor_heat_sweat"],
        "age_band": "adult_18_39",
        "free_text_note": "Used cream from pharmacy for 3 days\n\x00",
        "consent_accepted": True,
        "consent_version": "2026-12-v2",
    }
    resp = client.post(
        "/api/analyze",
        files=[
            ("image", ("primary.png", img_bytes, "image/png")),
            ("extra_images", ("closeup.png", img_bytes, "image/png")),
            ("extra_images", ("side.png", img_bytes, "image/png")),
        ],
        data={"context_json": json.dumps(ctx)},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["image_count"] == 3
    assert "steroid_masking_caution" in body["meta"]["safety_overrides_applied"]
    assert any("steroid" in s.lower() for s in body["next_steps"])


def test_rate_limiter_factory_defaults_in_memory() -> None:
    limiter = build_rate_limiter(redis_url="", max_requests=5)
    assert isinstance(limiter, InMemoryRateLimiter)


def test_export_clinician_review_stratifies_and_writes_files(tmp_path: Path) -> None:
    report = tmp_path / "sample_report.json"
    report.write_text(
        json.dumps(
            {
                "samples": [
                    {
                        "sample_id": "s1",
                        "fitzpatrick_group": "VI",
                        "mix_bucket": "clear",
                        "expected_primary_bucket": "eczema_atopic_dermatitis",
                        "quality_status": "acceptable",
                        "urgency_level": "routine_dermatologist",
                        "predicted_conditions": [{"category_id": "eczema_atopic_dermatitis"}],
                        "expected_urgent": False,
                        "predicted_urgent": False,
                        "error": None,
                    },
                    {
                        "sample_id": "s2",
                        "fitzpatrick_group": "I-II",
                        "mix_bucket": "clear",
                        "expected_primary_bucket": "psoriasis",
                        "quality_status": "acceptable",
                        "urgency_level": "routine_dermatologist",
                        "predicted_conditions": [{"category_id": "psoriasis"}],
                        "expected_urgent": False,
                        "predicted_urgent": False,
                        "error": None,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    csv_path, html_path = export_review_sheets(report, output_dir=tmp_path / "out", limit=2)
    assert csv_path.is_file()
    assert html_path.is_file()
    html_text = html_path.read_text(encoding="utf-8")
    assert "DermaCortex" in html_text
    assert "R01" in html_text and "R02" in html_text
