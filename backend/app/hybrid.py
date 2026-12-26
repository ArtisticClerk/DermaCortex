"""Latency-bounded 3-stage selective hybrid router:
Flash-Lite Step 1 (~1.5s) -> Gemini 4 Hydrogen (~10s) || selective Opus 5.6 (<=13s hard timeout).
Keeps total wall-clock latency inside the 15-20s interactive budget on both routine and escalated scans.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid

from app.config import Settings
from app.image_utils import PreparedImage
from app.model_profiles import ANTHROPIC_PROFILE, GEMINI_PROFILE
from app.pipeline import _run_validated_step, estimate_cost_usd
from app.safety import (
    enforce_conditions_and_urgency,
    evaluate_red_flags,
    max_urgency,
    sanitize_text,
)
from app.schemas import (
    POSITIONING_NOTICE,
    PipelineMeta,
    PossibleCondition,
    SkinTriageResult,
    Step1Output,
    Step2Draft,
    UrgencyLevel,
    UserContext,
    VisualFeatures,
)
from app.taxonomy import TAXONOMY_BY_ID
from app.vlm_adapter import (
    VLMAdapter,
    VLMProviderError,
    build_step1_system_prompt,
    build_step2_system_prompt,
)

logger = logging.getLogger(__name__)

HIGH_RISK_LOCATIONS = frozenset(
    {"eye_or_lip_area", "genital_or_groin_area", "palms_or_soles", "nails"}
)
DEFAULT_OPUS_TIMEOUT_SECONDS = 13.0


def _is_urgent(cond: PossibleCondition) -> bool:
    tax = TAXONOMY_BY_ID.get(cond.category_id)
    return bool(tax and tax.escalation_only)


def _score(cond: PossibleCondition) -> float:
    if cond.confidence_score is not None:
        return cond.confidence_score
    return 0.62 if cond.confidence_tier == "moderate" else 0.42


def should_run_parallel_opus(
    visual_features: VisualFeatures,
    context: UserContext,
) -> list[str]:
    """Decide immediately after fast Step 1 (~1.5s) whether to run Opus 5.6 in parallel with Gemini.

    Running in parallel avoids adding sequential latency (+9-11s) so total response stays <= 15-20s.
    Routine acute rashes and clear-skin selfies skip Opus entirely (~11s, ~$0.010/scan).
    """
    reasons: list[str] = []
    if context.is_new_or_changing_spot or context.abcde_flags:
        reasons.append("changing_spot_or_abcde")
    if context.high_risk_zone or context.body_location in HIGH_RISK_LOCATIONS:
        reasons.append("high_risk_anatomy")
    if context.duration == "over_1_month":
        reasons.append("persistent_over_1_month")
    if visual_features.visual_red_flag_cues:
        reasons.append("visual_red_flag_cues")
    return reasons


def should_trigger_opus_second_opinion(
    gemini_result: SkinTriageResult,
    context: UserContext,
) -> list[str]:
    """Post-Gemini trigger helper (kept for compatibility & unit inspection)."""
    if gemini_result.image_quality.status == "rejected":
        return []
    reasons = should_run_parallel_opus(gemini_result.visual_features, context)
    conds = gemini_result.possible_conditions
    if any(_is_urgent(c) for c in conds) and "gemini_flagged_urgent_pattern" not in reasons:
        reasons.append("gemini_flagged_urgent_pattern")
    if conds:
        s1 = _score(conds[0])
        if s1 < 0.65:
            reasons.append("low_primary_confidence")
        elif len(conds) >= 2 and (s1 - _score(conds[1])) <= 0.15:
            reasons.append("narrow_confidence_gap")
    return reasons


def merge_gemini_and_opus(
    *,
    gemini_result: SkinTriageResult,
    opus_conditions: list[PossibleCondition],
    opus_urgency: UrgencyLevel,
    opus_questions: list[str],
    opus_next_steps: list[str],
    context: UserContext,
    overrides: list[str],
) -> tuple[list[PossibleCondition], UrgencyLevel, list[str], list[str]]:
    """Deterministically combine Gemini (calibrated) and Opus 5.6 (high-risk precision)."""
    _red_flags, red_flag_floor = evaluate_red_flags(context, gemini_result.visual_features)
    g_conds = gemini_result.possible_conditions
    o_conds = opus_conditions
    g1 = g_conds[0] if g_conds else None
    o1 = o_conds[0] if o_conds else None

    g1_urgent = bool(g1 and _is_urgent(g1))
    o1_urgent = bool(o1 and _is_urgent(o1))
    o_any_strong_urgent = any(_is_urgent(c) and _score(c) >= 0.50 for c in o_conds)

    if g1 and o1 and g1_urgent and o1_urgent and g1.category_id == o1.category_id:
        avg_score = round((_score(g1) + _score(o1)) / 2.0, 2)
        merged = [g1.model_copy(update={"confidence_score": avg_score})]
        urgency = max_urgency(
            max_urgency(gemini_result.urgency_level, opus_urgency), "prompt_dermatologist"
        )
        overrides.append(f"hybrid:consensus_urgent:{g1.category_id}")
    elif g1 and o1 and o1_urgent and not g1_urgent and _score(o1) >= 0.50:
        merged = [o1]
        if g1.category_id != o1.category_id:
            merged.append(g1)
        urgency = max_urgency(opus_urgency, "prompt_dermatologist")
        overrides.append(f"hybrid:opus_urgent_promotion:{o1.category_id}")
    elif (
        g1
        and o1
        and o1.category_id in {"other_unclear", "normal_skin"}
        and not o_any_strong_urgent
        and (not g1_urgent or _score(g1) < 0.72)
    ):
        merged = [o1]
        base_urg: UrgencyLevel = (
            "self_care_observation" if o1.category_id == "normal_skin" else "routine_dermatologist"
        )
        urgency = max_urgency(red_flag_floor, base_urg)
        overrides.append(f"hybrid:opus_cleared_weak_urgent:{o1.category_id}")
    elif g1_urgent and o1_urgent:
        merged = [o1] if o1 else []
        if g1 and (not o1 or g1.category_id != o1.category_id):
            merged.append(g1)
        urgency = max_urgency(
            max_urgency(gemini_result.urgency_level, opus_urgency), "prompt_dermatologist"
        )
        overrides.append("hybrid:urgent_subtype_union")
    else:
        merged = list(g_conds)
        urgency = max_urgency(gemini_result.urgency_level, red_flag_floor)
        overrides.append("hybrid:kept_gemini_primary")

    if any(_is_urgent(c) for c in merged):
        urgency = max_urgency(urgency, "prompt_dermatologist")
    urgency = max_urgency(urgency, red_flag_floor)

    seen_q: set[str] = set()
    questions: list[str] = []
    for q in [*gemini_result.questions_for_doctor, *opus_questions]:
        norm = q.strip().lower()
        if norm and norm not in seen_q:
            seen_q.add(norm)
            questions.append(q)
        if len(questions) >= 5:
            break

    seen_s: set[str] = set()
    steps: list[str] = []
    for st in [*gemini_result.next_steps, *opus_next_steps]:
        norm = st.strip().lower()
        if norm and norm not in seen_s:
            seen_s.add(norm)
            steps.append(st)
        if len(steps) >= 4:
            break

    return merged[:3], urgency, questions, steps


async def run_hybrid_triage_pipeline(
    *,
    prepared_image: PreparedImage,
    context: UserContext,
    step1_lite: VLMAdapter,
    gemini_primary: VLMAdapter,
    opus_second_opinion: VLMAdapter,
    settings: Settings,
    extra_images: tuple[PreparedImage, ...] = (),
    opus_timeout_seconds: float = DEFAULT_OPUS_TIMEOUT_SECONDS,
    request_id: str | None = None,
) -> SkinTriageResult:
    """Execute latency-bounded hybrid: Flash-Lite (~1.5s) -> Gemini || timed Opus (<=15-20s total)."""
    req_id = request_id or uuid.uuid4().hex[:12]
    overrides: list[str] = []
    capped_extras = extra_images[:2]
    total_images = 1 + len(capped_extras)

    # Stage 1: fast Gemini 3.5 Flash-Lite (~1.4s vs Haiku ~6s) to preserve the 15-20s budget
    s1_prompt = (
        f"Assess photo quality across {total_images} submitted angle(s) for skin observation "
        "and describe objective visual markers only.\n"
        f"IMAGE_METRICS_JSON: {prepared_image.stats.model_dump_json()}"
    )
    step1_raw, step1_ms, ledger_1, repaired_1, s1_cost_override = await _run_validated_step(
        adapter=step1_lite,
        system_prompt=build_step1_system_prompt(profile=GEMINI_PROFILE),
        user_prompt=s1_prompt,
        image=prepared_image,
        extra_images=capped_extras,
        schema_cls=Step1Output,
    )
    assert isinstance(step1_raw, Step1Output)
    s1_cost = (
        s1_cost_override
        if s1_cost_override is not None
        else estimate_cost_usd(
            ledger_1,
            input_cost_per_1m=settings.vlm_step1_input_cost_per_1m,
            output_cost_per_1m=settings.vlm_step1_output_cost_per_1m,
            service_tier=settings.vlm_service_tier,
        )
    )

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
    red_flags, red_flag_floor = evaluate_red_flags(context, visual_features)

    # Short-circuit on unusable rejected image
    if quality.status == "rejected":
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
        return SkinTriageResult(
            positioning_notice=POSITIONING_NOTICE,
            image_quality=quality,
            visual_features=visual_features,
            possible_conditions=[],
            urgency_level=max_urgency("routine_dermatologist", red_flag_floor),
            red_flags_detected=red_flags,
            questions_for_doctor=[
                "Could you evaluate this area in person since the photo was unclear?",
                "What lighting or angle helps you assess skin changes best during tele-consultation?",
            ],
            next_steps=next_steps,
            meta=PipelineMeta(
                request_id=req_id,
                pipeline_provider="hybrid",
                model=f"hybrid:{step1_lite.model_name}",
                step1_model=step1_lite.model_name,
                step2_model="",
                service_tier=settings.vlm_service_tier,
                escalated_to_primary=False,
                step2_received_image=False,
                step1_latency_ms=step1_ms,
                step2_latency_ms=0,
                total_latency_ms=step1_ms,
                prompt_tokens=ledger_1.prompt_tokens,
                completion_tokens=ledger_1.completion_tokens,
                estimated_cost_usd=round(s1_cost, 6),
                safety_overrides_applied=[*overrides, "hybrid:rejected_step1"],
                schema_repaired=repaired_1,
                image_count=total_images,
            ),
        )

    sanitized_note = " ".join(
        ch for ch in "".join(c if c >= " " else " " for c in context.free_text_note).split()
    )[:280]
    context_payload = context.model_dump(
        exclude={"consent_accepted", "consent_version", "consent_timestamp_utc"}
    )
    context_payload["free_text_note"] = sanitized_note
    quality_handover = quality.model_dump(exclude={"metrics"})

    parallel_reasons = should_run_parallel_opus(visual_features, context)
    handover_payload = {
        "escalated_from_lite_tier": True,
        "step1_model": step1_lite.model_name,
        "escalation_reasons": parallel_reasons or ["policy_always_primary_step2"],
        "image_attached_for_second_opinion": True,
        "image_count": total_images,
    }
    step2_prompt = (
        "Combine Step 1 intake notes with the user's context chips and produce Step2Draft JSON.\n"
        f"STEP1_IMAGE_QUALITY_JSON: {json.dumps(quality_handover)}\n"
        f"STEP1_VISUAL_FEATURES_JSON: {visual_features.model_dump_json()}\n"
        f"ESCALATION_HANDOVER_JSON: {json.dumps(handover_payload)}\n"
        f"USER_CONTEXT_JSON: {json.dumps(context_payload)}"
    )

    gemini_task = asyncio.create_task(
        _run_validated_step(
            adapter=gemini_primary,
            system_prompt=build_step2_system_prompt(profile=GEMINI_PROFILE),
            user_prompt=step2_prompt,
            image=prepared_image,
            extra_images=capped_extras,
            schema_cls=Step2Draft,
        )
    )

    opus_outcome: tuple[Step2Draft, int, object, bool, float | None] | None = None
    opus_fallback_tag: str | None = None

    if parallel_reasons:
        opus_task = asyncio.create_task(
            _run_validated_step(
                adapter=opus_second_opinion,
                system_prompt=build_step2_system_prompt(profile=ANTHROPIC_PROFILE),
                user_prompt=step2_prompt,
                image=prepared_image,
                extra_images=capped_extras,
                schema_cls=Step2Draft,
            )
        )
        try:
            g_res, o_res = await asyncio.gather(
                gemini_task,
                asyncio.wait_for(opus_task, timeout=opus_timeout_seconds),
                return_exceptions=True,
            )
        except Exception:
            raise
        if isinstance(g_res, BaseException):
            raise g_res
        gem_raw, gem_ms, gem_ledger, gem_repaired, gem_cost_override = g_res
        if isinstance(o_res, BaseException):
            if isinstance(o_res, TimeoutError):
                opus_fallback_tag = "hybrid:opus_timeout_fallback"
                logger.warning("Opus second opinion exceeded %.1fs cap; returning Gemini.", opus_timeout_seconds)
            elif isinstance(o_res, VLMProviderError):
                opus_fallback_tag = "hybrid:opus_error_fallback"
                logger.warning("Opus second opinion failed (%s); returning Gemini.", o_res)
            else:
                opus_fallback_tag = "hybrid:opus_error_fallback"
                logger.warning("Opus second opinion error (%s); returning Gemini.", o_res.__class__.__name__)
        else:
            opus_outcome = o_res  # type: ignore[assignment]
    else:
        gem_raw, gem_ms, gem_ledger, gem_repaired, gem_cost_override = await gemini_task

    assert isinstance(gem_raw, Step2Draft)
    gem_cost = (
        gem_cost_override
        if gem_cost_override is not None
        else estimate_cost_usd(
            gem_ledger,
            input_cost_per_1m=settings.vlm_input_cost_per_1m,
            output_cost_per_1m=settings.vlm_output_cost_per_1m,
            service_tier=settings.vlm_service_tier,
        )
    )
    gem_conds, gem_urg = enforce_conditions_and_urgency(
        conditions=gem_raw.possible_conditions,
        draft_urgency=gem_raw.urgency_level,
        red_flags=red_flags,
        red_flag_floor=red_flag_floor,
        overrides=overrides,
        profile=GEMINI_PROFILE,
    )
    gem_q = [sanitize_text(q, overrides) for q in gem_raw.questions_for_doctor[:5]]
    gem_steps = [sanitize_text(s, overrides) for s in gem_raw.next_steps[:4]]

    if "otc_steroid_cream" in context.prior_treatments:
        steroid_note = (
            "Tell the clinician you tried an OTC steroid cream—it can temporarily calm redness "
            "and alter or worsen fungal patterns such as ringworm."
        )
        if not any("steroid" in s.lower() for s in gem_steps):
            gem_steps = [steroid_note, *gem_steps[:3]]
        overrides.append("steroid_masking_caution")

    gemini_result = SkinTriageResult(
        positioning_notice=POSITIONING_NOTICE,
        image_quality=quality,
        visual_features=visual_features,
        possible_conditions=gem_conds,
        urgency_level=gem_urg,
        red_flags_detected=red_flags,
        questions_for_doctor=gem_q,
        next_steps=gem_steps,
        meta=PipelineMeta(
            request_id=req_id,
            pipeline_provider="hybrid",
            model=f"hybrid:{gemini_primary.model_name}",
            step1_model=step1_lite.model_name,
            step2_model=gemini_primary.model_name,
            service_tier=settings.vlm_service_tier,
            escalated_to_primary=True,
            step2_received_image=True,
            escalation_reasons=parallel_reasons,
            step1_latency_ms=step1_ms,
            step2_latency_ms=gem_ms,
            total_latency_ms=step1_ms + gem_ms,
            prompt_tokens=ledger_1.prompt_tokens + gem_ledger.prompt_tokens,
            completion_tokens=ledger_1.completion_tokens + gem_ledger.completion_tokens,
            estimated_cost_usd=round(s1_cost + gem_cost, 6),
            safety_overrides_applied=overrides,
            schema_repaired=repaired_1 or gem_repaired,
            image_count=total_images,
        ),
    )

    if opus_outcome is None:
        tag = opus_fallback_tag or "hybrid:skipped_non_escalated"
        final_overrides = [*overrides, tag]
        final_steps = list(gem_steps)
        if gem_urg == "urgent_medical_care":
            emergency_note = (
                "In India, call 112 / 108 (or your local emergency number) right away for severe "
                "swelling, breathing trouble, high fever, or rapidly worsening pain."
            )
            if not any("112" in s for s in final_steps):
                final_steps = [emergency_note, *final_steps[:3]]
            final_overrides.append("regional_emergency_cue")
        return gemini_result.model_copy(
            update={
                "next_steps": final_steps,
                "meta": gemini_result.meta.model_copy(
                    update={"safety_overrides_applied": final_overrides}
                ),
            }
        )

    opus_raw, opus_ms, opus_ledger, opus_repaired, opus_cost_override = opus_outcome
    assert isinstance(opus_raw, Step2Draft)
    opus_cost = (
        opus_cost_override
        if opus_cost_override is not None
        else estimate_cost_usd(
            opus_ledger,  # type: ignore[arg-type]
            input_cost_per_1m=settings.anthropic_input_cost_per_1m,
            output_cost_per_1m=settings.anthropic_output_cost_per_1m,
            service_tier="standard",
        )
    )
    opus_overrides: list[str] = []
    opus_conds, opus_urg = enforce_conditions_and_urgency(
        conditions=opus_raw.possible_conditions,
        draft_urgency=opus_raw.urgency_level,
        red_flags=red_flags,
        red_flag_floor=red_flag_floor,
        overrides=opus_overrides,
        profile=ANTHROPIC_PROFILE,
    )
    opus_q = [sanitize_text(q, opus_overrides) for q in opus_raw.questions_for_doctor[:5]]
    opus_steps = [sanitize_text(s, opus_overrides) for s in opus_raw.next_steps[:4]]

    merged_overrides = [
        *overrides,
        *(f"opus:{tag}" for tag in opus_overrides),
        f"hybrid:parallel_opus:{','.join(parallel_reasons)}",
    ]
    merged_conds, merged_urg, merged_q, merged_steps = merge_gemini_and_opus(
        gemini_result=gemini_result,
        opus_conditions=opus_conds,
        opus_urgency=opus_urg,
        opus_questions=opus_q,
        opus_next_steps=opus_steps,
        context=context,
        overrides=merged_overrides,
    )
    if merged_urg == "urgent_medical_care":
        emergency_note = (
            "In India, call 112 / 108 (or your local emergency number) right away for severe "
            "swelling, breathing trouble, high fever, or rapidly worsening pain."
        )
        if not any("112" in s for s in merged_steps):
            merged_steps = [emergency_note, *merged_steps[:3]]
        merged_overrides.append("regional_emergency_cue")

    # Wall-clock step 2 latency is max(gemini, opus) because both run concurrently!
    wall_step2_ms = max(gem_ms, opus_ms)
    return SkinTriageResult(
        positioning_notice=POSITIONING_NOTICE,
        image_quality=quality,
        visual_features=visual_features,
        possible_conditions=merged_conds,
        urgency_level=merged_urg,
        red_flags_detected=red_flags,
        questions_for_doctor=merged_q,
        next_steps=merged_steps,
        meta=PipelineMeta(
            request_id=req_id,
            pipeline_provider="hybrid",
            model=f"hybrid:{gemini_primary.model_name}+{opus_second_opinion.model_name}",
            step1_model=step1_lite.model_name,
            step2_model=f"{gemini_primary.model_name}+{opus_second_opinion.model_name}",
            service_tier=settings.vlm_service_tier,
            escalated_to_primary=True,
            step2_received_image=True,
            escalation_reasons=parallel_reasons,
            step1_latency_ms=step1_ms,
            step2_latency_ms=wall_step2_ms,
            total_latency_ms=step1_ms + wall_step2_ms,
            prompt_tokens=ledger_1.prompt_tokens + gem_ledger.prompt_tokens + opus_ledger.prompt_tokens,  # type: ignore[attr-defined]
            completion_tokens=(
                ledger_1.completion_tokens
                + gem_ledger.completion_tokens
                + opus_ledger.completion_tokens  # type: ignore[attr-defined]
            ),
            estimated_cost_usd=round(s1_cost + gem_cost + opus_cost, 6),
            safety_overrides_applied=merged_overrides,
            schema_repaired=repaired_1 or gem_repaired or opus_repaired,
            image_count=total_images,
        ),
    )
