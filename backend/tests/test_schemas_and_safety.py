"""Tests for locked Phase 1 taxonomy, schemas, red-flag escalation, and wording sanitizer."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.safety import enforce_conditions_and_urgency, evaluate_red_flags, sanitize_text
from app.schemas import PossibleCondition, SkinTriageResult, UserContext, VisualFeatures
from app.taxonomy import ALLOWED_CONDITION_IDS, TAXONOMY_ITEMS


def _clear_visual_features(**overrides: object) -> VisualFeatures:
    base = {
        "skin_area_visible": True,
        "visible_body_region": "arms_or_hands",
        "morphology": "Flat localized patch",
        "border": "Moderately defined edge",
        "color_relative_to_skin": "Slightly darker than surrounding skin",
        "scaling_or_crust": "Fine dry surface scale",
        "distribution": "Single site",
        "visual_red_flag_cues": [],
    }
    base.update(overrides)
    return VisualFeatures.model_validate(base)


def test_taxonomy_has_expected_16_locked_buckets() -> None:
    assert len(TAXONOMY_ITEMS) == 16
    assert len(set(ALLOWED_CONDITION_IDS)) == 16
    assert "normal_skin" in ALLOWED_CONDITION_IDS
    assert "other_unclear" in ALLOWED_CONDITION_IDS
    assert "bcc_like_lesion" in ALLOWED_CONDITION_IDS
    assert "scc_like_lesion" in ALLOWED_CONDITION_IDS
    assert "melanoma_like_lesion" in ALLOWED_CONDITION_IDS
    assert "urgent_evaluation_lesion" not in ALLOWED_CONDITION_IDS
    assert "seborrheic_dermatitis" not in ALLOWED_CONDITION_IDS
    escalation_ids = {item.category_id for item in TAXONOMY_ITEMS if item.escalation_only}
    assert escalation_ids == {"bcc_like_lesion", "scc_like_lesion", "melanoma_like_lesion"}


def test_schema_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        UserContext.model_validate({"unknown_field": "nope"})


def test_hard_coded_red_flags_escalate_to_urgent() -> None:
    ctx = UserContext(
        symptoms=["warm_or_swollen", "spreading_fast", "fever_or_unwell"],
        spreading=True,
    )
    flags, floor = evaluate_red_flags(ctx, _clear_visual_features())
    flag_ids = {f.flag_id for f in flags}
    assert "systemic_fever" in flag_ids
    assert "spreading_warmth_swelling" in flag_ids
    assert floor == "urgent_medical_care"


def test_visual_and_context_changing_spot_merges_source_as_both() -> None:
    ctx = UserContext(is_new_or_changing_spot=True)
    vf = _clear_visual_features(visual_red_flag_cues=["marked_asymmetry_or_multi_tone"])
    flags, floor = evaluate_red_flags(ctx, vf)
    matching = [f for f in flags if f.flag_id == "unusual_or_changing_lesion"]
    assert len(matching) == 1
    assert matching[0].source == "both"
    assert floor == "prompt_dermatologist"


def test_wording_sanitizer_blocks_diagnosis_and_prescription_claims() -> None:
    overrides: list[str] = []
    dirty = (
        "You definitely have eczema and should apply steroid cream daily. "
        "It is definitely benign and not skin cancer."
    )
    cleaned = sanitize_text(dirty, overrides)
    lower = cleaned.lower()
    assert "you definitely have" not in lower
    assert "apply steroid" not in lower
    assert "definitely benign" not in lower
    assert "not skin cancer" not in lower
    assert any("diagnosis_claim" in o for o in overrides)
    assert any("prescription_claim" in o for o in overrides)
    assert any("unsafe_reassurance" in o for o in overrides)


def test_enforce_conditions_injects_urgent_bucket_and_applies_floor() -> None:
    overrides: list[str] = []
    ctx = UserContext(is_new_or_changing_spot=True)
    flags, floor = evaluate_red_flags(ctx, _clear_visual_features())
    conditions, urgency = enforce_conditions_and_urgency(
        conditions=[
            PossibleCondition(
                category_id="hyperpigmentation_melasma",
                display_label="wrong label should normalize",
                confidence_tier="moderate",
                rationale="You have uneven pigment.",
                educational_summary="Keep monitoring.",
            )
        ],
        draft_urgency="self_care_observation",
        red_flags=flags,
        red_flag_floor=floor,
        overrides=overrides,
    )
    assert conditions[0].display_label == "Dark spots / uneven pigmentation"
    assert urgency == "prompt_dermatologist"
    assert any(o.startswith("urgency_floor:") for o in overrides)


def test_skin_triage_result_json_schema_has_required_sections() -> None:
    schema = SkinTriageResult.model_json_schema()
    props = schema["properties"]
    for key in (
        "image_quality",
        "visual_features",
        "possible_conditions",
        "urgency_level",
        "red_flags_detected",
        "questions_for_doctor",
    ):
        assert key in props
