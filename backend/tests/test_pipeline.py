"""Tests for two-step VLM pipeline, JSON repair retry, rejection gate, and red flags."""

from __future__ import annotations

import io
import json

from PIL import Image, ImageDraw, ImageFilter

from app.config import load_settings
from app.image_utils import PreparedImage, sanitize_and_prepare_image
from app.pipeline import run_triage_pipeline
from app.schemas import SkinTriageResult, UserContext
from app.vlm_adapter import MockVLMAdapter, VLMCallResult


def _make_sample_image(*, brightness: int = 140, blur: float = 0.0) -> PreparedImage:
    base = (brightness, max(0, brightness - 36), max(0, brightness - 58))
    img = Image.new("RGB", (640, 480), base)
    draw = ImageDraw.Draw(img)
    for y in range(20, 460, 22):
        for x in range(20, 620, 22):
            delta = (x + y) % 16 - 8
            color = tuple(max(0, min(255, c + delta)) for c in base)
            draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color)
    draw.ellipse((200, 140, 440, 340), fill=(95, 58, 42))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return sanitize_and_prepare_image(buf.getvalue(), max_upload_bytes=3 * 1024 * 1024)


async def test_mock_pipeline_happy_path_validates_schema() -> None:
    settings = load_settings()
    adapter = MockVLMAdapter()
    ctx = UserContext(
        duration="1_to_4_weeks",
        body_location="arms_or_hands",
        symptoms=["itchy", "dry_or_flaky"],
        spreading=True,
    )
    result = await run_triage_pipeline(
        prepared_image=_make_sample_image(),
        context=ctx,
        adapter=adapter,
        settings=settings,
    )
    validated = SkinTriageResult.model_validate_json(result.model_dump_json())
    assert validated.image_quality.status == "acceptable"
    assert validated.possible_conditions[0].category_id == "tinea_fungal_ringworm"
    assert validated.meta.pipeline_provider == "mock"
    assert validated.meta.schema_repaired is False


async def test_rejected_blurry_image_skips_step2_but_preserves_red_flags() -> None:
    settings = load_settings()
    adapter = MockVLMAdapter()
    ctx = UserContext(symptoms=["fever_or_unwell", "warm_or_swollen"], spreading=True)
    result = await run_triage_pipeline(
        prepared_image=_make_sample_image(blur=12.0),
        context=ctx,
        adapter=adapter,
        settings=settings,
    )
    assert result.image_quality.status == "rejected"
    assert result.possible_conditions == []
    assert result.meta.step2_latency_ms == 0
    assert result.urgency_level == "urgent_medical_care"
    assert any(f.flag_id == "systemic_fever" for f in result.red_flags_detected)


class _FlakyJSONAdapter:
    provider_name = "openai_compatible"
    model_name = "flaky-test"

    def __init__(self) -> None:
        self.calls = 0

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        image: PreparedImage | None = None,
        schema_hint: dict[str, object] | None = None,
    ) -> VLMCallResult:
        self.calls += 1
        if system_prompt.startswith("You are Step 1"):
            if self.calls == 1:
                return VLMCallResult("not valid json {{{", 100, 20, 5, self.model_name)
            payload = {
                "image_quality": {
                    "status": "acceptable",
                    "lighting": "adequate",
                    "focus": "sharp",
                    "framing": "good",
                    "issues": [],
                    "retake_tips": [],
                },
                "visual_features": {
                    "skin_area_visible": True,
                    "visible_body_region": "face",
                    "morphology": "Flat patch",
                    "border": "Clear edge",
                    "color_relative_to_skin": "Darker brown than baseline skin",
                    "scaling_or_crust": "Minimal scale",
                    "distribution": "Localized",
                    "visual_red_flag_cues": [],
                },
            }
            return VLMCallResult(json.dumps(payload), 120, 80, 6, self.model_name)

        step2 = {
            "possible_conditions": [
                {
                    "category_id": "eczema_atopic_dermatitis",
                    "display_label": "Eczema",
                    "confidence_tier": "low",
                    "rationale": "Visual features overlap with dry itchy patches.",
                    "educational_summary": "Discuss gentle barrier care with a dermatologist.",
                }
            ],
            "urgency_level": "routine_dermatologist",
            "questions_for_doctor": [
                "What triggers should I track?",
                "How should I care for dry patches safely?",
            ],
            "next_steps": ["Monitor changes and consult a dermatologist."],
        }
        return VLMCallResult(json.dumps(step2), 140, 90, 4, self.model_name)


