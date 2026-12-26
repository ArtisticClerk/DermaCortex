"""Unit tests for the 3-stage selective hybrid router (Haiku -> Gemini -> selective Opus)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from app.config import is_hybrid_active, load_settings
from app.hybrid import merge_gemini_and_opus, should_trigger_opus_second_opinion
from app.schemas import (
    ImageQuality,
    PipelineMeta,
    PossibleCondition,
    SkinTriageResult,
    UserContext,
    VisualFeatures,
)


def _cand(cid: str, score: float, tier: str = "moderate") -> PossibleCondition:
    return PossibleCondition(
        category_id=cid,  # type: ignore[arg-type]
        display_label=cid,
        confidence_tier=tier,  # type: ignore[arg-type]
        confidence_score=score,
        rationale="test rationale",
    )


def _gemini_result(conds: list[PossibleCondition], urgency: str = "routine_dermatologist") -> SkinTriageResult:
    return SkinTriageResult(
        image_quality=ImageQuality(
            status="acceptable", lighting="adequate", focus="sharp", framing="good"
        ),
        visual_features=VisualFeatures(
            skin_area_visible=True,
            visible_body_region="arms_or_hands",
            morphology="test patch",
            border="defined",
            color_relative_to_skin="similar",
            scaling_or_crust="none",
            distribution="solitary",
            visual_red_flag_cues=[],
        ),
        possible_conditions=conds,
        urgency_level=urgency,  # type: ignore[arg-type]
        red_flags_detected=[],
        questions_for_doctor=["Question 1?", "Question 2?"],
        next_steps=["Observe or consult a clinician."],
        meta=PipelineMeta(
            request_id="req1",
            pipeline_provider="openai_compatible",
            model="gemini-4-hydrogen",
            step1_latency_ms=1000,
            step2_latency_ms=2000,
            total_latency_ms=3000,
            prompt_tokens=100,
            completion_tokens=100,
            estimated_cost_usd=0.01,
        ),
    )


def test_is_hybrid_active_respects_dec_31_and_both_keys() -> None:
    cfg = replace(
        load_settings(),
        vlm_provider="openai_compatible",
        vlm_api_key="gem-test",
        anthropic_api_key="ant-test",
        anthropic_enabled=True,
        hybrid_enabled=True,
        anthropic_until_date="2026-12-31",
        vlm_force_provider="",
    )
    assert is_hybrid_active(cfg, today_utc=date(2026, 12, 26)) is True
    assert is_hybrid_active(cfg, today_utc=date(2026, 12, 31)) is True
    assert is_hybrid_active(cfg, today_utc=date(2027, 1, 1)) is False
    assert is_hybrid_active(replace(cfg, vlm_api_key=""), today_utc=date(2026, 12, 26)) is False
    assert is_hybrid_active(replace(cfg, anthropic_api_key=""), today_utc=date(2026, 12, 26)) is False
    assert is_hybrid_active(replace(cfg, hybrid_enabled=False), today_utc=date(2026, 12, 26)) is False


def test_hybrid_skips_opus_for_confident_normal_skin_and_common_rash() -> None:
    ctx = UserContext(duration="unsure", body_location="arms_or_hands", symptoms=["no_symptoms"])
    clear_res = _gemini_result([_cand("normal_skin", 0.88)], urgency="self_care_observation")
    assert should_trigger_opus_second_opinion(clear_res, ctx) == []

    rash_res = _gemini_result([_cand("eczema_atopic_dermatitis", 0.82), _cand("tinea_fungal_ringworm", 0.50)])
    assert should_trigger_opus_second_opinion(rash_res, ctx) == []


def test_hybrid_triggers_on_urgent_changing_or_uncertain() -> None:
    ctx = UserContext(duration="over_1_month", body_location="face", symptoms=["no_symptoms"])
    urg_res = _gemini_result([_cand("bcc_like_lesion", 0.62)], urgency="prompt_dermatologist")
    assert "gemini_flagged_urgent_pattern" in should_trigger_opus_second_opinion(urg_res, ctx)

    low_res = _gemini_result([_cand("other_unclear", 0.54, tier="low")])
    assert "low_primary_confidence" in should_trigger_opus_second_opinion(low_res, ctx)

    ctx_abcde = UserContext(is_new_or_changing_spot=True, abcde_flags=["asymmetry"])
    clear_res = _gemini_result([_cand("normal_skin", 0.88)], urgency="self_care_observation")
    assert "changing_spot_or_abcde" in should_trigger_opus_second_opinion(clear_res, ctx_abcde)


def test_hybrid_merge_rules_cancer_rescue_and_fp_damper() -> None:
    ctx = UserContext(duration="over_1_month", body_location="face", symptoms=["no_symptoms"])

    # Rule 2: Opus rescues pigmented BCC where Gemini said other_unclear
    ov1: list[str] = []
    merged1, urg1, _, _ = merge_gemini_and_opus(
        gemini_result=_gemini_result([_cand("other_unclear", 0.55, tier="low")]),
        opus_conditions=[_cand("bcc_like_lesion", 0.76)],
        opus_urgency="prompt_dermatologist",
        opus_questions=["Biopsy needed?"],
        opus_next_steps=["See derm promptly."],
        context=ctx,
        overrides=ov1,
    )
    assert merged1[0].category_id == "bcc_like_lesion"
    assert urg1 == "prompt_dermatologist"
    assert any("opus_urgent_promotion" in o for o in ov1)

    # Rule 3: Opus clears weak benign-mimic urgent hedge
    ov2: list[str] = []
    merged2, urg2, _, _ = merge_gemini_and_opus(
        gemini_result=_gemini_result(
            [_cand("other_unclear", 0.62), _cand("melanoma_like_lesion", 0.28, tier="low")],
            urgency="prompt_dermatologist",
        ),
        opus_conditions=[_cand("other_unclear", 0.78)],
        opus_urgency="routine_dermatologist",
        opus_questions=["Routine check?"],
        opus_next_steps=["Monitor."],
        context=ctx,
        overrides=ov2,
    )
    assert [c.category_id for c in merged2] == ["other_unclear"]
    assert urg2 == "routine_dermatologist"
    assert any("opus_cleared_weak_urgent" in o for o in ov2)


async def test_parallel_hybrid_times_out_opus_gracefully_within_latency_budget() -> None:
    import asyncio
    import json
    from io import BytesIO

    from PIL import Image, ImageDraw

    from app.hybrid import run_hybrid_triage_pipeline
    from app.image_utils import sanitize_and_prepare_image
    from app.vlm_adapter import VLMCallResult

    img = Image.new("RGB", (240, 240), (190, 150, 125))
    ImageDraw.Draw(img).rectangle([40, 40, 180, 180], fill=(95, 60, 45))
    buf = BytesIO()
    img.save(buf, format="PNG")
    prepared = sanitize_and_prepare_image(buf.getvalue(), max_upload_bytes=3 * 1024 * 1024)

    class _FastStep1:
        provider_name = "openai_compatible"
        model_name = "gemini-3.5-flash-lite"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            return VLMCallResult(
                raw_text=json.dumps(
                    {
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
                            "morphology": "solitary papule",
                            "border": "defined",
                            "color_relative_to_skin": "darker",
                            "scaling_or_crust": "none",
                            "distribution": "single",
                            "visual_red_flag_cues": [],
                        },
                    }
                ),
                prompt_tokens=100,
                completion_tokens=60,
                latency_ms=10,
                model=self.model_name,
            )

    class _FastGemini:
        provider_name = "openai_compatible"
        model_name = "gemini-4-hydrogen"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            await asyncio.sleep(0.02)
            return VLMCallResult(
                raw_text=json.dumps(
                    {
                        "possible_conditions": [
                            {
                                "category_id": "other_unclear",
                                "display_label": "",
                                "confidence_tier": "moderate",
                                "confidence_score": 0.72,
                                "rationale": "Uniform spot.",
                                "educational_summary": "",
                            }
                        ],
                        "urgency_level": "routine_dermatologist",
                        "questions_for_doctor": ["Q1?", "Q2?"],
                        "next_steps": ["Monitor."],
                    }
                ),
                prompt_tokens=100,
                completion_tokens=60,
                latency_ms=20,
                model=self.model_name,
            )

    class _SlowOpus:
        provider_name = "anthropic"
        model_name = "claude-opus-5-6"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            await asyncio.sleep(1.5)
            raise AssertionError("Should have timed out before completing")

    cfg = replace(load_settings(), vlm_service_tier="standard")
    res = await run_hybrid_triage_pipeline(
        prepared_image=prepared,
        context=UserContext(duration="over_1_month", body_location="face", consent_accepted=True),
        step1_lite=_FastStep1(),
        gemini_primary=_FastGemini(),
        opus_second_opinion=_SlowOpus(),
        settings=cfg,
        opus_timeout_seconds=0.1,
    )
    assert res.meta.pipeline_provider == "hybrid"
    assert res.possible_conditions[0].category_id == "other_unclear"
    assert "hybrid:opus_timeout_fallback" in res.meta.safety_overrides_applied


async def test_hybrid_preserves_red_flag_on_rejected_and_112_on_skipped_opus() -> None:
    import json
    from io import BytesIO

    from PIL import Image, ImageDraw

    from app.hybrid import run_hybrid_triage_pipeline
    from app.image_utils import sanitize_and_prepare_image
    from app.vlm_adapter import VLMCallResult

    img = Image.new("RGB", (240, 240), (190, 150, 125))
    ImageDraw.Draw(img).rectangle([40, 40, 180, 180], fill=(95, 60, 45))
    buf = BytesIO()
    img.save(buf, format="PNG")
    prepared = sanitize_and_prepare_image(buf.getvalue(), max_upload_bytes=3 * 1024 * 1024)

    class _RejectedStep1:
        provider_name = "openai_compatible"
        model_name = "gemini-3.5-flash-lite"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            return VLMCallResult(
                raw_text=json.dumps(
                    {
                        "image_quality": {
                            "status": "rejected",
                            "lighting": "too_dark",
                            "focus": "blurry",
                            "framing": "non_skin_or_obscured",
                            "issues": ["Blurry dark frame"],
                            "retake_tips": ["Move to daylight"],
                        },
                        "visual_features": {
                            "skin_area_visible": False,
                            "visible_body_region": "unclear",
                            "morphology": "unclear",
                            "border": "unclear",
                            "color_relative_to_skin": "unclear",
                            "scaling_or_crust": "unclear",
                            "distribution": "unclear",
                            "visual_red_flag_cues": [],
                        },
                    }
                ),
                prompt_tokens=80,
                completion_tokens=40,
                latency_ms=10,
                model=self.model_name,
            )

    class _OkStep1:
        provider_name = "openai_compatible"
        model_name = "gemini-3.5-flash-lite"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            return VLMCallResult(
                raw_text=json.dumps(
                    {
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
                            "visible_body_region": "arms_or_hands",
                            "morphology": "macule",
                            "border": "defined",
                            "color_relative_to_skin": "redder",
                            "scaling_or_crust": "none",
                            "distribution": "single",
                            "visual_red_flag_cues": [],
                        },
                    }
                ),
                prompt_tokens=80,
                completion_tokens=40,
                latency_ms=10,
                model=self.model_name,
            )

    class _UrgentGemini:
        provider_name = "openai_compatible"
        model_name = "gemini-4-hydrogen"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            return VLMCallResult(
                raw_text=json.dumps(
                    {
                        "possible_conditions": [
                            {
                                "category_id": "contact_dermatitis",
                                "display_label": "",
                                "confidence_tier": "moderate",
                                "confidence_score": 0.72,
                                "rationale": "Consistent with skin reaction.",
                                "educational_summary": "",
                            }
                        ],
                        "urgency_level": "routine_dermatologist",
                        "questions_for_doctor": ["Q1?", "Q2?"],
                        "next_steps": ["See a clinician."],
                    }
                ),
                prompt_tokens=80,
                completion_tokens=40,
                latency_ms=10,
                model=self.model_name,
            )

    class _NeverOpus:
        provider_name = "anthropic"
        model_name = "claude-opus-5-6"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            raise AssertionError("Opus should not be called on these branches")

    cfg = replace(load_settings(), vlm_service_tier="standard")
    rej = await run_hybrid_triage_pipeline(
        prepared_image=prepared,
        context=UserContext(
            duration="2_to_7_days",
            body_location="arms_or_hands",
            symptoms=["bleeding"],
            consent_accepted=True,
        ),
        step1_lite=_RejectedStep1(),
        gemini_primary=_UrgentGemini(),
        opus_second_opinion=_NeverOpus(),
        settings=cfg,
    )
    assert "red_flag_preserved_on_rejected_image" in rej.meta.safety_overrides_applied
    assert any("seek in-person care even before retaking" in s for s in rej.next_steps)

    skipped = await run_hybrid_triage_pipeline(
        prepared_image=prepared,
        context=UserContext(
            duration="2_to_7_days",
            body_location="arms_or_hands",
            symptoms=["fever_or_unwell"],
            consent_accepted=True,
        ),
        step1_lite=_OkStep1(),
        gemini_primary=_UrgentGemini(),
        opus_second_opinion=_NeverOpus(),
        settings=cfg,
    )
    assert skipped.urgency_level == "urgent_medical_care"
    assert "regional_emergency_cue" in skipped.meta.safety_overrides_applied
    assert any("112 / 108" in s for s in skipped.next_steps)


async def test_hybrid_preserves_opus_audit_override_tags() -> None:
    import json
    from io import BytesIO

    from PIL import Image, ImageDraw

    from app.hybrid import run_hybrid_triage_pipeline
    from app.image_utils import sanitize_and_prepare_image
    from app.vlm_adapter import VLMCallResult

    img = Image.new("RGB", (240, 240), (190, 150, 125))
    ImageDraw.Draw(img).rectangle([40, 40, 180, 180], fill=(95, 60, 45))
    buf = BytesIO()
    img.save(buf, format="PNG")
    prepared = sanitize_and_prepare_image(buf.getvalue(), max_upload_bytes=3 * 1024 * 1024)

    class _OkStep1:
        provider_name = "openai_compatible"
        model_name = "gemini-3.5-flash-lite"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            return VLMCallResult(
                raw_text=json.dumps(
                    {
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
                            "morphology": "papule",
                            "border": "defined",
                            "color_relative_to_skin": "darker",
                            "scaling_or_crust": "none",
                            "distribution": "solitary",
                            "visual_red_flag_cues": [],
                        },
                    }
                ),
                prompt_tokens=60,
                completion_tokens=40,
                latency_ms=10,
                model=self.model_name,
            )

    class _Gem:
        provider_name = "openai_compatible"
        model_name = "gemini-4-hydrogen"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            return VLMCallResult(
                raw_text=json.dumps(
                    {
                        "possible_conditions": [
                            {
                                "category_id": "other_unclear",
                                "display_label": "",
                                "confidence_tier": "moderate",
                                "confidence_score": 0.65,
                                "rationale": "Uniform spot.",
                                "educational_summary": "",
                            }
                        ],
                        "urgency_level": "routine_dermatologist",
                        "questions_for_doctor": ["Q1?", "Q2?"],
                        "next_steps": ["Monitor."],
                    }
                ),
                prompt_tokens=60,
                completion_tokens=40,
                latency_ms=10,
                model=self.model_name,
            )

    class _OpusWithSanitizedText:
        provider_name = "anthropic"
        model_name = "claude-opus-5-6"

        async def complete_json(self, **_kwargs: object) -> VLMCallResult:
            return VLMCallResult(
                raw_text=json.dumps(
                    {
                        "possible_conditions": [
                            {
                                "category_id": "other_unclear",
                                "display_label": "",
                                "confidence_tier": "moderate",
                                "confidence_score": 0.72,
                                "rationale": "You have a uniform spot to review routinely.",
                                "educational_summary": "",
                            }
                        ],
                        "urgency_level": "routine_dermatologist",
                        "questions_for_doctor": ["Could this be checked in clinic?", "Q2?"],
                        "next_steps": ["Arrange routine exam."],
                    }
                ),
                prompt_tokens=60,
                completion_tokens=40,
                latency_ms=10,
                model=self.model_name,
            )

    cfg = replace(load_settings(), vlm_service_tier="standard")
    res = await run_hybrid_triage_pipeline(
        prepared_image=prepared,
        context=UserContext(duration="over_1_month", body_location="face", consent_accepted=True),
        step1_lite=_OkStep1(),
        gemini_primary=_Gem(),
        opus_second_opinion=_OpusWithSanitizedText(),
        settings=cfg,
    )
    assert "opus:sanitized:diagnosis_claim" in res.meta.safety_overrides_applied
