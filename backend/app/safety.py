"""Deterministic safety layer: hard-coded red-flag escalation and non-diagnostic wording guard."""

from __future__ import annotations

import logging
import re

from app.model_profiles import GEMINI_PROFILE, ModelProfile
from app.schemas import (
    PossibleCondition,
    RedFlagDetected,
    UrgencyLevel,
    UserContext,
    VisualFeatures,
)
from app.taxonomy import TAXONOMY_BY_ID

logger = logging.getLogger(__name__)

URGENCY_RANK: dict[UrgencyLevel, int] = {
    "self_care_observation": 0,
    "routine_dermatologist": 1,
    "prompt_dermatologist": 2,
    "urgent_medical_care": 3,
}

# Deterministic confidence-gap thresholds for deciding whether to show 1, 2, or 3 matches.
HIGH_CONFIDENCE_THRESHOLD = 0.78
HIGH_CONFIDENCE_SECOND_MAX_GAP = 0.15
STANDARD_SECOND_MAX_GAP = 0.20
THIRD_MAX_SPREAD_FROM_TOP = 0.12
THIRD_MAX_GAP_FROM_SECOND = 0.08
MIN_SECONDARY_MATCH_SCORE = 0.15
MIN_URGENT_RETENTION_SCORE = 0.20

# High-overlap clinical pairs where hiding #2 behind a strict gap risks an overconfident miss.
HIGH_OVERLAP_DIFFERENTIAL_PAIRS: tuple[frozenset[str], ...] = (
    frozenset({"psoriasis", "eczema_atopic_dermatitis"}),
    frozenset({"tinea_fungal_ringworm", "eczema_atopic_dermatitis"}),
    frozenset({"tinea_fungal_ringworm", "psoriasis"}),
    frozenset({"acne_vulgaris", "folliculitis"}),
    frozenset({"contact_dermatitis", "eczema_atopic_dermatitis"}),
    frozenset({"pityriasis_versicolor", "hyperpigmentation_melasma"}),
    frozenset({"urticaria_hives", "insect_bite_papular_urticaria"}),
    frozenset({"xerosis_dry_skin", "eczema_atopic_dermatitis"}),
)
OVERLAP_PAIR_MAX_GAP = 0.30
OVERLAP_PAIR_MIN_SCORE = 0.22


def _is_high_overlap_pair(id_a: str, id_b: str) -> bool:
    pair = frozenset({id_a, id_b})
    return any(pair == ref for ref in HIGH_OVERLAP_DIFFERENTIAL_PAIRS)


def _is_urgent_bucket(cond: PossibleCondition) -> bool:
    tax = TAXONOMY_BY_ID.get(cond.category_id)
    return bool(tax and tax.escalation_only)


def _effective_score(cond: PossibleCondition) -> float:
    if cond.confidence_score is not None:
        return cond.confidence_score
    return 0.62 if cond.confidence_tier == "moderate" else 0.42


