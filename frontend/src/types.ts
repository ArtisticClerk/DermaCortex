export type QualityStatus = 'acceptable' | 'retake_recommended' | 'rejected';

export type UrgencyLevel =
  | 'self_care_observation'
  | 'routine_dermatologist'
  | 'prompt_dermatologist'
  | 'urgent_medical_care';

export type ConfidenceTier = 'low' | 'moderate';

export type DurationChip =
  | 'less_than_2_days'
  | '2_to_7_days'
  | '1_to_4_weeks'
  | 'over_1_month'
  | 'unsure';

export type BodyLocationChip =
  | 'face'
  | 'scalp_or_neck'
  | 'chest_or_back'
  | 'arms_or_hands'
  | 'legs_or_feet'
  | 'skin_folds'
  | 'eye_or_lip_area'
  | 'genital_or_groin_area'
  | 'palms_or_soles'
  | 'nails'
  | 'other';

export type SymptomChip =
  | 'itchy'
  | 'painful_or_tender'
  | 'dry_or_flaky'
  | 'warm_or_swollen'
  | 'oozing_or_crusting'
  | 'spreading_fast'
  | 'bleeding'
  | 'fever_or_unwell'
  | 'face_lip_swelling'
  | 'blistering'
  | 'no_symptoms';

export type AgeBand =
  | 'child_under_12'
  | 'teen_12_17'
  | 'adult_18_39'
  | 'adult_40_64'
  | 'senior_65_plus'
  | 'unspecified';

export type PriorTreatmentChip =
  | 'none'
  | 'otc_steroid_cream'
  | 'antifungal_cream'
  | 'antibiotic_ointment'
  | 'moisturizer_or_home_remedy'
  | 'oral_medication'
  | 'unsure';

export type ExposureChip =
  | 'new_soap_or_cosmetic'
  | 'plant_or_chemical'
  | 'frequent_handwashing_wet_work'
  | 'insect_exposure'
  | 'outdoor_heat_sweat'
  | 'recent_travel'
  | 'household_contact_similar';

export type OtherSitesChip =
  | 'elbows_knees_scalp'
  | 'finger_webs_or_folds'
  | 'nails_pitted_or_lifted'
  | 'none_other';

export type HistoryTrait = 'atopy_eczema_allergies' | 'psoriasis_history' | 'unsure';

export type LateralityChip = 'unilateral' | 'bilateral' | 'unsure';

export type AbcdeFlag =
  | 'asymmetry'
  | 'border_irregular'
  | 'color_variation'
  | 'diameter_over_6mm'
  | 'evolving';

export interface UserContext {
  duration: DurationChip;
  body_location: BodyLocationChip;
  symptoms: SymptomChip[];
  spreading: boolean;
  is_new_or_changing_spot: boolean;
  high_risk_zone: boolean;
  age_band: AgeBand;
  prior_treatments: PriorTreatmentChip[];
  exposures: ExposureChip[];
  other_affected_sites: OtherSitesChip[];
  personal_or_family_history: HistoryTrait[];
  bumps_fade_within_24h: boolean;
  itch_worse_at_night: boolean;
  laterality: LateralityChip;
  abcde_flags: AbcdeFlag[];
  free_text_note: string;
  consent_accepted: boolean;
  consent_version: string;
  consent_timestamp_utc?: string | null;
}

export interface ImageStats {
  width: number;
  height: number;
  brightness_mean: number;
  contrast_std: number;
  sharpness_score: number;
  exif_stripped: boolean;
  encoded_bytes: number;
}

export interface ImageQuality {
  status: QualityStatus;
  lighting: 'adequate' | 'too_dark' | 'overexposed' | 'uneven_glare';
  focus: 'sharp' | 'slightly_soft' | 'blurry';
  framing: 'good' | 'too_far' | 'too_close_or_cropped' | 'non_skin_or_obscured';
  issues: string[];
  retake_tips: string[];
  metrics: ImageStats | null;
}

export interface VisualFeatures {
  skin_area_visible: boolean;
  visible_body_region?: string;
  morphology: string;
  border: string;
  color_relative_to_skin: string;
  scaling_or_crust: string;
  distribution: string;
  visual_red_flag_cues: string[];
}

export interface PossibleCondition {
  category_id: string;
  display_label: string;
  confidence_tier: ConfidenceTier;
  confidence_score?: number | null;
  rationale: string;
  educational_summary: string;
}

export interface RedFlagDetected {
  flag_id: string;
  label: string;
  source: 'image' | 'user_context' | 'both';
  action_note: string;
}

export interface PipelineMeta {
  request_id: string;
  pipeline_provider: 'mock' | 'openai_compatible' | 'anthropic' | 'hybrid';
  model: string;
  step1_latency_ms: number;
  step2_latency_ms: number;
  total_latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  safety_overrides_applied: string[];
  schema_repaired: boolean;
  image_count?: number;
}

export interface SkinTriageResult {
  schema_version: string;
  positioning_notice: string;
  image_quality: ImageQuality;
  visual_features: VisualFeatures;
  possible_conditions: PossibleCondition[];
  urgency_level: UrgencyLevel;
  red_flags_detected: RedFlagDetected[];
  questions_for_doctor: string[];
  next_steps: string[];
  meta: PipelineMeta;
}

export const CONSENT_VERSION = '2026-12-v2';

