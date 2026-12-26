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

## 2. Locked Target Condition Taxonomy (13 Buckets)

Eleven common general dermatology categories selected for strong visual tractability and India primary relevance, plus two mandatory non-diagnostic buckets (`normal_skin` and `other_unclear` — with anti-force-fitting prompt rules so atypical or unremarkable photos are never forced into common rashes):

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
| 12 | `normal_skin` | No obvious visible skin concern | Preferred #1 output when photo is clear and shows no focal abnormality |
| 13 | `other_unclear` | Other / unclear visual pattern | Preferred #1 output when pattern sits outside the 11 buckets (e.g., atypical, changing, or out-of-scope rashes) |

*Note:* `seborrheic_dermatitis` and `urgent_evaluation_lesion` were removed from the classification buckets after the 230-case SCIN evaluation. **Hard-coded deterministic red-flag escalation rules remain fully active**—irregular/changing spots, bleeding, fever, spreading warmth/swelling, or painful blistering still force the `prompt_dermatologist` or `urgent_medical_care` banner regardless of the category cards.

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
