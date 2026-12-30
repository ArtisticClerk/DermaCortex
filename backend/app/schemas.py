"""Locked Pydantic v2 JSON schemas for the two-step VLM pipeline, API, and Golden Test Set."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.taxonomy import ConditionId

POSITIONING_NOTICE = (
    "DermaCortex is an experimental proof-of-concept demo showcasing AI-assisted visual "
    "skin observations. Outputs are informational pattern matches only—not a medical "
    "diagnosis, prescription, or substitute for an in-person dermatologist exam. Always "
    "consult a qualified doctor for evaluation or treatment, and seek urgent care "
    "immediately if you experience warning symptoms."
)

QualityStatus = Literal["acceptable", "retake_recommended", "rejected"]
UrgencyLevel = Literal[
    "self_care_observation",
    "routine_dermatologist",
    "prompt_dermatologist",
    "urgent_medical_care",
]
ConfidenceTier = Literal["low", "moderate"]
RedFlagSource = Literal["image", "user_context", "both"]

DurationChip = Literal[
    "less_than_2_days",
    "2_to_7_days",
    "1_to_4_weeks",
    "over_1_month",
    "unsure",
]
BodyLocationChip = Literal[
    "face",
    "scalp_or_neck",
    "chest_or_back",
    "arms_or_hands",
    "legs_or_feet",
    "skin_folds",
    "eye_or_lip_area",
    "genital_or_groin_area",
    "palms_or_soles",
    "nails",
    "other",
]
AgeBand = Literal[
    "child_under_12",
    "teen_12_17",
    "adult_18_39",
    "adult_40_64",
    "senior_65_plus",
    "unspecified",
]
PriorTreatmentChip = Literal[
    "none",
    "otc_steroid_cream",
    "antifungal_cream",
    "antibiotic_ointment",
    "moisturizer_or_home_remedy",
    "oral_medication",
    "unsure",
]
ExposureChip = Literal[
    "new_soap_or_cosmetic",
    "plant_or_chemical",
    "frequent_handwashing_wet_work",
    "insect_exposure",
    "outdoor_heat_sweat",
    "recent_travel",
    "household_contact_similar",
]
OtherSitesChip = Literal[
    "elbows_knees_scalp",
    "finger_webs_or_folds",
    "nails_pitted_or_lifted",
    "none_other",
]
HistoryTrait = Literal[
    "atopy_eczema_allergies",
    "psoriasis_history",
    "unsure",
]
LateralityChip = Literal["unilateral", "bilateral", "unsure"]
AbcdeFlag = Literal[
    "asymmetry",
    "border_irregular",
    "color_variation",
    "diameter_over_6mm",
    "evolving",
]
SymptomChip = Literal[
    "itchy",
    "painful_or_tender",
    "dry_or_flaky",
    "warm_or_swollen",
    "oozing_or_crusting",
    "spreading_fast",
    "bleeding",
    "fever_or_unwell",
    "face_lip_swelling",
    "blistering",
    "no_symptoms",
]
FitzpatrickGroup = Literal["I-II", "III", "IV", "V", "VI", "unknown"]
PhotoMixBucket = Literal["clear", "messy_lighting_angle", "invalid_blurry"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ImageStats(StrictModel):
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    brightness_mean: float = Field(ge=0.0, le=255.0)
    contrast_std: float = Field(ge=0.0)
    sharpness_score: float = Field(ge=0.0)
    exif_stripped: bool = True
    encoded_bytes: int = Field(ge=1)


class ImageQuality(StrictModel):
    status: QualityStatus
    lighting: Literal["adequate", "too_dark", "overexposed", "uneven_glare"]
    focus: Literal["sharp", "slightly_soft", "blurry"]
    framing: Literal["good", "too_far", "too_close_or_cropped", "non_skin_or_obscured"]
    issues: list[str] = Field(default_factory=list, max_length=6)
    retake_tips: list[str] = Field(default_factory=list, max_length=4)
    metrics: ImageStats | None = None


class VisualFeatures(StrictModel):
    skin_area_visible: bool
    visible_body_region: Literal[
        "face",
        "scalp_or_neck",
        "chest_or_back",
        "arms_or_hands",
        "legs_or_feet",
        "skin_folds",
        "other",
        "unclear",
    ] = "unclear"
    morphology: str = Field(min_length=1, max_length=240)
    border: str = Field(min_length=1, max_length=180)
    color_relative_to_skin: str = Field(min_length=1, max_length=220)
    scaling_or_crust: str = Field(min_length=1, max_length=180)
    distribution: str = Field(min_length=1, max_length=180)
    visual_red_flag_cues: list[
        Literal[
            "active_bleeding",
            "purulent_oozing_crusting",
            "extensive_blistering",
            "marked_asymmetry_or_multi_tone",
            "rapid_necrosis_or_severe_swelling",
        ]
    ] = Field(default_factory=list)


class Step1Output(StrictModel):
    """Structured contract returned by Step 1 (Quality Gate + Objective Visual Extraction)."""

    image_quality: ImageQuality
    visual_features: VisualFeatures


class PossibleCondition(StrictModel):
    category_id: ConditionId
    display_label: str = Field(default="", max_length=180)
    confidence_tier: ConfidenceTier
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)
    rationale: str = Field(min_length=3, max_length=420)
    educational_summary: str = Field(default="", max_length=360)


class RedFlagDetected(StrictModel):
    flag_id: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=3, max_length=120)
    source: RedFlagSource
    action_note: str = Field(min_length=5, max_length=240)


class Step2Draft(StrictModel):
    """Structured contract requested from Step 2 VLM before deterministic safety enforcement."""

    possible_conditions: list[PossibleCondition] = Field(default_factory=list, max_length=3)
    urgency_level: UrgencyLevel
    questions_for_doctor: list[str] = Field(min_length=2, max_length=5)
    next_steps: list[str] = Field(min_length=1, max_length=4)


class UserContext(StrictModel):
    duration: DurationChip = "unsure"
    body_location: BodyLocationChip = "other"
    symptoms: list[SymptomChip] = Field(default_factory=list, max_length=8)
    spreading: bool = False
    is_new_or_changing_spot: bool = False
    high_risk_zone: bool = False
    age_band: AgeBand = "unspecified"
    prior_treatments: list[PriorTreatmentChip] = Field(default_factory=list, max_length=6)
    exposures: list[ExposureChip] = Field(default_factory=list, max_length=7)
    other_affected_sites: list[OtherSitesChip] = Field(default_factory=list, max_length=4)
    personal_or_family_history: list[HistoryTrait] = Field(default_factory=list, max_length=3)
    bumps_fade_within_24h: bool = False
    itch_worse_at_night: bool = False
    laterality: LateralityChip = "unsure"
    abcde_flags: list[AbcdeFlag] = Field(default_factory=list, max_length=5)
    free_text_note: str = Field(default="", max_length=280)
    consent_accepted: bool = True
    consent_version: str = Field(default="2026-12-v2", max_length=32)
    consent_timestamp_utc: str | None = Field(default=None, max_length=64)


class PipelineMeta(StrictModel):
    request_id: str
    pipeline_provider: Literal["mock", "openai_compatible", "anthropic", "hybrid"]
    model: str
    step1_model: str = ""
    step2_model: str = ""
    service_tier: str = "standard"
    escalated_to_primary: bool = False
    step2_received_image: bool = False
    escalation_reasons: list[str] = Field(default_factory=list)
    step1_latency_ms: int = Field(ge=0)
    step2_latency_ms: int = Field(ge=0)
    total_latency_ms: int = Field(ge=0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0.0)
    safety_overrides_applied: list[str] = Field(default_factory=list)
    schema_repaired: bool = False
    image_count: int = Field(default=1, ge=1, le=3)


class SkinTriageResult(StrictModel):
    """Final locked output schema returned to clients, benchmarks, and clinician review."""

    schema_version: Literal["1.0.0"] = "1.0.0"
    positioning_notice: str = POSITIONING_NOTICE
    image_quality: ImageQuality
    visual_features: VisualFeatures
    possible_conditions: list[PossibleCondition] = Field(default_factory=list, max_length=3)
    urgency_level: UrgencyLevel
    red_flags_detected: list[RedFlagDetected] = Field(default_factory=list)
    questions_for_doctor: list[str] = Field(default_factory=list, max_length=5)
    next_steps: list[str] = Field(default_factory=list, max_length=4)
    meta: PipelineMeta


class GoldenGroundTruth(StrictModel):
    expected_quality_status: QualityStatus
    should_reject_or_retake: bool
    expected_visual_features: list[str] = Field(min_length=1)
    expected_top_conditions: list[ConditionId] = Field(default_factory=list)
    expected_urgent_banner: bool = False
    expected_red_flag_ids: list[str] = Field(default_factory=list)
    reviewer_notes: str = ""


class GoldenSample(StrictModel):
    sample_id: str = Field(min_length=2, max_length=64)
    source_dataset: Literal["SCIN", "BCN20000", "DERM12345", "synthetic_smoke", "custom"]
    image_path: str = Field(min_length=1)
    mix_bucket: PhotoMixBucket
    fitzpatrick_group: FitzpatrickGroup = "unknown"
    context: UserContext = Field(default_factory=UserContext)
    ground_truth: GoldenGroundTruth
    superderm_label_hint: str | None = None


class GoldenManifest(StrictModel):
    manifest_version: Literal["1.0.0"] = "1.0.0"
    description: str
    samples: list[GoldenSample] = Field(min_length=1)
