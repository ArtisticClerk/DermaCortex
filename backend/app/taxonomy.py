"""Locked taxonomy: 11 common categories + 3 urgent-check lesion patterns + 2 non-diagnostic buckets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ConditionId = Literal[
    "contact_dermatitis",
    "pityriasis_versicolor",
    "tinea_fungal_ringworm",
    "xerosis_dry_skin",
    "acne_vulgaris",
    "folliculitis",
    "urticaria_hives",
    "eczema_atopic_dermatitis",
    "insect_bite_papular_urticaria",
    "hyperpigmentation_melasma",
    "psoriasis",
    "bcc_like_lesion",
    "scc_like_lesion",
    "melanoma_like_lesion",
    "normal_skin",
    "other_unclear",
]


@dataclass(frozen=True, slots=True)
class ConditionCategory:
    category_id: ConditionId
    display_label: str
    educational_summary: str
    typical_visual_cues: str
    escalation_only: bool = False


TAXONOMY_ITEMS: tuple[ConditionCategory, ...] = (
    ConditionCategory(
        category_id="contact_dermatitis",
        display_label="Contact irritation or allergy-like rash",
        educational_summary=(
            "Can follow skin contact with soaps, detergents, fragrances, metals, or plants; "
            "tracking recent exposures helps a clinician pinpoint triggers."
        ),
        typical_visual_cues=(
            "localized patch, streak, or geometric sharp border matching an exposed skin area"
        ),
    ),
    ConditionCategory(
        category_id="pityriasis_versicolor",
        display_label="Light or dark fine-scaly patches",
        educational_summary=(
            "A common yeast-associated superficial pattern in humid weather that often causes "
            "patchy lightening or darkening on the chest, back, neck, or upper arms."
        ),
        typical_visual_cues=(
            "multiple flat light/brown macules with fine branny scale (unlike non-scaly "
            "chalk-white vitiligo)"
        ),
    ),
    ConditionCategory(
        category_id="tinea_fungal_ringworm",
        display_label="Fungal / ringworm-like circular patches",
        educational_summary=(
            "Superficial fungal patterns are very common in warm, humid climates and can resemble "
            "eczema; accurate diagnosis matters because steroid creams can worsen them."
        ),
        typical_visual_cues="ring-shaped or curved patch with scaly active edge and central clearing",
    ),
    ConditionCategory(
        category_id="xerosis_dry_skin",
        display_label="General dry, rough, or flaky skin",
        educational_summary=(
            "Dryness and fine cracking commonly worsen with harsh cleansers, low humidity, "
            "or hot showers; bland moisturizers support the skin barrier."
        ),
        typical_visual_cues="diffuse dullness, fine surface flaking, or faint superficial lines",
    ),
    ConditionCategory(
        category_id="acne_vulgaris",
        display_label="Acne / pimple-like bumps",
        educational_summary=(
            "Commonly linked to clogged pores and oil-gland inflammation; "
            "gentle cleansing and dermatologist guidance help avoid scarring or dark marks."
        ),
        typical_visual_cues=(
            "polymorphic mix of blackheads/whiteheads (comedones), papules, or pustules"
        ),
    ),
    ConditionCategory(
        category_id="folliculitis",
        display_label="Inflamed hair-follicle bumps",
        educational_summary=(
            "Small bumps centered around hair follicles are often triggered by sweat, friction, "
            "or shaving; spreading warmth, pus, or fever warrants prompt medical review."
        ),
        typical_visual_cues=(
            "monomorphic uniform small bumps or tiny pustules centered on hair follicles without comedones"
        ),
    ),
    ConditionCategory(
        category_id="urticaria_hives",
        display_label="Hives / transient raised welts",
        educational_summary=(
            "Raised, itchy welts that often shift location or fade within 24 hours; "
            "seek urgent care immediately if paired with lip/eye swelling or breathing trouble."
        ),
        typical_visual_cues=(
            "smooth transient raised wheals that shift or fade within 24 hours"
        ),
    ),
    ConditionCategory(
        category_id="eczema_atopic_dermatitis",
        display_label="Eczema-like dry, itchy patches",
        educational_summary=(
            "Often presents as dry, itchy, or thickened patches that may look darker, "
            "brownish, grayish, or purplish rather than bright red on medium-to-deep skin tones."
        ),
        typical_visual_cues=(
            "ill-defined dry patches, fine flaking, lichenification, painful linear fissures/cracks "
            "over knuckles or hand creases, fine yellowish-white scale, or subtle darkening"
        ),
    ),
    ConditionCategory(
        category_id="insect_bite_papular_urticaria",
        display_label="Bite-like or clustered itchy bumps",
        educational_summary=(
            "Discrete itchy bumps on exposed limbs often follow insect bites; "
            "avoiding scratching lowers the risk of secondary infection and lasting dark marks."
        ),
        typical_visual_cues=(
            "fixed isolated or grouped small raised bumps lasting days, occasionally with a central point"
        ),
    ),
    ConditionCategory(
        category_id="hyperpigmentation_melasma",
        display_label="Dark spots / uneven pigmentation",
        educational_summary=(
            "Excess pigment can follow prior irritation, sun exposure, or hormonal shifts; "
            "daily sun protection and clinician-guided evaluation are common starting points."
        ),
        typical_visual_cues=(
            "symmetric flat brownish or grayish sun-exposed patches with zero scaling "
            "(not a solitary evolving dark spot)"
        ),
    ),
    ConditionCategory(
        category_id="psoriasis",
        display_label="Psoriasis-like scaly plaques",
        educational_summary=(
            "Typically appears as thicker, well-bordered patches with noticeable scaling; "
            "a dermatologist can confirm the pattern and discuss safe long-term care."
        ),
        typical_visual_cues=(
            "well-demarcated raised plaques with thick silvery, gray, or white micaceous scale; "
            "may accompany nail pitting or oil-drop discoloration"
        ),
    ),
    ConditionCategory(
        category_id="bcc_like_lesion",
        display_label="Pearly or ulcerated spot (urgent check — BCC-like pattern)",
        educational_summary=(
            "Non-healing shiny, pearly, pigmented, or bleeding papules/nodules—especially on the "
            "head, neck, or sun-exposed areas—require prompt in-person dermatologist examination "
            "with dermoscopy."
        ),
        typical_visual_cues=(
            "pearly, translucent, or heavily pigmented dome-shaped papule/nodule with rolled "
            "border, central ulceration/depression, or fine surface vessels"
        ),
        escalation_only=True,
    ),
    ConditionCategory(
        category_id="scc_like_lesion",
        display_label="Crusted or non-healing growth (urgent check — SCC-like pattern)",
        educational_summary=(
            "Firm, scaly, wart-like, or ulcerated growths that bleed easily or do not heal—"
            "including sores in chronic scars, burns, or lower limbs on darker skin tones—"
            "require prompt in-person dermatologist evaluation."
        ),
        typical_visual_cues=(
            "firm, indurated, hyperkeratotic/scaly, verrucous, or crusted/ulcerated plaque or "
            "nodule, sometimes arising inside chronic scars or non-healing wounds"
        ),
        escalation_only=True,
    ),
    ConditionCategory(
        category_id="melanoma_like_lesion",
        display_label="Irregular dark or changing spot (urgent check — melanoma-like pattern)",
        educational_summary=(
            "Asymmetric, multi-shaded, or evolving dark spots—including dark streaks on palms, "
            "soles, or nail beds—cannot be ruled out by a photo and require prompt in-person "
            "dermatologist examination."
        ),
        typical_visual_cues=(
            "asymmetric patch/macule with irregular border, multiple colors (brown, black, gray, "
            "red, or blue-white), evolving change, or dark palm/sole/nail streak (Hutchinson sign)"
        ),
        escalation_only=True,
    ),
    ConditionCategory(
        category_id="normal_skin",
        display_label="No obvious visible skin concern",
        educational_summary=(
            "No distinct focal rash or lesion stands out in this photograph. "
            "If you feel ongoing symptoms or noticed a change over time, still consult a doctor."
        ),
        typical_visual_cues="even tone and texture without prominent focal lesions",
    ),
    ConditionCategory(
        category_id="other_unclear",
        display_label="Other / unclear visual pattern",
        educational_summary=(
            "The visible pattern does not fit neatly into the 11 common categories tracked by this "
            "educational tool. An in-person dermatologist exam provides a reliable evaluation."
        ),
        typical_visual_cues="out-of-scope, atypical, non-specific, mixed, or partially obscured pattern",
    ),
)

TAXONOMY_BY_ID: dict[ConditionId, ConditionCategory] = {
    item.category_id: item for item in TAXONOMY_ITEMS
}

ALLOWED_CONDITION_IDS: tuple[ConditionId, ...] = tuple(item.category_id for item in TAXONOMY_ITEMS)


def render_taxonomy_for_prompt() -> str:
    """Format the locked taxonomy concisely for the Step 2 VLM prompt."""
    lines = [
        f"- {item.category_id} ({item.display_label}): {item.typical_visual_cues}"
        for item in TAXONOMY_ITEMS
    ]
    return "\n".join(lines)