async def test_pipeline_recovers_from_malformed_json_with_single_repair() -> None:
    settings = load_settings()
    adapter = _FlakyJSONAdapter()
    result = await run_triage_pipeline(
        prepared_image=_make_sample_image(),
        context=UserContext(symptoms=["itchy"]),
        adapter=adapter,
        settings=settings,
    )
    assert adapter.calls == 3  # Step1 bad -> Step1 repair -> Step2
    assert result.meta.schema_repaired is True
    assert result.possible_conditions[0].category_id == "eczema_atopic_dermatitis"


class _FixedStep1Adapter:
    provider_name = "openai_compatible"

    def __init__(self, model_name: str, *, region: str = "face", quality: str = "acceptable") -> None:
        self.model_name = model_name
        self._region = region
        self._quality = quality

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        image: PreparedImage | None = None,
        schema_hint: dict[str, object] | None = None,
    ) -> VLMCallResult:
        if system_prompt.startswith("You are Step 1"):
            payload = {
                "image_quality": {
                    "status": self._quality,
                    "lighting": "adequate",
                    "focus": "sharp",
                    "framing": "good",
                    "issues": [],
                    "retake_tips": [],
                },
                "visual_features": {
                    "skin_area_visible": True,
                    "visible_body_region": self._region,
                    "morphology": "Discrete papules",
                    "border": "Clear edge",
                    "color_relative_to_skin": "Slightly darker than surrounding skin",
                    "scaling_or_crust": "Minimal",
                    "distribution": "Localized",
                    "visual_red_flag_cues": [],
                },
            }
            return VLMCallResult(json.dumps(payload), 1000, 200, 5, self.model_name)

        step2 = {
            "possible_conditions": [
                {
                    "category_id": "acne_vulgaris",
                    "display_label": "Acne",
                    "confidence_tier": "moderate",
                    "rationale": "Localized bumps on visible cheek area.",
                    "educational_summary": "Discuss gentle care with a dermatologist.",
                }
            ],
            "urgency_level": "routine_dermatologist",
            "questions_for_doctor": [
                "Could this be follicle-related?",
                "What gentle cleansers suit my skin?",
            ],
            "next_steps": ["Monitor changes and consult a dermatologist."],
        }
        return VLMCallResult(json.dumps(step2), 1000, 200, 4, self.model_name)


async def test_two_tier_routing_stays_on_lite_for_simple_case_and_escalates_when_needed() -> None:
    from dataclasses import replace

    settings = replace(
        load_settings(),
        vlm_step1_model="lite-test",
        vlm_step1_input_cost_per_1m=0.30,
        vlm_step1_output_cost_per_1m=2.50,
        vlm_input_cost_per_1m=1.50,
        vlm_output_cost_per_1m=7.50,
        vlm_service_tier="standard",
        vlm_send_image_on_escalation=True,
        vlm_always_escalate_step2=False,
    )
    lite = _FixedStep1Adapter("lite-test", region="face", quality="acceptable")
    primary = _FixedStep1Adapter("primary-test", region="face", quality="acceptable")

    # Simple acceptable case stays on lite tier for both steps when always-escalate is False
    simple = await run_triage_pipeline(
        prepared_image=_make_sample_image(),
        context=UserContext(symptoms=["itchy"], spreading=False),
        adapter=primary,
        step1_adapter=lite,
        settings=settings,
    )
    assert simple.meta.step1_model == "lite-test"
    assert simple.meta.step2_model == "lite-test"
    assert simple.meta.escalated_to_primary is False
    assert simple.meta.step2_received_image is False
    # 2000 * 0.30/1M + 400 * 2.50/1M = 0.0006 + 0.0010 = 0.0016
    assert simple.meta.estimated_cost_usd == 0.0016

    # Policy always-escalate routes even simple non-rejected Step 2 to primary with image attached
    always_esc_settings = replace(settings, vlm_always_escalate_step2=True)
    always_esc = await run_triage_pipeline(
        prepared_image=_make_sample_image(),
        context=UserContext(symptoms=["itchy"], spreading=False),
        adapter=primary,
        step1_adapter=lite,
        settings=always_esc_settings,
    )
    assert always_esc.meta.step2_model == "primary-test"
    assert always_esc.meta.escalated_to_primary is True
    assert always_esc.meta.step2_received_image is True
    assert "policy_always_primary_step2" in always_esc.meta.escalation_reasons

    # Red-flag / spreading case escalates Step 2 to primary tier with image + split billing
    escalated = await run_triage_pipeline(
        prepared_image=_make_sample_image(),
        context=UserContext(symptoms=["bleeding"], spreading=True),
        adapter=primary,
        step1_adapter=lite,
        settings=settings,
    )
    assert escalated.meta.step1_model == "lite-test"
    assert escalated.meta.step2_model == "primary-test"
    assert escalated.meta.escalated_to_primary is True
    assert escalated.meta.step2_received_image is True
    assert "red_flags_detected" in escalated.meta.escalation_reasons
    assert "spreading_lesion" in escalated.meta.escalation_reasons
    # Step 1 (lite): 0.0003 + 0.0005 = 0.0008; Step 2 (primary): 0.0015 + 0.0015 = 0.0030
    assert escalated.meta.estimated_cost_usd == 0.0038

    # Same escalated case on Flex tier gets 50% discount
    flex_settings = replace(settings, vlm_service_tier="flex")
    flex_res = await run_triage_pipeline(
        prepared_image=_make_sample_image(),
        context=UserContext(symptoms=["bleeding"], spreading=True),
        adapter=primary,
        step1_adapter=lite,
        settings=flex_settings,
    )
    assert flex_res.meta.service_tier == "flex"
    assert flex_res.meta.estimated_cost_usd == 0.0019


