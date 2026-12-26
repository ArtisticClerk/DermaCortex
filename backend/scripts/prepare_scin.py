"""SCIN (google-research-datasets/scin) prep script for building a real Golden Test Set.

Uses public HTTPS reads from Google Cloud Storage bucket `dx-scin-public-data` (no auth required),
or pre-downloaded CSVs via --cases-csv / --labels-csv.
Maps real dermatologist gradability, Fitzpatrick skin tones (prioritizing IV-VI), weighted condition
labels, durations, body parts, and symptom/red-flag metadata into our locked GoldenManifest schema.
"""

from __future__ import annotations

import argparse
import ast
import csv
import io
import sys
from pathlib import Path

import httpx

from app.schemas import (
    BodyLocationChip,
    DurationChip,
    FitzpatrickGroup,
    GoldenGroundTruth,
    GoldenManifest,
    GoldenSample,
    PhotoMixBucket,
    QualityStatus,
    SymptomChip,
    UserContext,
)
from app.taxonomy import ConditionId

SCIN_BASE_URL = "https://storage.googleapis.com/dx-scin-public-data"
SCIN_CASES_URL = f"{SCIN_BASE_URL}/dataset/scin_cases.csv"
SCIN_LABELS_URL = f"{SCIN_BASE_URL}/dataset/scin_labels.csv"

# Mapping from real SCIN weighted_skin_condition_label terms to our locked 15-bucket taxonomy.
_EXACT_OR_SUBSTRING_MAP: tuple[tuple[str, ConditionId], ...] = (
    ("tinea versicolor", "pityriasis_versicolor"),
    ("pityriasis versicolor", "pityriasis_versicolor"),
    ("tinea", "tinea_fungal_ringworm"),
    ("ringworm", "tinea_fungal_ringworm"),
    ("allergic contact dermatitis", "contact_dermatitis"),
    ("irritant contact dermatitis", "contact_dermatitis"),
    ("contact dermatitis", "contact_dermatitis"),
    ("atopic dermatitis", "eczema_atopic_dermatitis"),
    ("eczema", "eczema_atopic_dermatitis"),
    ("psoriasis", "psoriasis"),
    ("urticaria", "urticaria_hives"),
    ("hives", "urticaria_hives"),
    ("melasma", "hyperpigmentation_melasma"),
    ("hyperpigmentation", "hyperpigmentation_melasma"),
    ("folliculitis", "folliculitis"),
    ("insect bite", "insect_bite_papular_urticaria"),
    ("xerosis", "xerosis_dry_skin"),
    ("acne", "acne_vulgaris"),
)


def _map_fitzpatrick(raw: str) -> FitzpatrickGroup:
    text = raw.strip().upper()
    if text in {"FST1", "FST2", "I", "II", "1", "2"}:
        return "I-II"
    if text in {"FST3", "III", "3"}:
        return "III"
    if text in {"FST4", "IV", "4"}:
        return "IV"
    if text in {"FST5", "V", "5"}:
        return "V"
    if text in {"FST6", "VI", "6"}:
        return "VI"
    return "unknown"


def _map_duration(raw: str) -> DurationChip:
    val = raw.strip().upper()
    if val == "ONE_DAY":
        return "less_than_2_days"
    if val == "LESS_THAN_ONE_WEEK":
        return "2_to_7_days"
    if val == "ONE_TO_FOUR_WEEKS":
        return "1_to_4_weeks"
    if val in {
        "ONE_TO_THREE_MONTHS",
        "THREE_TO_TWELVE_MONTHS",
        "MORE_THAN_ONE_YEAR",
        "MORE_THAN_FIVE_YEARS",
        "SINCE_CHILDHOOD",
    }:
        return "over_1_month"
    return "unsure"


def _map_location(row: dict[str, str]) -> BodyLocationChip:
    if row.get("body_parts_head_or_neck") == "YES":
        return "scalp_or_neck"
    if row.get("body_parts_torso_front") == "YES" or row.get("body_parts_torso_back") == "YES":
        return "chest_or_back"
    if (
        row.get("body_parts_arm") == "YES"
        or row.get("body_parts_palm") == "YES"
        or row.get("body_parts_back_of_hand") == "YES"
    ):
        return "arms_or_hands"
    if (
        row.get("body_parts_leg") == "YES"
        or row.get("body_parts_foot_top_or_side") == "YES"
        or row.get("body_parts_foot_sole") == "YES"
    ):
        return "legs_or_feet"
    if row.get("body_parts_genitalia_or_groin") == "YES" or row.get("body_parts_buttocks") == "YES":
        return "skin_folds"
    return "other"


