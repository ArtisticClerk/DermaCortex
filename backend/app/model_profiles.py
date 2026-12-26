"""Per-provider model profiles: separate prompt addenda & calibration thresholds for Gemini vs Anthropic."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModelProfile:
    name: str
    step1_prompt_addendum: str
    step2_prompt_addendum: str
    high_confidence_threshold: float
    high_confidence_second_max_gap: float
    standard_second_max_gap: float
    third_max_spread_from_top: float
    third_max_gap_from_second: float
    min_secondary_match_score: float
    min_urgent_retention_score: float
    urgent_retention_max_gap_from_top: float


# Path A (Gemini 3.5 Flash-Lite -> Gemini 4 Hydrogen): frozen baseline (82.4% balanced Top-1 accuracy).
GEMINI_PROFILE = ModelProfile(
    name="gemini",
    step1_prompt_addendum="",
    step2_prompt_addendum="",
    high_confidence_threshold=0.78,
    high_confidence_second_max_gap=0.15,
    standard_second_max_gap=0.20,
    third_max_spread_from_top=0.12,
    third_max_gap_from_second=0.08,
    min_secondary_match_score=0.15,
    min_urgent_retention_score=0.20,
    urgent_retention_max_gap_from_top=1.00,
)


# Path B (Claude Haiku 5.5 -> Claude Opus 5.6): calibrated to reduce false positives on benign mimics
# (regular nevi, waxy stuck-on SK, symmetric dome-shaped DF) while preserving high-risk recall.
ANTHROPIC_PROFILE = ModelProfile(
    name="anthropic",
    step1_prompt_addendum=(
        "\n- Calibration note: mark image_quality.status=\"acceptable\" when the lesion border, "
        "surface texture, and color contrast are sharp and evenly lit; do NOT downgrade crisp "
        "clinical close-ups to \"retake_recommended\" solely for minor background shadows or lack "
        "of wide surrounding skin."
    ),
    step2_prompt_addendum=(
        "\n10. ANTHROPIC SPECIFICITY & FALSE-POSITIVE CALIBRATION (CRITICAL):\n"
        "   - Do NOT reflexively assign melanoma_like_lesion, bcc_like_lesion, or scc_like_lesion "
        "solely because malignancy cannot be ruled out from a photo. Place that caveat in "
        "questions_for_doctor/next_steps, NOT as an inflated malignancy score.\n"
        "   - Reserve confidence_score >= 0.45 for urgent-check buckets strictly when concrete, "
        "objective high-risk morphology is visible (e.g., marked asymmetry, notched/irregular border, "
        "3+ mottled shades including blue-white/gray/black, pearly rolled translucent border, "
        "central ulceration/bleeding, crusted non-healing indurated plaque, or acral/nail-fold streak).\n"
        "   - Uniform, symmetric, sharply bordered pigmented spots (1–2 even shades, no ulceration or "
        "bleeding) should rank \"other_unclear\" #1 (low-risk routine check to confirm), keeping any "
        "melanoma_like_lesion score < 0.35 unless genuinely atypical cues exist.\n"
        "   - Well-circumscribed waxy/stuck-on tan-brown hyperkeratotic plaques without ulceration or "
        "firm induration should rank \"other_unclear\" #1 rather than scc_like_lesion/melanoma_like_lesion.\n"
        "   - Small, symmetric, matte brown-pink firm papules/nodules without pearly sheen, rolled edge, "
        "telangiectasia, or bleeding should rank \"other_unclear\" #1 rather than bcc_like_lesion.\n"
        "   - Never declare a lesion \"benign\" or \"not cancer\" in rationale text; describe objective "
        "symmetry/uniformity and advise routine clinician review to confirm."
    ),
    high_confidence_threshold=0.78,
    high_confidence_second_max_gap=0.15,
    standard_second_max_gap=0.18,
    third_max_spread_from_top=0.12,
    third_max_gap_from_second=0.08,
    min_secondary_match_score=0.18,
    min_urgent_retention_score=0.42,
    urgent_retention_max_gap_from_top=0.35,
)


def get_model_profile(provider_name: str) -> ModelProfile:
    """Select the independent tuning profile for the active provider."""
    if provider_name == "anthropic":
        return ANTHROPIC_PROFILE
    return GEMINI_PROFILE
