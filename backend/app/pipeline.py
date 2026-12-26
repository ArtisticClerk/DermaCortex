"""Two-step VLM triage pipeline: Quality Gate + Feature Extraction -> Context Fusion + Safety."""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass

from pydantic import ValidationError

from app.config import Settings
from app.image_utils import PreparedImage
from app.model_profiles import get_model_profile
from app.safety import (
    enforce_conditions_and_urgency,
    evaluate_red_flags,
    max_urgency,
    sanitize_text,
)
from app.schemas import (
    POSITIONING_NOTICE,
    ImageQuality,
    PipelineMeta,
    RedFlagDetected,
    SkinTriageResult,
    Step1Output,
    Step2Draft,
    UserContext,
    VisualFeatures,
)
from app.vlm_adapter import (
    VLMAdapter,
    VLMProviderError,
    build_step1_system_prompt,
    build_step2_system_prompt,
    extract_json_object,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TokenLedger:
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def add(self, prompt: int, completion: int) -> TokenLedger:
        return TokenLedger(
            prompt_tokens=self.prompt_tokens + prompt,
            completion_tokens=self.completion_tokens + completion,
        )


def tier_cost_multiplier(service_tier: str) -> float:
    """Return Gemini pricing multiplier relative to Standard tier (Flex=0.5x, Priority=1.8x)."""
    if service_tier == "flex":
        return 0.5
    if service_tier == "priority":
        return 1.8
    return 1.0


def estimate_cost_usd(
    tokens: TokenLedger,
    *,
    input_cost_per_1m: float,
    output_cost_per_1m: float,
    service_tier: str = "standard",
) -> float:
    multiplier = tier_cost_multiplier(service_tier)
    in_cost = (tokens.prompt_tokens / 1_000_000.0) * input_cost_per_1m * multiplier
    out_cost = (tokens.completion_tokens / 1_000_000.0) * output_cost_per_1m * multiplier
    return in_cost + out_cost


def should_escalate_step2(
    *,
    quality: ImageQuality,
    visual_features: VisualFeatures,
    context: UserContext,
    red_flags: list[RedFlagDetected],
) -> list[str]:
    """Return deterministic reasons to escalate Step 2 from the lite model to the primary model."""
    reasons: list[str] = []
    if red_flags:
        reasons.append("red_flags_detected")
    if quality.status == "retake_recommended":
        reasons.append("quality_retake_recommended")
    if visual_features.visible_body_region == "unclear":
        reasons.append("unclear_visible_body_region")
    if context.is_new_or_changing_spot:
        reasons.append("new_or_changing_spot")
    if context.abcde_flags:
        reasons.append("abcde_flags_present")
    if "otc_steroid_cream" in context.prior_treatments:
        reasons.append("prior_otc_steroid_reported")
    if context.high_risk_zone or context.body_location in {
        "eye_or_lip_area",
        "genital_or_groin_area",
        "palms_or_soles",
        "nails",
    }:
        reasons.append("high_risk_anatomy")
    if context.spreading:
        reasons.append("spreading_lesion")
    if len(context.symptoms) >= 3:
        reasons.append("multi_symptom_complexity")
    return reasons


async def _run_validated_step(
    *,
    adapter: VLMAdapter,
    system_prompt: str,
    user_prompt: str,
    image: PreparedImage | None,
    extra_images: tuple[PreparedImage, ...] = (),
    schema_cls: type[Step1Output] | type[Step2Draft],
) -> tuple[Step1Output | Step2Draft, int, TokenLedger, bool, float | None]:
    """Call the adapter and validate strict Pydantic JSON; retry once on malformed JSON."""
    schema_hint = schema_cls.model_json_schema()
    call_kwargs: dict[str, object] = {
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "image": image,
        "schema_hint": schema_hint,
    }
    if extra_images:
        call_kwargs["extra_images"] = extra_images
    result = await adapter.complete_json(**call_kwargs)  # type: ignore[arg-type]
    latency_ms = result.latency_ms
    ledger = TokenLedger(result.prompt_tokens, result.completion_tokens)
    cost_override = getattr(result, "cost_override_usd", None)

    try:
        parsed = extract_json_object(result.raw_text)
        validated = schema_cls.model_validate(parsed)
        return validated, latency_ms, ledger, False, cost_override
    except (ValueError, ValidationError) as first_err:
        logger.warning(
            "Schema validation failed on %s (%s): %s — attempting single repair call.",
            schema_cls.__name__,
            first_err.__class__.__name__,
            str(first_err).replace("\n", " ")[:320],
        )
        repair_prompt = (
            f"{user_prompt}\n\n"
            f"Your previous output did not match the strict JSON schema:\n{first_err}\n"
            "Return ONLY a corrected valid JSON object matching every constraint."
        )
        call_kwargs["user_prompt"] = repair_prompt
        retry = await adapter.complete_json(**call_kwargs)  # type: ignore[arg-type]
        latency_ms += retry.latency_ms
        ledger = ledger.add(retry.prompt_tokens, retry.completion_tokens)
        retry_cost = getattr(retry, "cost_override_usd", None)
        if cost_override is not None and retry_cost is not None:
            cost_override = cost_override + retry_cost
        elif retry_cost is not None:
            cost_override = retry_cost
        try:
            parsed_retry = extract_json_object(retry.raw_text)
            validated_retry = schema_cls.model_validate(parsed_retry)
            return validated_retry, latency_ms, ledger, True, cost_override
        except (ValueError, ValidationError) as retry_err:
            raise VLMProviderError(
                f"{schema_cls.__name__} failed strict JSON validation after retry: {retry_err}"
            ) from retry_err


async def run_triage_pipeline(
    *,
    prepared_image: PreparedImage,
    context: UserContext,
    adapter: VLMAdapter,
    settings: Settings,
    extra_images: tuple[PreparedImage, ...] = (),
    step1_adapter: VLMAdapter | None = None,
    request_id: str | None = None,
) -> SkinTriageResult:
    """Execute Step 1 (Quality + Features) on optional lite tier, then routed Step 2 + safety."""
    req_id = request_id or uuid.uuid4().hex[:12]
    overrides: list[str] = []
    capped_extras = extra_images[:2]
    total_images = 1 + len(capped_extras)
    active_step1 = step1_adapter or adapter
    step1_profile = get_model_profile(active_step1.provider_name)
    two_tier_enabled = active_step1.model_name != adapter.model_name and bool(
        settings.vlm_step1_model or settings.anthropic_step1_model
    )

    def _rates_for(model_adapter: VLMAdapter) -> tuple[float, float]:
        if model_adapter.provider_name == "anthropic":
            if two_tier_enabled and model_adapter is active_step1:
                return (
                    settings.anthropic_step1_input_cost_per_1m,
                    settings.anthropic_step1_output_cost_per_1m,
                )
            return settings.anthropic_input_cost_per_1m, settings.anthropic_output_cost_per_1m
        if two_tier_enabled and model_adapter is active_step1:
            return settings.vlm_step1_input_cost_per_1m, settings.vlm_step1_output_cost_per_1m
        return settings.vlm_input_cost_per_1m, settings.vlm_output_cost_per_1m

    step1_user_prompt = (
        f"Assess photo quality across {total_images} submitted angle(s) for skin observation "
        "and describe objective visual markers only.\n"
        f"IMAGE_METRICS_JSON: {prepared_image.stats.model_dump_json()}"
    )
    step1_raw, step1_ms, ledger_1, repaired_1, s1_cost_override = await _run_validated_step(
        adapter=active_step1,
        system_prompt=build_step1_system_prompt(profile=step1_profile),
        user_prompt=step1_user_prompt,
        image=prepared_image,
        extra_images=capped_extras,
        schema_cls=Step1Output,
    )
    assert isinstance(step1_raw, Step1Output)
    s1_in_rate, s1_out_rate = _rates_for(active_step1)
    step1_cost = (
        s1_cost_override
        if s1_cost_override is not None
        else estimate_cost_usd(
            ledger_1,
            input_cost_per_1m=s1_in_rate,
            output_cost_per_1m=s1_out_rate,
            service_tier=settings.vlm_service_tier,
        )
    )

    # Attach exact server-measured image stats (EXIF-stripped JPEG)
    quality = step1_raw.image_quality.model_copy(update={"metrics": prepared_image.stats})
    visual_features = step1_raw.visual_features.model_copy(
        update={
            "morphology": sanitize_text(step1_raw.visual_features.morphology, overrides),
            "border": sanitize_text(step1_raw.visual_features.border, overrides),
            "color_relative_to_skin": sanitize_text(
                step1_raw.visual_features.color_relative_to_skin, overrides
            ),
            "scaling_or_crust": sanitize_text(step1_raw.visual_features.scaling_or_crust, overrides),
            "distribution": sanitize_text(step1_raw.visual_features.distribution, overrides),
        }
    )

    # Hard-coded red flags ALWAYS run even if image is rejected!
    red_flags, red_flag_floor = evaluate_red_flags(context, visual_features)

    # Short-circuit Step 2 when image fails the quality gate (avoid hallucinating conditions)
    if quality.status == "rejected":
        base_urgency = max_urgency("routine_dermatologist", red_flag_floor)
        if red_flags:
            overrides.append("red_flag_preserved_on_rejected_image")
        next_steps = [
            "Retake the photo in bright, even natural light with the phone steady and flash off.",
            "Include a small border of surrounding skin so tone contrast is clear.",
        ]
        if red_flags:
            next_steps.insert(
                0,
                "Because you reported or showed potential warning signs, seek in-person care even before retaking a photo.",
            )
        questions = [
            "Could you evaluate this area in person since the photo was unclear?",
            "What lighting or angle helps you assess skin changes best during tele-consultation?",
        ]
        return SkinTriageResult(
            positioning_notice=POSITIONING_NOTICE,
            image_quality=quality,
            visual_features=visual_features,
            possible_conditions=[],
            urgency_level=base_urgency,
            red_flags_detected=red_flags,
            questions_for_doctor=questions,
            next_steps=next_steps,
            meta=PipelineMeta(
                request_id=req_id,
                pipeline_provider=active_step1.provider_name,  # type: ignore[arg-type]
                model=active_step1.model_name,
                step1_model=active_step1.model_name,
                step2_model="",
                service_tier=settings.vlm_service_tier,
                escalated_to_primary=False,
                step2_received_image=False,
                escalation_reasons=[],
                step1_latency_ms=step1_ms,
                step2_latency_ms=0,
                total_latency_ms=step1_ms,
                prompt_tokens=ledger_1.prompt_tokens,
                completion_tokens=ledger_1.completion_tokens,
                estimated_cost_usd=round(step1_cost, 6),
                safety_overrides_applied=overrides,
                schema_repaired=repaired_1,
                image_count=total_images,
            ),
        )

    escalation_reasons = (
        should_escalate_step2(
            quality=quality,
            visual_features=visual_features,
            context=context,
            red_flags=red_flags,
        )
        if two_tier_enabled
        else []
    )
    if two_tier_enabled and settings.vlm_always_escalate_step2 and not escalation_reasons:
        escalation_reasons.append("policy_always_primary_step2")
    escalated = bool(two_tier_enabled and (settings.vlm_always_escalate_step2 or escalation_reasons))
    active_step2 = adapter if (not two_tier_enabled or escalated) else active_step1
    step2_image = (
        prepared_image if (escalated and settings.vlm_send_image_on_escalation) else None
    )
    step2_extras = capped_extras if step2_image is not None else ()

    sanitized_note = " ".join(
        ch for ch in "".join(c if c >= " " else " " for c in context.free_text_note).split()
    )[:280]
    context_payload = context.model_dump(
        exclude={"consent_accepted", "consent_version", "consent_timestamp_utc"}
    )
    context_payload["free_text_note"] = sanitized_note

    quality_handover = quality.model_dump(exclude={"metrics"})
    handover_payload = {
        "escalated_from_lite_tier": escalated,
        "step1_model": active_step1.model_name,
        "escalation_reasons": escalation_reasons,
        "image_attached_for_second_opinion": step2_image is not None,
        "image_count": total_images,
    }
    step2_user_prompt = (
        "Combine Step 1 intake notes with the user's context chips and produce Step2Draft JSON.\n"
        f"STEP1_IMAGE_QUALITY_JSON: {json.dumps(quality_handover)}\n"
        f"STEP1_VISUAL_FEATURES_JSON: {visual_features.model_dump_json()}\n"
        f"ESCALATION_HANDOVER_JSON: {json.dumps(handover_payload)}\n"
        f"USER_CONTEXT_JSON: {json.dumps(context_payload)}"
    )
    step2_profile = get_model_profile(active_step2.provider_name)
    step2_raw, step2_ms, ledger_2, repaired_2, s2_cost_override = await _run_validated_step(
        adapter=active_step2,
        system_prompt=build_step2_system_prompt(profile=step2_profile),
        user_prompt=step2_user_prompt,
        image=step2_image,
        extra_images=step2_extras,
        schema_cls=Step2Draft,
    )
    assert isinstance(step2_raw, Step2Draft)
    s2_in_rate, s2_out_rate = _rates_for(active_step2)
    step2_cost = (
        s2_cost_override
        if s2_cost_override is not None
        else estimate_cost_usd(
            ledger_2,
            input_cost_per_1m=s2_in_rate,
            output_cost_per_1m=s2_out_rate,
            service_tier=settings.vlm_service_tier,
        )
    )
    ledger = ledger_1.add(ledger_2.prompt_tokens, ledger_2.completion_tokens)

    conditions, urgency = enforce_conditions_and_urgency(
        conditions=step2_raw.possible_conditions,
        draft_urgency=step2_raw.urgency_level,
        red_flags=red_flags,
        red_flag_floor=red_flag_floor,
        overrides=overrides,
        profile=step2_profile,
    )
    questions = [sanitize_text(q, overrides) for q in step2_raw.questions_for_doctor[:5]]
    next_steps = [sanitize_text(s, overrides) for s in step2_raw.next_steps[:4]]

    if "otc_steroid_cream" in context.prior_treatments:
        steroid_note = (
            "Tell the clinician you tried an OTC steroid cream—it can temporarily calm redness "
            "and alter or worsen fungal patterns such as ringworm."
        )
        if not any("steroid" in s.lower() for s in next_steps):
            next_steps = [steroid_note, *next_steps[:3]]
        overrides.append("steroid_masking_caution")

    if urgency == "urgent_medical_care":
        emergency_note = (
            "In India, call 112 / 108 (or your local emergency number) right away for severe "
            "swelling, breathing trouble, high fever, or rapidly worsening pain."
        )
        if not any("112" in s for s in next_steps):
            next_steps = [emergency_note, *next_steps[:3]]
        overrides.append("regional_emergency_cue")

    return SkinTriageResult(
        positioning_notice=POSITIONING_NOTICE,
        image_quality=quality,
        visual_features=visual_features,
        possible_conditions=conditions,
        urgency_level=urgency,
        red_flags_detected=red_flags,
        questions_for_doctor=questions,
        next_steps=next_steps,
        meta=PipelineMeta(
            request_id=req_id,
            pipeline_provider=active_step2.provider_name,  # type: ignore[arg-type]
            model=active_step2.model_name,
            step1_model=active_step1.model_name,
            step2_model=active_step2.model_name,
            service_tier=settings.vlm_service_tier,
            escalated_to_primary=escalated,
            step2_received_image=step2_image is not None,
            escalation_reasons=escalation_reasons,
            step1_latency_ms=step1_ms,
            step2_latency_ms=step2_ms,
            total_latency_ms=step1_ms + step2_ms,
            prompt_tokens=ledger.prompt_tokens,
            completion_tokens=ledger.completion_tokens,
            estimated_cost_usd=round(step1_cost + step2_cost, 6),
            safety_overrides_applied=overrides,
            schema_repaired=repaired_1 or repaired_2,
            image_count=total_images,
        ),
    )