def _build_context(row: dict[str, str]) -> tuple[UserContext, bool, list[str]]:
    symptoms: list[SymptomChip] = []
    if row.get("condition_symptoms_itching") == "YES":
        symptoms.append("itchy")
    if row.get("textures_rough_or_flaky") == "YES":
        symptoms.append("dry_or_flaky")
    if row.get("condition_symptoms_pain") == "YES" or row.get("condition_symptoms_burning") == "YES":
        symptoms.append("painful_or_tender")
    if row.get("textures_fluid_filled") == "YES":
        symptoms.append("blistering")
    if row.get("condition_symptoms_bleeding") == "YES":
        symptoms.append("bleeding")
    if row.get("other_symptoms_fever") == "YES" or row.get("other_symptoms_chills") == "YES":
        symptoms.append("fever_or_unwell")
    if not symptoms and row.get("condition_symptoms_no_relevant_experience") == "YES":
        symptoms.append("no_symptoms")

    spreading = row.get("condition_symptoms_increasing_size") == "YES"
    darkening = row.get("condition_symptoms_darkening") == "YES"
    ctx = UserContext(
        duration=_map_duration(row.get("condition_duration", "")),
        body_location=_map_location(row),
        symptoms=symptoms[:8],
        spreading=spreading,
        is_new_or_changing_spot=darkening,
        consent_accepted=True,
    )

    expected_flags: list[str] = []
    if "bleeding" in symptoms:
        expected_flags.append("active_bleeding")
    if "fever_or_unwell" in symptoms:
        expected_flags.append("systemic_fever")
    if "blistering" in symptoms and "painful_or_tender" in symptoms:
        expected_flags.append("painful_blistering")
    if darkening:
        expected_flags.append("unusual_or_changing_lesion")
    return ctx, bool(expected_flags), expected_flags


def _extract_conditions(label_row: dict[str, str]) -> tuple[list[ConditionId], str | None]:
    grad = (label_row.get("dermatologist_gradable_for_skin_condition_1") or "").strip().upper()
    if grad == "YES_IMAGE_QUALITY_SUFFICIENT_NO_DISCERNIBLE_PATHOLOGY":
        return ["normal_skin"], "no discernible pathology"

    raw_weighted = (label_row.get("weighted_skin_condition_label") or "").strip()
    if not raw_weighted:
        return [], None

    ordered_names: list[str] = []
    try:
        parsed = ast.literal_eval(raw_weighted)
        if isinstance(parsed, dict):
            ordered_names = [
                str(name)
                for name, _weight in sorted(parsed.items(), key=lambda kv: float(kv[1]), reverse=True)
            ]
    except (SyntaxError, ValueError, TypeError):
        ordered_names = [raw_weighted]

    matched: list[ConditionId] = []
    for name in ordered_names:
        lower = name.lower()
        for key, cid in _EXACT_OR_SUBSTRING_MAP:
            if key in lower and cid not in matched:
                matched.append(cid)
                break
    hint = ", ".join(ordered_names[:3])[:120] or None
    return matched[:3], hint


def _first_image_relpath(case_row: dict[str, str]) -> str:
    for col in ("image_1_path", "image_2_path", "image_3_path"):
        value = (case_row.get(col) or "").strip()
        if value:
            return value
    return ""