def filter_conditions_by_confidence_gap(
    conditions: list[PossibleCondition],
    *,
    profile: ModelProfile = GEMINI_PROFILE,
) -> list[PossibleCondition]:
    """Keep 1 clear winner, add #2 inside narrow gap, #3 only when all 3 cluster tightly.

    Safety override (parameterized per ModelProfile): retains escalation_only urgent patterns
    (BCC-like / SCC-like / melanoma-like) scoring >= profile.min_urgent_retention_score and
    within profile.urgent_retention_max_gap_from_top of the lead score.
    """
    if len(conditions) <= 1:
        return conditions

    ranked = sorted(conditions, key=_effective_score, reverse=True)
    s1 = _effective_score(ranked[0])
    s2 = _effective_score(ranked[1])
    gap_12 = s1 - s2

    kept: list[PossibleCondition] = [ranked[0]]
    max_gap_12 = (
        profile.high_confidence_second_max_gap
        if s1 >= profile.high_confidence_threshold
        else profile.standard_second_max_gap
    )
    if s2 >= profile.min_secondary_match_score and gap_12 <= max_gap_12 + 1e-9:
        kept.append(ranked[1])
        if len(ranked) >= 3:
            s3 = _effective_score(ranked[2])
            if (
                s3 >= profile.min_secondary_match_score
                and (s1 - s3) <= profile.third_max_spread_from_top + 1e-9
                and (s2 - s3) <= profile.third_max_gap_from_second + 1e-9
            ):
                kept.append(ranked[2])

    kept_ids = {c.category_id for c in kept}
    lead_id = ranked[0].category_id
    for cand in ranked[1:]:
        cand_score = _effective_score(cand)
        if cand.category_id in kept_ids:
            continue
        if (
            _is_urgent_bucket(cand)
            and cand_score >= profile.min_urgent_retention_score
            and (s1 - cand_score) <= profile.urgent_retention_max_gap_from_top + 1e-9
        ):
            kept.append(cand)
            kept_ids.add(cand.category_id)
        elif (
            _is_high_overlap_pair(lead_id, cand.category_id)
            and cand_score >= OVERLAP_PAIR_MIN_SCORE
            and (s1 - cand_score) <= OVERLAP_PAIR_MAX_GAP + 1e-9
        ):
            kept.append(cand)
            kept_ids.add(cand.category_id)
    return kept[:3]

# Tuple of (compiled pattern, replacement text, rule label)
_PROHIBITED_WORDING_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\byou (?:definitely )?have\b", re.I), "this may resemble", "diagnosis_claim"),
    (re.compile(r"\bdiagnosed with\b", re.I), "potentially consistent with", "diagnosis_claim"),
    (re.compile(r"\bthis is definitely\b", re.I), "this appearance may overlap with", "certainty_claim"),
    (re.compile(r"\bconfirmed case of\b", re.I), "visual pattern overlapping with", "certainty_claim"),
    (
        re.compile(r"\b(?:definitely|clearly) benign\b", re.I),
        "needs in-person clinician evaluation to confirm",
        "unsafe_reassurance",
    ),
    (
        re.compile(r"\b(?:not skin cancer|no need to see a doctor|safe to ignore)\b", re.I),
        "should be assessed by a clinician if concerning or changing",
        "unsafe_reassurance",
    ),
    (
        re.compile(
            r"\b(?:prescribe|take antibiotics|apply (?:a )?(?:steroid|betamethasone|clobetasol|"
            r"ketoconazole|mometasone|hydrocortisone)|oral steroids?)\b",
            re.I,
        ),
        "ask a qualified doctor about suitable options",
        "prescription_claim",
    ),
    (
        re.compile(r"\b(?:skin cancer|melanoma|carcinoma)\b", re.I),
        "serious skin lesion requiring in-person evaluation",
        "malignancy_label",
    ),
)


def max_urgency(a: UrgencyLevel, b: UrgencyLevel) -> UrgencyLevel:
    return a if URGENCY_RANK[a] >= URGENCY_RANK[b] else b


