"""Unit tests for Path B Anthropic adapter, prompt-cache costing, and Dec 31 auto-fallback."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from io import BytesIO

import httpx
from PIL import Image, ImageDraw

from app.anthropic_adapter import AnthropicVLMAdapter
from app.config import is_anthropic_active, load_settings
from app.image_utils import sanitize_and_prepare_image


def _cfg(**overrides: object):
    base = replace(
        load_settings(),
        anthropic_enabled=True,
        anthropic_api_key="test-key-placeholder",
        anthropic_model="claude-opus-5-6",
        anthropic_input_cost_per_1m=4.00,
        anthropic_output_cost_per_1m=20.00,
        anthropic_step1_model="claude-haiku-5-5",
        anthropic_step1_input_cost_per_1m=0.10,
        anthropic_step1_output_cost_per_1m=0.50,
        anthropic_until_date="2026-12-31",
        vlm_force_provider="",
    )
    return replace(base, **overrides)


def test_date_gated_anthropic_switch_reverts_on_jan_1_2027() -> None:
    cfg = _cfg()
    assert is_anthropic_active(cfg, today_utc=date(2026, 12, 26)) is True
    assert is_anthropic_active(cfg, today_utc=date(2026, 12, 31)) is True
    assert is_anthropic_active(cfg, today_utc=date(2027, 1, 1)) is False
    # Disabled flag stays on Gemini even before Dec 31
    assert is_anthropic_active(_cfg(anthropic_enabled=False), today_utc=date(2026, 12, 26)) is False
    # Missing API key safely falls back to Gemini
    assert is_anthropic_active(_cfg(anthropic_api_key=""), today_utc=date(2026, 12, 26)) is False
    # Explicit force override for benchmarking
    assert (
        is_anthropic_active(
            _cfg(anthropic_enabled=False, vlm_force_provider="anthropic"),
            today_utc=date(2027, 6, 1),
        )
        is True
    )
    assert (
        is_anthropic_active(
            _cfg(anthropic_enabled=True, vlm_force_provider="gemini"),
            today_utc=date(2026, 12, 26),
        )
        is False
    )


async def test_anthropic_adapter_sends_image_caches_system_and_computes_exact_cost() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["version"] = request.headers.get("anthropic-version")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "claude-opus-5-6",
                "content": [{"type": "text", "text": '{"ok": true}'}],
                "usage": {
                    "input_tokens": 1000,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 2000,
                    "output_tokens": 500,
                },
            },
        )

    img = Image.new("RGB", (240, 240), (190, 150, 125))
    ImageDraw.Draw(img).rectangle([40, 40, 180, 180], fill=(95, 60, 45))
    buf = BytesIO()
    img.save(buf, format="PNG")
    prepared = sanitize_and_prepare_image(buf.getvalue(), max_upload_bytes=3 * 1024 * 1024)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        adapter = AnthropicVLMAdapter(_cfg(), client=client)
        res = await adapter.complete_json(
            system_prompt="Static system prompt",
            user_prompt="Inspect photo",
            image=prepared,
        )

    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["version"] == "2023-06-01"
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert body["messages"][0]["content"][0]["type"] == "image"
    assert res.prompt_tokens == 3000
    assert res.completion_tokens == 500
    # Cost: (1000 * 4.00 + 2000 * 4.00 * 0.05 + 500 * 20.00) / 1e6 = (4000 + 400 + 10000) / 1e6 = 0.0144
    assert res.cost_override_usd is not None
    assert abs(res.cost_override_usd - 0.0144) < 1e-9


def test_separate_model_profiles_keep_gemini_unchanged_and_reduce_anthropic_fp() -> None:
    from app.model_profiles import ANTHROPIC_PROFILE, GEMINI_PROFILE, get_model_profile
    from app.safety import filter_conditions_by_confidence_gap
    from app.schemas import PossibleCondition
    from app.vlm_adapter import build_step1_system_prompt, build_step2_system_prompt

    assert get_model_profile("openai_compatible") is GEMINI_PROFILE
    assert get_model_profile("anthropic") is ANTHROPIC_PROFILE

    # Prompts are completely decoupled: Gemini never receives Anthropic's specificity addendum
    assert "ANTHROPIC SPECIFICITY" not in build_step2_system_prompt(profile=GEMINI_PROFILE)
    assert "ANTHROPIC SPECIFICITY" in build_step2_system_prompt(profile=ANTHROPIC_PROFILE)
    assert "Calibration note" not in build_step1_system_prompt(profile=GEMINI_PROFILE)
    assert "Calibration note" in build_step1_system_prompt(profile=ANTHROPIC_PROFILE)

    # Weak hedging melanoma_like_lesion (0.30 behind 0.72 other_unclear):
    # - Gemini baseline keeps it (0.30 >= 0.20) for maximum recall
    # - Anthropic calibrated profile suppresses the weak hedge (0.30 < 0.42) to cut FPs
    cands = [
        PossibleCondition(
            category_id="other_unclear",
            confidence_tier="moderate",
            confidence_score=0.72,
            rationale="Symmetric uniform pigmented spot.",
        ),
        PossibleCondition(
            category_id="melanoma_like_lesion",
            confidence_tier="low",
            confidence_score=0.30,
            rationale="Cannot rule out from photo.",
        ),
    ]
    gem_kept = filter_conditions_by_confidence_gap(cands, profile=GEMINI_PROFILE)
    ant_kept = filter_conditions_by_confidence_gap(cands, profile=ANTHROPIC_PROFILE)
    assert [c.category_id for c in gem_kept] == ["other_unclear", "melanoma_like_lesion"]
    assert [c.category_id for c in ant_kept] == ["other_unclear"]