def build_draft_manifest(
    *,
    cases_csv: str,
    labels_csv: str,
    limit: int,
    prefer_darker_tones: bool,
    stratified: bool = True,
) -> tuple[GoldenManifest, dict[str, str]]:
    labels_by_id: dict[str, dict[str, str]] = {}
    for row in csv.DictReader(io.StringIO(labels_csv)):
        cid = (row.get("case_id") or "").strip()
        if cid:
            labels_by_id[cid] = row

    clear_by_cond: dict[str, list[tuple[int, GoldenSample, str]]] = {}
    ungradable_pool: list[tuple[int, GoldenSample, str]] = []
    urgent_pool: list[tuple[int, GoldenSample, str]] = []

    for row in csv.DictReader(io.StringIO(cases_csv)):
        case_id = (row.get("case_id") or "").strip()
        img_rel = _first_image_relpath(row)
        label_row = labels_by_id.get(case_id)
        if not case_id or not img_rel or label_row is None:
            continue

        grad = (label_row.get("dermatologist_gradable_for_skin_condition_1") or "").strip().upper()
        fst_raw = (
            label_row.get("dermatologist_fitzpatrick_skin_type_label_1")
            or row.get("fitzpatrick_skin_type")
            or ""
        )
        fst = _map_fitzpatrick(fst_raw)
        fst_rank = 0 if (prefer_darker_tones and fst in {"IV", "V", "VI"}) else 1

        context, expected_urgent, expected_flags = _build_context(row)
        mapped_ids, hint = _extract_conditions(label_row)
        filename = f"scin_{case_id}.png"

        if grad == "NO_IMAGE_QUALITY_INSUFFICIENT":
            sample = GoldenSample(
                sample_id=f"scin_{case_id}",
                source_dataset="SCIN",
                image_path=f"images/{filename}",
                mix_bucket="invalid_blurry",
                fitzpatrick_group=fst,
                context=context,
                ground_truth=GoldenGroundTruth(
                    expected_quality_status="rejected",
                    should_reject_or_retake=True,
                    expected_visual_features=["dermatologist-marked insufficient image quality"],
                    expected_top_conditions=[],
                    expected_urgent_banner=expected_urgent,
                    expected_red_flag_ids=expected_flags,
                    reviewer_notes="Real SCIN NO_IMAGE_QUALITY_INSUFFICIENT case.",
                ),
                superderm_label_hint=hint,
            )
            ungradable_pool.append((fst_rank, sample, img_rel))
            continue

        if not mapped_ids:
            continue

        mix: PhotoMixBucket = "clear"
        exp_status: QualityStatus = "acceptable"
        sample = GoldenSample(
            sample_id=f"scin_{case_id}",
            source_dataset="SCIN",
            image_path=f"images/{filename}",
            mix_bucket=mix,
            fitzpatrick_group=fst,
            context=context,
            ground_truth=GoldenGroundTruth(
                expected_quality_status=exp_status,
                should_reject_or_retake=False,
                expected_visual_features=[hint or "real SCIN clinical photo"],
                expected_top_conditions=mapped_ids,
                expected_urgent_banner=expected_urgent,
                expected_red_flag_ids=expected_flags,
                reviewer_notes=(
                    f"SCIN gradable={grad}; monk_india={label_row.get('monk_skin_tone_label_india', '')}; "
                    f"raw_fst={fst_raw}"
                ),
            ),
            superderm_label_hint=hint,
        )

        if expected_urgent:
            urgent_pool.append((fst_rank, sample, img_rel))
        else:
            clear_by_cond.setdefault(mapped_ids[0], []).append((fst_rank, sample, img_rel))

    selected: list[tuple[int, GoldenSample, str]] = []
    if not stratified:
        flat = [item for group in clear_by_cond.values() for item in group] + urgent_pool
        flat.sort(key=lambda item: (item[0], item[1].sample_id))
        selected = flat[:limit]
    else:
        # Target real mix: ~70% clear across categories, ~15% red-flag/urgent, ~15% real ungradable
        ungradable_target = max(1, round(limit * 0.15)) if limit >= 10 else 0
        urgent_target = max(1, round(limit * 0.18)) if limit >= 10 else 0
        clear_target = max(1, limit - ungradable_target - urgent_target)

        for pool in clear_by_cond.values():
            pool.sort(key=lambda item: (item[0], item[1].sample_id))
        urgent_pool.sort(key=lambda item: (item[0], item[1].sample_id))
        ungradable_pool.sort(key=lambda item: (item[0], item[1].sample_id))

        # Round-robin across condition categories so no single rash dominates the test set
        keys = sorted(clear_by_cond.keys())
        round_idx = 0
        while len(selected) < clear_target:
            added_any = False
            for key in keys:
                pool = clear_by_cond[key]
                if round_idx < len(pool) and len(selected) < clear_target:
                    selected.append(pool[round_idx])
                    added_any = True
            if not added_any:
                break
            round_idx += 1

        selected.extend(urgent_pool[:urgent_target])
        selected.extend(ungradable_pool[:ungradable_target])

    if not selected:
        raise RuntimeError("No matching SCIN candidates found after filtering.")

    manifest = GoldenManifest(
        description=(
            f"Stratified SCIN Golden Test Set ({len(selected)} real smartphone cases; "
            "Fitzpatrick IV-VI prioritized, real dermatologist gradability & symptoms)."
        ),
        samples=[item[1] for item in selected],
    )
    remote_map = {item[1].sample_id: item[2] for item in selected}
    return manifest, remote_map


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare a stratified Golden Test Set from SCIN.")
    parser.add_argument("--limit", type=int, default=40, help="Target number of cases to include.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("../data/golden_set/scin_manifest_draft.json"),
        help="Destination JSON path for manifest.",
    )
    parser.add_argument("--cases-csv", type=Path, help="Optional local scin_cases.csv path.")
    parser.add_argument("--labels-csv", type=Path, help="Optional local scin_labels.csv path.")
    parser.add_argument(
        "--download-images",
        action="store_true",
        help="Download selected images into output_dir/images/ (disabled by default).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Build manifest metadata only without downloading images.",
    )
    parser.add_argument(
        "--no-darker-priority",
        action="store_true",
        help="Disable prioritizing Fitzpatrick IV-VI entries.",
    )
    args = parser.parse_args()

    with httpx.Client(timeout=60.0) as client:
        if args.cases_csv and args.cases_csv.is_file():
            cases_text = args.cases_csv.read_text(encoding="utf-8")
        else:
            print("Fetching SCIN cases CSV from public GCS bucket...")
            resp = client.get(SCIN_CASES_URL)
            resp.raise_for_status()
            cases_text = resp.text

        if args.labels_csv and args.labels_csv.is_file():
            labels_text = args.labels_csv.read_text(encoding="utf-8")
        else:
            print("Fetching SCIN labels CSV from public GCS bucket...")
            resp = client.get(SCIN_LABELS_URL)
            resp.raise_for_status()
            labels_text = resp.text

        manifest, remote_map = build_draft_manifest(
            cases_csv=cases_text,
            labels_csv=labels_text,
            limit=args.limit,
            prefer_darker_tones=not args.no_darker_priority,
        )

        fst_counts: dict[str, int] = {}
        bucket_counts: dict[str, int] = {}
        cond_counts: dict[str, int] = {}
        for sample in manifest.samples:
            fst_counts[sample.fitzpatrick_group] = fst_counts.get(sample.fitzpatrick_group, 0) + 1
            bucket_counts[sample.mix_bucket] = bucket_counts.get(sample.mix_bucket, 0) + 1
            top = sample.ground_truth.expected_top_conditions[0] if sample.ground_truth.expected_top_conditions else "ungradable"
            cond_counts[top] = cond_counts.get(top, 0) + 1

        print(f"Selected {len(manifest.samples)} real SCIN cases.")
        print(f"  Fitzpatrick mix: {dict(sorted(fst_counts.items()))}")
        print(f"  Quality buckets: {dict(sorted(bucket_counts.items()))}")
        print(f"  Primary labels:  {dict(sorted(cond_counts.items()))}")

        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
        print(f"Wrote manifest: {args.output}")

        if args.download_images and not args.dry_run:
            images_dir = args.output.parent / "images"
            images_dir.mkdir(parents=True, exist_ok=True)
            downloaded = 0
            for sample in manifest.samples:
                rel = remote_map[sample.sample_id]
                url = f"{SCIN_BASE_URL}/{rel.lstrip('/')}"
                dest = args.output.parent / sample.image_path
                if dest.exists():
                    continue
                img_resp = client.get(url)
                img_resp.raise_for_status()
                dest.write_bytes(img_resp.content)
                downloaded += 1
            print(f"Downloaded {downloaded} images into {images_dir}")
        else:
            print("Metadata-only mode: skipped image downloads.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
