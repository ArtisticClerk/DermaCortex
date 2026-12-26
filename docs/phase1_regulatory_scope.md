# Phase 1: Scope, Taxonomy & Regulatory Framing

> [!IMPORTANT]
> This document defines engineering guardrails for the POC, not formal legal advice. Obtain qualified Indian regulatory counsel (CDSCO MDR 2017 / SaMD classification) and DPDP Act privacy review before any public clinical launch or commercial claim.

## 1. Safe Intended-Use Positioning (CDSCO / MDR Awareness)

Under India's Medical Device Rules, 2017 (and Software as a Medical Device guidance), classification is driven primarily by **intended use and claims**, not solely by model architecture.

- **Allowed framing:** *"Visual skin observations and educational considerations to help you prepare questions for a dermatologist."*
- **Disallowed framing:** Medical diagnosis, severity grading for treatment selection, prescription/OTC dosage recommendations, benign/malignant lesion clearance, or replacing clinician evaluation.

### Mandatory Output Guardrail Text

Every structured response includes:

> "This tool provides automated visual skin observations and general educational considerations only. It is not a medical diagnosis, does not rule out serious conditions, and does not recommend medications. Consult a qualified dermatologist or doctor—and seek urgent care if you have red-flag symptoms."

## 2. Locked Target Condition Taxonomy (16 Buckets)

Eleven common general dermatology categories, **three urgent-check suspicious lesion patterns** (`escalation_only=True`, deterministic `prompt_dermatologist` urgency floor), plus two mandatory non-diagnostic buckets (`normal_skin` and `other_unclear` — with anti-force-fitting prompt rules so atypical or unremarkable photos are never forced into common rashes):

| # | `category_id` | Consumer-Friendly Label | Notes |
| --- | --- | --- | --- |
| 1 | `contact_dermatitis` | Contact irritation or allergy-like rash | Localized pattern aligned with exposure area |
| 2 | `pityriasis_versicolor` | Light or dark fine-scaly patches | Often trunk/neck/shoulders; fine scale |
| 3 | `tinea_fungal_ringworm` | Fungal / ringworm-like circular patches | Annular scaly border with variable central clearing |
| 4 | `xerosis_dry_skin` | General dry, rough, or flaky skin | Fine scaling/cracking without clear focal plaques |
| 5 | `acne_vulgaris` | Acne / pimple-like bumps | Comedones, papules, pustules |
| 6 | `folliculitis` | Inflamed hair-follicle bumps | Small bumps centered around hair follicles |
| 7 | `urticaria_hives` | Hives / transient raised welts | Variable wheals; often transient and itchy |
| 8 | `eczema_atopic_dermatitis` | Eczema-like dry, itchy patches | Flexural or dry irritated patches; note hyperpigmented appearance on Fitzpatrick IV–VI |
| 9 | `insect_bite_papular_urticaria` | Bite-like or clustered itchy bumps | Often discrete raised bumps on exposed sites |
| 10 | `hyperpigmentation_melasma` | Dark spots / uneven pigmentation | Post-inflammatory darkening or symmetric patches |
| 11 | `psoriasis` | Psoriasis-like scaly plaques | Well-demarcated plaques; erythema may appear violaceous/brown on darker skin |
| 12 | `bcc_like_lesion` | Pearly or ulcerated spot (urgent check — BCC-like pattern) | `escalation_only` — often pigmented on FST IV–VI; forces ≥ `prompt_dermatologist` |
| 13 | `scc_like_lesion` | Crusted or non-healing growth (urgent check — SCC-like pattern) | `escalation_only` — may arise in chronic scars/burns on FST IV–VI; forces ≥ `prompt_dermatologist` |
| 14 | `melanoma_like_lesion` | Irregular dark or changing spot (urgent check — melanoma-like pattern) | `escalation_only` — often acral/subungual (palm/sole/nail) on FST IV–VI; forces ≥ `prompt_dermatologist` |
| 15 | `normal_skin` | No obvious visible skin concern | Preferred #1 output when photo is clear and shows no focal abnormality |
| 16 | `other_unclear` | Other / unclear visual pattern | Preferred #1 output when pattern sits outside the 11 common + 3 urgent-check buckets |

> [!WARNING]
> **CDSCO MDR 2017 / SaMD Classification Risk:** Explicitly adding BCC-like, SCC-like, and melanoma-like categories increases regulatory scrutiny in India (potentially shifting intended use toward **Class B/C Software as a Medical Device** if positioned for screening or cancer detection). Keep public claims strictly framed as non-diagnostic urgent-check flags directing dermatologist/biopsy evaluation, **never** benign reassurance or diagnostic confirmation, and obtain formal CDSCO/legal review before any public launch.
>
> **Known Dataset Skew (Empirical):** In open-access biopsy-proven clinical photos in ISIC Archive v2, Fitzpatrick IV–VI representation is severely skewed (`25/848` tagged BCC, `5/193` tagged SCC, `4/60` tagged melanoma), and SCIN contains almost no FST IV–VI biopsy-confirmed skin cancers. Local clinical validation across Indian skin tones (especially acral/subungual melanoma, pigmented BCC, and scar-associated SCC) is mandatory before clinical claims.

*Note:* `seborrheic_dermatitis` and `urgent_evaluation_lesion` remain removed from the classification buckets. **Hard-coded deterministic red-flag escalation rules remain fully active**—plus `filter_conditions_by_confidence_gap(...)` never hides an `escalation_only` bucket scoring `>= 0.20` even when behind the lead pattern.

## 3. Hard-Coded Red-Flag Rules (Never Left Solely to LLM Judgment)

Deterministic backend checks run in `backend/app/safety.py` across both **Step 1 visual flags** and **Step 2 user-reported symptom chips**:

- Active bleeding or open raw ulceration
- Rapidly spreading redness/darkening, warmth, or swelling
- Systemic fever, chills, or feeling unwell alongside a skin rash
- Facial, lip, eyelid, tongue, or throat swelling (or breathing difficulty)
- Severe pain or sudden widespread blistering / skin peeling
- Unusual, asymmetric, multi-colored, or changing pigmented spot (forces at least `prompt_dermatologist`, never labeled benign)

## 4. Prohibited Phrases Guardrail

The sanitizer in `backend/app/safety.py` checks model-generated free text for prohibited phrases such as:
- Diagnostic certainty (`you have`, `diagnosed with`, `this is definitely`, `confirmed`)
- Prescription advice (`prescribe`, `apply steroid`, `betamethasone`, `clobetasol`, `ketoconazole cream`, `take antibiotics`, `mg daily`)
- Unsafe clearance (`benign`, `harmless mole`, `definitely not cancer`, `safe to ignore`, `no need to see a doctor`)

Detected violations are logged and sanitized to safe educational phrasing before returning JSON to the client.

## 5. DPDP Privacy-by-Design Defaults

- **Consent first:** Explicit consent switch required on Screen 1 before camera/upload submission.
- **Data minimization:** No accounts, names, phone numbers, email addresses, or GPS coordinates collected.
- **No persistence:** Images are stripped of EXIF metadata (camera, timestamp, GPS) client-side and server-side, processed exclusively in memory, and discarded immediately after inference.
- **No raw-image logging:** Server logs contain only ephemeral `request_id`, latency, quality status, and error category — never image bytes, base64 strings, or user notes.
- **No-store headers:** API responses carry `Cache-Control: no-store`.