export const DURATION_OPTIONS: { value: DurationChip; label: string }[] = [
  { value: 'less_than_2_days', label: 'Under 2 days' },
  { value: '2_to_7_days', label: '2–7 days' },
  { value: '1_to_4_weeks', label: '1–4 weeks' },
  { value: 'over_1_month', label: 'Over 1 month' },
  { value: 'unsure', label: 'Not sure' },
];

export const LOCATION_OPTIONS: {
  value: BodyLocationChip;
  label: string;
  highRisk?: boolean;
}[] = [
  { value: 'face', label: 'Face' },
  { value: 'scalp_or_neck', label: 'Scalp / neck' },
  { value: 'chest_or_back', label: 'Chest / back' },
  { value: 'arms_or_hands', label: 'Arms / hands' },
  { value: 'legs_or_feet', label: 'Legs / feet' },
  { value: 'skin_folds', label: 'Skin folds' },
  { value: 'eye_or_lip_area', label: 'Near eye / lip', highRisk: true },
  { value: 'genital_or_groin_area', label: 'Groin / intimate', highRisk: true },
  { value: 'palms_or_soles', label: 'Palms / soles', highRisk: true },
  { value: 'nails', label: 'Nails', highRisk: true },
  { value: 'other', label: 'Other area' },
];

export const SYMPTOM_OPTIONS: { value: SymptomChip; label: string; urgentHint?: boolean }[] = [
  { value: 'itchy', label: 'Itchy' },
  { value: 'dry_or_flaky', label: 'Dry or flaky' },
  { value: 'painful_or_tender', label: 'Painful or tender' },
  { value: 'oozing_or_crusting', label: 'Oozing or crusting' },
  { value: 'warm_or_swollen', label: 'Warm or swollen', urgentHint: true },
  { value: 'spreading_fast', label: 'Spreading fast', urgentHint: true },
  { value: 'bleeding', label: 'Bleeding', urgentHint: true },
  { value: 'fever_or_unwell', label: 'Fever / unwell', urgentHint: true },
  { value: 'face_lip_swelling', label: 'Face/lip swelling', urgentHint: true },
  { value: 'blistering', label: 'Blistering', urgentHint: true },
  { value: 'no_symptoms', label: 'No symptoms' },
];

export const AGE_BAND_OPTIONS: { value: AgeBand; label: string }[] = [
  { value: 'child_under_12', label: 'Under 12' },
  { value: 'teen_12_17', label: '12–17' },
  { value: 'adult_18_39', label: '18–39' },
  { value: 'adult_40_64', label: '40–64' },
  { value: 'senior_65_plus', label: '65+' },
  { value: 'unspecified', label: 'Prefer not to say' },
];

export const PRIOR_TREATMENT_OPTIONS: {
  value: PriorTreatmentChip;
  label: string;
  caution?: boolean;
}[] = [
  { value: 'none', label: 'Nothing yet' },
  { value: 'otc_steroid_cream', label: 'OTC steroid cream', caution: true },
  { value: 'antifungal_cream', label: 'Antifungal cream' },
  { value: 'antibiotic_ointment', label: 'Antibiotic cream' },
  { value: 'moisturizer_or_home_remedy', label: 'Moisturizer / home remedy' },
  { value: 'oral_medication', label: 'Oral medicine' },
  { value: 'unsure', label: 'Not sure' },
];

export const EXPOSURE_OPTIONS: { value: ExposureChip; label: string }[] = [
  { value: 'new_soap_or_cosmetic', label: 'New soap / cosmetic' },
  { value: 'plant_or_chemical', label: 'Plant / chemical' },
  { value: 'frequent_handwashing_wet_work', label: 'Frequent handwashing / wet work' },
  { value: 'insect_exposure', label: 'Insect bite exposure' },
  { value: 'outdoor_heat_sweat', label: 'Heavy heat / sweat' },
  { value: 'recent_travel', label: 'Recent travel' },
  { value: 'household_contact_similar', label: 'Similar rash at home' },
];

export const OTHER_SITES_OPTIONS: { value: OtherSitesChip; label: string }[] = [
  { value: 'elbows_knees_scalp', label: 'Elbows / knees / scalp' },
  { value: 'finger_webs_or_folds', label: 'Finger webs / skin folds' },
  { value: 'nails_pitted_or_lifted', label: 'Nail pitting / lifting' },
  { value: 'none_other', label: 'None elsewhere' },
];

export const HISTORY_TRAIT_OPTIONS: { value: HistoryTrait; label: string }[] = [
  { value: 'atopy_eczema_allergies', label: 'Eczema / asthma / allergies' },
  { value: 'psoriasis_history', label: 'Psoriasis (self or family)' },
  { value: 'unsure', label: 'Not sure' },
];

export const LATERALITY_OPTIONS: { value: LateralityChip; label: string }[] = [
  { value: 'unilateral', label: 'One side only' },
  { value: 'bilateral', label: 'Both sides' },
  { value: 'unsure', label: 'Not sure' },
];

export const ABCDE_OPTIONS: { value: AbcdeFlag; label: string; hint: string }[] = [
  { value: 'asymmetry', label: 'A — Asymmetric', hint: 'One half looks different' },
  { value: 'border_irregular', label: 'B — Irregular border', hint: 'Uneven, scalloped, or blurred edge' },
  { value: 'color_variation', label: 'C — Multiple colors', hint: 'Shades of brown, black, red, or gray' },
  { value: 'diameter_over_6mm', label: 'D — Larger than 6 mm', hint: 'Wider than a pencil eraser' },
  { value: 'evolving', label: 'E — Evolving', hint: 'Changing size, shape, or feel' },
];