def evaluate_red_flags(
    context: UserContext,
    visual_features: VisualFeatures,
) -> tuple[list[RedFlagDetected], UrgencyLevel]:
    """Run hard-coded red-flag checks across user context chips and Step 1 visual cues."""
    flags: dict[str, RedFlagDetected] = {}
    symptoms = set(context.symptoms)
    visual_cues = set(visual_features.visual_red_flag_cues)
    floor: UrgencyLevel = "self_care_observation"

    def add_flag(
        flag_id: str,
        label: str,
        source: str,
        action_note: str,
        urgency: UrgencyLevel,
    ) -> None:
        nonlocal floor
        floor = max_urgency(floor, urgency)
        if flag_id in flags:
            existing = flags[flag_id]
            merged_source = "both" if existing.source != source else existing.source
            flags[flag_id] = RedFlagDetected(
                flag_id=flag_id,
                label=existing.label,
                source=merged_source,  # type: ignore[arg-type]
                action_note=existing.action_note,
            )
        else:
            flags[flag_id] = RedFlagDetected(
                flag_id=flag_id,
                label=label,
                source=source,  # type: ignore[arg-type]
                action_note=action_note,
            )

    if "bleeding" in symptoms:
        add_flag(
            "active_bleeding",
            "Active bleeding reported",
            "user_context",
            "Apply gentle clean pressure if bleeding continues and seek prompt medical evaluation.",
            "urgent_medical_care",
        )
    if "active_bleeding" in visual_cues:
        add_flag(
            "active_bleeding",
            "Possible bleeding or raw ulceration visible",
            "image",
            "Bleeding or open skin spots need prompt in-person medical evaluation.",
            "urgent_medical_care",
        )

    if "fever_or_unwell" in symptoms:
        add_flag(
            "systemic_fever",
            "Fever or feeling unwell with skin changes",
            "user_context",
            "A rash paired with fever or chills warrants urgent medical evaluation today.",
            "urgent_medical_care",
        )

    if "face_lip_swelling" in symptoms:
        add_flag(
            "airway_face_swelling",
            "Facial, lip, eyelid, or throat swelling",
            "user_context",
            "Seek emergency medical care immediately, especially if breathing or swallowing feels tight.",
            "urgent_medical_care",
        )

    if "warm_or_swollen" in symptoms and (context.spreading or "spreading_fast" in symptoms):
        add_flag(
            "spreading_warmth_swelling",
            "Rapidly spreading warmth or swelling",
            "user_context",
            "Fast-spreading warm or swollen skin can signal infection needing urgent in-person care.",
            "urgent_medical_care",
        )
    if "rapid_necrosis_or_severe_swelling" in visual_cues:
        add_flag(
            "spreading_warmth_swelling",
            "Marked swelling or severe tissue change visible",
            "image",
            "Seek urgent in-person medical care for severe swelling or darkened tender tissue.",
            "urgent_medical_care",
        )

    if "blistering" in symptoms and ("painful_or_tender" in symptoms or "spreading_fast" in symptoms):
        add_flag(
            "painful_blistering",
            "Painful or spreading blistering",
            "user_context",
            "Painful or spreading blisters should be assessed urgently by a doctor.",
            "urgent_medical_care",
        )
    if "extensive_blistering" in visual_cues:
        add_flag(
            "painful_blistering",
            "Possible blistering visible",
            "image",
            "Extensive or painful blisters warrant urgent medical evaluation.",
            "urgent_medical_care",
        )

    if "oozing_or_crusting" in symptoms and "warm_or_swollen" in symptoms:
        add_flag(
            "possible_secondary_infection",
            "Oozing/crusting with warmth or swelling",
            "user_context",
            "Prompt clinician review is advised to check for a possible skin infection.",
            "prompt_dermatologist",
        )
    if "purulent_oozing_crusting" in visual_cues:
        add_flag(
            "possible_secondary_infection",
            "Possible oozing or heavy crusting visible",
            "image",
            "Prompt in-person review helps rule out secondary infection.",
            "prompt_dermatologist",
        )

    if "marked_asymmetry_or_multi_tone" in visual_cues or context.is_new_or_changing_spot:
        source = (
            "both"
            if ("marked_asymmetry_or_multi_tone" in visual_cues and context.is_new_or_changing_spot)
            else ("image" if "marked_asymmetry_or_multi_tone" in visual_cues else "user_context")
        )
        add_flag(
            "unusual_or_changing_lesion",
            "Unusual or changing spot requires in-person check",
            source,
            "Photos cannot safely evaluate changing or irregular spots—schedule a prompt dermatologist exam.",
            "prompt_dermatologist",
        )

    high_risk_locations = {
        "eye_or_lip_area",
        "genital_or_groin_area",
        "palms_or_soles",
        "nails",
    }
    if context.high_risk_zone or context.body_location in high_risk_locations:
        add_flag(
            "high_risk_anatomy",
            "Sensitive or high-risk anatomical area",
            "user_context",
            "Skin changes near the eyes, lips, genitals, palms, soles, or nails should be examined promptly by a clinician.",
            "prompt_dermatologist",
        )

    if len(context.abcde_flags) >= 2 or (
        context.is_new_or_changing_spot and len(context.abcde_flags) >= 1
    ):
        flagged_abcde = ", ".join(item.replace("_", " ") for item in context.abcde_flags)
        add_flag(
            "abcde_spot_changes",
            "ABCDE warning traits noted on spot",
            "user_context",
            f"Reported ABCDE traits ({flagged_abcde}) warrant an in-person dermatologist check with dermoscopy.",
            "prompt_dermatologist",
        )

    if context.age_band == "child_under_12" and (
        context.spreading or "painful_or_tender" in symptoms or "blistering" in symptoms
    ):
        add_flag(
            "pediatric_caution",
            "Child under 12 with painful, blistering, or spreading rash",
            "user_context",
            "Because childhood rashes evolve quickly, arrange a prompt pediatrician or dermatologist evaluation.",
            "prompt_dermatologist",
        )

    return list(flags.values()), floor