async def test_flex_service_tier_sends_param_and_retries_503(monkeypatch: object) -> None:
    import asyncio
    from dataclasses import replace

    import httpx

    from app.schemas import Step1Output
    from app.vlm_adapter import STEP1_SYSTEM_PROMPT, OpenAICompatibleVLMAdapter

    async def _no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", _no_sleep)  # type: ignore[attr-defined]

    attempts = 0
    captured: dict[str, object] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        captured["body"] = json.loads(request.content.decode("utf-8"))
        if attempts == 1:
            return httpx.Response(503, json={"error": {"message": "capacity"}})
        return httpx.Response(
            200,
            json={
                "model": "gemini-4-hydrogen",
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 10},
            },
        )

    settings = replace(
        load_settings(),
        vlm_provider="openai_compatible",
        vlm_base_url="https://example.invalid/v1",
        vlm_api_key="dummy-test-key",
        vlm_model="gemini-4-hydrogen",
        vlm_service_tier="flex",
        vlm_max_retries=2,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as client:
        adapter = OpenAICompatibleVLMAdapter(settings, client=client)
        await adapter.complete_json(
            system_prompt=STEP1_SYSTEM_PROMPT,
            user_prompt="Inspect photo.",
            image=None,
            schema_hint=Step1Output.model_json_schema(),
        )

    assert attempts == 2
    assert captured["body"]["service_tier"] == "flex"  # type: ignore[index]


async def test_openai_adapter_keeps_system_prompt_compact_and_supports_json_schema() -> None:
    from dataclasses import replace

    import httpx

    from app.schemas import Step1Output
    from app.vlm_adapter import STEP1_SYSTEM_PROMPT, OpenAICompatibleVLMAdapter

    captured: dict[str, object] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "choices": [{"message": {"content": "{}"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 10},
            },
        )

    settings = replace(
        load_settings(),
        vlm_provider="openai_compatible",
        vlm_base_url="https://example.invalid/v1",
        vlm_api_key="dummy-test-key",
        vlm_model="test-model",
        vlm_structured_output_mode="json_schema",
    )
    transport = httpx.MockTransport(_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = OpenAICompatibleVLMAdapter(settings, client=client)
        await adapter.complete_json(
            system_prompt=STEP1_SYSTEM_PROMPT,
            user_prompt="Inspect photo.",
            image=None,
            schema_hint=Step1Output.model_json_schema(),
        )

    body = captured["body"]
    assert isinstance(body, dict)
    sys_msg = body["messages"][0]["content"]  # type: ignore[index]
    assert "JSON Schema:" not in sys_msg
    assert body["response_format"]["type"] == "json_schema"  # type: ignore[index]
    schema_obj = body["response_format"]["json_schema"]["schema"]  # type: ignore[index]
    assert "title" not in schema_obj