def sanitize_text(text: str, overrides: list[str]) -> str:
    """Replace prohibited diagnostic, certainty, or prescription phrases."""
    cleaned = text.strip()
    for pattern, replacement, rule_label in _PROHIBITED_WORDING_RULES:
        if pattern.search(cleaned):
            cleaned = pattern.sub(replacement, cleaned)
            tag = f"sanitized:{rule_label}"
            if tag not in overrides:
                overrides.append(tag)
    return cleaned


def enforce_conditions_and_urgency(
    conditions: list[PossibleCondition],
    draft_urgency: UrgencyLevel,
    red_flags: list[RedFlagDetected],
    red_flag_floor: UrgencyLevel,
    overrides: list[str],
    *,
    profile: ModelProfile = GEMINI_PROFILE,
) -> tuple[list[PossibleCondition], UrgencyLevel]:
    """Normalize labels to locked taxonomy, sanitize copy, and enforce urgency floors."""
    sanitized_conditions: list[PossibleCondition] = []
    seen_ids: set[str] = set()

    for cond in conditions[:3]:
        if cond.category_id in seen_ids:
            continue
        seen_ids.add(cond.category_id)
        tax = TAXONOMY_BY_ID[cond.category_id]
        rationale = sanitize_text(cond.rationale, overrides)
        summary = sanitize_text(cond.educational_summary or tax.educational_summary, overrides)
        sanitized_conditions.append(
            PossibleCondition(
                category_id=tax.category_id,
                display_label=tax.display_label,
                confidence_tier=cond.confidence_tier,
                confidence_score=cond.confidence_score,
                rationale=rationale,
                educational_summary=summary,
            )
        )

    # Safety: never drop red-flag urgency floors even though urgent_evaluation_lesion is no longer a category bucket.
    if not sanitized_conditions:
        tax = TAXONOMY_BY_ID["other_unclear"]
        sanitized_conditions.append(
            PossibleCondition(
                category_id=tax.category_id,
                display_label=tax.display_label,
                confidence_tier="low",
                confidence_score=0.0,
                rationale="Insufficient specific visual match among the 11 common categories.",
                educational_summary=tax.educational_summary,
            )
        )
        overrides.append("fallback_other_unclear")

    before_filter = len(sanitized_conditions)
    sanitized_conditions = filter_conditions_by_confidence_gap(
        sanitized_conditions, profile=profile
    )
    if len(sanitized_conditions) < before_filter:
        overrides.append(f"confidence_filter:kept_{len(sanitized_conditions)}_of_{before_filter}")

    urgency = max_urgency(draft_urgency, red_flag_floor)
    for cond in sanitized_conditions:
        if _is_urgent_bucket(cond):
            urgency = max_urgency(urgency, "prompt_dermatologist")
            tag = f"urgent_pattern_floor:{cond.category_id}"
            if tag not in overrides:
                overrides.append(tag)
    if any(f.flag_id == "unusual_or_changing_lesion" for f in red_flags):
        urgency = max_urgency(urgency, "prompt_dermatologist")
        overrides.append("red_flag_prompt_floor")

    if urgency != draft_urgency:
        overrides.append(f"urgency_floor:{draft_urgency}->{urgency}")

    return sanitized_conditions, urgency
