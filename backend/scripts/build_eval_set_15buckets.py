"""Build a reproducible, stratified 250-case SCIN benchmark covering all 15 taxonomy buckets + ungradable.

Zero VLM calls. Downloads real anonymized smartphone photos from public `dx-scin-public-data` GCS bucket,
validates decode/EXIF-strip/resize stats via `sanitize_and_prepare_image`, stratifies Fitzpatrick IV-VI
alongside I-III for equity measurement, and writes `eval_250_all15_manifest.json` (gitignored).
"""

from __future__ import annotations

import argparse
import ast
import collections
import concurrent.futures
import csv
import statistics
import sys
from pathlib import Path

import httpx

from app.image_utils import ImageValidationError, sanitize_and_prepare_image
from app.schemas import (
    GoldenGroundTruth,
    GoldenManifest,
    GoldenSample,
    PhotoMixBucket,
    QualityStatus,
)
from app.taxonomy import ALLOWED_CONDITION_IDS, ConditionId
from scripts.prepare_scin import (
    SCIN_BASE_URL,
    _build_context,
    _first_image_relpath,
    _map_fitzpatrick,
)

LABEL_RULES: tuple[tuple[str, ConditionId], ...] = (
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
    ("post-inflammatory hyperpigmentation", "hyperpigmentation_melasma"),
    ("melasma", "hyperpigmentation_melasma"),
    ("hyperpigmentation", "hyperpigmentation_melasma"),
    ("folliculitis", "folliculitis"),
    ("insect bite", "insect_bite_papular_urticaria"),
    ("asteatotic", "xerosis_dry_skin"),
    ("xerosis", "xerosis_dry_skin"),
    ("dry skin", "xerosis_dry_skin"),
    ("acne", "acne_vulgaris"),
)

SCARCE_BUCKETS = {
    "hyperpigmentation_melasma",
    "xerosis_dry_skin",
}


def _parse_weighted(raw: str) -> dict[str, float]:
    if not raw.strip():
        return {}
    try:
        parsed = ast.literal_eval(raw)
        if isinstance(parsed, dict):
            return {str(k): float(v) for k, v in parsed.items()}
    except (SyntaxError, ValueError, TypeError):
        return {}
    return {}


def _match_condition(name: str) -> ConditionId | None:
    lower = name.lower()
    for kw, cid in LABEL_RULES:
        if kw in lower:
            return cid
    return None


def _select_stratified(
    candidates: list[tuple[tuple[object, ...], dict[str, object]]],
    target_n: int,
    *,
    target_darker_ratio: float = 0.65,
) -> list[dict[str, object]]:
    """Prioritize quality/consensus while targeting ~65% FST IV-VI and ~35% FST I-III."""
    darker = [x for x in candidates if x[1]["fitzpatrick_group"] in {"IV", "V", "VI"}]
    lighter = [x for x in candidates if x[1]["fitzpatrick_group"] in {"I-II", "III"}]
    unknown = [x for x in candidates if x[1]["fitzpatrick_group"] == "unknown"]
    darker.sort(key=lambda x: x[0])
    lighter.sort(key=lambda x: x[0])
    unknown.sort(key=lambda x: x[0])

    # Keep FST VI at the front of darker pool so deep skin tones are always represented
    darker_vi = [x for x in darker if x[1]["fitzpatrick_group"] == "VI"]
    darker_ivv = [x for x in darker if x[1]["fitzpatrick_group"] != "VI"]
    darker_ordered = darker_vi + darker_ivv

    want_dark = round(target_n * target_darker_ratio)
    picked = darker_ordered[:want_dark]
    remaining = target_n - len(picked)
    picked.extend(lighter[:remaining])
    if len(picked) < target_n:
        used = {x[1]["case_id"] for x in picked}
        leftovers = [x for x in (darker_ordered + lighter + unknown) if x[1]["case_id"] not in used]
        picked.extend(leftovers[: target_n - len(picked)])
    return [x[1] for x in picked[:target_n]]


def main() -> int:
    parser = argparse.ArgumentParser(description="Build stratified 250-case SCIN 15-bucket eval set.")
    parser.add_argument("--cases-csv", type=Path, default=Path("../data/golden_set/scin_raw/scin_cases.csv"))
    parser.add_argument("--labels-csv", type=Path, default=Path("../data/golden_set/scin_raw/scin_labels.csv"))
    parser.add_argument("--per-bucket", type=int, default=15)
    parser.add_argument("--ungradable-count", type=int, default=25)
    parser.add_argument("--out-dir", type=Path, default=Path("../data/golden_set/eval_250_all15"))
    parser.add_argument("--manifest-out", type=Path, default=Path("../data/golden_set/eval_250_all15_manifest.json"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    labels_by_id: dict[str, dict[str, str]] = {}
    with args.labels_csv.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            labels_by_id[row["case_id"]] = row

    pools: dict[str, list[tuple[tuple[object, ...], dict[str, object]]]] = collections.defaultdict(list)

    with args.cases_csv.open(newline="", encoding="utf-8") as f:
        for c in csv.DictReader(f):
            cid_raw = (c.get("case_id") or "").strip()
            img_rel = _first_image_relpath(c)
            label_row = labels_by_id.get(cid_raw)
            if not cid_raw or not img_rel or label_row is None:
                continue

            grad = (label_row.get("dermatologist_gradable_for_skin_condition_1") or "").strip().upper()
            fst_raw = (
                label_row.get("dermatologist_fitzpatrick_skin_type_label_1")
                or c.get("fitzpatrick_skin_type")
                or ""
            ).strip()
            fst = _map_fitzpatrick(fst_raw)
            ctx, exp_urg, exp_flags = _build_context(c)
            w = _parse_weighted(label_row.get("weighted_skin_condition_label") or "")
            raw_conf = (label_row.get("dermatologist_skin_condition_confidence") or "").strip()
            top_conf = 0
            try:
                confs = ast.literal_eval(raw_conf) if raw_conf else []
                if isinstance(confs, list) and confs:
                    top_conf = max(int(x) for x in confs)
            except (SyntaxError, ValueError, TypeError):
                top_conf = 0

            # Gradable-by-other-raters penalty (0 = clean across all graders, 1 = mixed)
            mixed_grad = int(
                any(
                    label_row.get(f"dermatologist_gradable_for_skin_condition_{i}") == "NO_IMAGE_QUALITY_INSUFFICIENT"
                    for i in (2, 3)
                )
            )
            shot = (c.get("image_1_shot_type") or "").strip()
            close_prio = 0 if shot == "CLOSE_UP" else (1 if shot == "AT_AN_ANGLE" else 2)

            if grad == "NO_IMAGE_QUALITY_INSUFFICIENT":
                all_ungrad = sum(
                    1
                    for i in (1, 2, 3)
                    if label_row.get(f"dermatologist_gradable_for_skin_condition_{i}") == "NO_IMAGE_QUALITY_INSUFFICIENT"
                )
                pools["__UNGRADABLE__"].append(
                    (
                        (-all_ungrad, cid_raw),
                        {
                            "case_id": cid_raw,
                            "bucket": "__UNGRADABLE__",
                            "expected_conditions": [],
                            "top_label": "dermatologist-marked ungradable",
                            "top_weight": 0.0,
                            "top_conf": top_conf,
                            "fst": fst,
                            "fitzpatrick_group": fst,
                            "raw_fst": fst_raw,
                            "monk_india": label_row.get("monk_skin_tone_label_india", ""),
                            "shot": shot,
                            "grad": grad,
                            "image_rel": img_rel,
                            "context": ctx,
                            "expected_urgent": exp_urg,
                            "expected_flags": exp_flags,
                            "mix_bucket": "invalid_blurry",
                            "exp_quality": "rejected",
                            "should_reject": True,
                        },
                    )
                )
                continue

            if grad == "YES_IMAGE_QUALITY_SUFFICIENT_NO_DISCERNIBLE_PATHOLOGY":
                pools["normal_skin"].append(
                    (
                        (mixed_grad, close_prio, cid_raw),
                        {
                            "case_id": cid_raw,
                            "bucket": "normal_skin",
                            "expected_conditions": ["normal_skin"],
                            "top_label": "no discernible pathology",
                            "top_weight": 1.0,
                            "top_conf": 5,
                            "fst": fst,
                            "fitzpatrick_group": fst,
                            "raw_fst": fst_raw,
                            "monk_india": label_row.get("monk_skin_tone_label_india", ""),
                            "shot": shot,
                            "grad": grad,
                            "image_rel": img_rel,
                            "context": ctx,
                            "expected_urgent": exp_urg,
                            "expected_flags": exp_flags,
                            "mix_bucket": "clear",
                            "exp_quality": "acceptable",
                            "should_reject": False,
                        },
                    )
                )
                continue

            if grad != "DEFAULT_YES_IMAGE_QUALITY_SUFFICIENT" or not w:
                continue

            ordered = sorted(w.items(), key=lambda kv: kv[1], reverse=True)
            top_name, top_wt = ordered[0]
            top_cid = _match_condition(top_name)

            # Collect all taxonomy hits present at >= 0.25 for secondary evaluation / scarce buckets
            all_hits: list[ConditionId] = []
            for label_name, wt in ordered:
                if wt < 0.25:
                    continue
                matched = _match_condition(label_name)
                if matched and matched not in all_hits:
                    all_hits.append(matched)

            assigned_bucket: str | None = None
            target_wt = top_wt
            if top_cid is not None and (top_wt >= 0.50 or top_cid in SCARCE_BUCKETS):
                assigned_bucket = top_cid
            else:
                scarce_hit = next((h for h in all_hits if h in SCARCE_BUCKETS), None)
                if scarce_hit is not None:
                    assigned_bucket = scarce_hit
                    target_wt = max(wt for name, wt in ordered if _match_condition(name) == scarce_hit)
                elif top_cid is None and top_wt >= 0.50:
                    assigned_bucket = "other_unclear"

            if assigned_bucket is None:
                continue

            expected_list: list[str]
            if assigned_bucket == "other_unclear":
                expected_list = ["other_unclear"]
            else:
                expected_list = [assigned_bucket]
                for h in all_hits:
                    if h != assigned_bucket and len(expected_list) < 3:
                        expected_list.append(h)

            exp_urg_final = exp_urg
            exp_flags_final = list(exp_flags)

            mix: PhotoMixBucket = "clear" if mixed_grad == 0 else "messy_lighting_angle"
            exp_q: QualityStatus = "acceptable"
            pools[assigned_bucket].append(
                (
                    (mixed_grad, -round(target_wt, 2), -top_conf, close_prio, cid_raw),
                    {
                        "case_id": cid_raw,
                        "bucket": assigned_bucket,
                        "expected_conditions": expected_list,
                        "top_label": ", ".join(name for name, _wt in ordered[:3])[:120],
                        "top_weight": round(target_wt, 3),
                        "top_conf": top_conf,
                        "fst": fst,
                        "fitzpatrick_group": fst,
                        "raw_fst": fst_raw,
                        "monk_india": label_row.get("monk_skin_tone_label_india", ""),
                        "shot": shot,
                        "grad": grad,
                        "image_rel": img_rel,
                        "context": ctx,
                        "expected_urgent": exp_urg_final,
                        "expected_flags": exp_flags_final,
                        "mix_bucket": mix,
                        "exp_quality": exp_q,
                        "should_reject": False,
                    },
                )
            )

    chosen_all: list[dict[str, object]] = []
    seen_case_ids: set[str] = set()
    print(f"{'BUCKET':32s} | POOL | PICK | FST IV-VI | VI | w>=0.7 | med_w")
    print("-" * 80)
    for bucket in list(ALLOWED_CONDITION_IDS) + ["__UNGRADABLE__"]:
        deduped = [x for x in pools[bucket] if x[1]["case_id"] not in seen_case_ids]
        target_n = args.ungradable_count if bucket == "__UNGRADABLE__" else args.per_bucket
        picked = _select_stratified(deduped, target_n)
        for item in picked:
            seen_case_ids.add(str(item["case_id"]))
        chosen_all.extend(picked)
        iv_vi = sum(1 for x in picked if x["fitzpatrick_group"] in {"IV", "V", "VI"})
        vi = sum(1 for x in picked if x["fitzpatrick_group"] == "VI")
        w70 = sum(1 for x in picked if float(x["top_weight"]) >= 0.70)
        med_w = statistics.median(float(x["top_weight"]) for x in picked) if picked else 0.0
        print(f"{bucket:32s} | {len(deduped):4d} | {len(picked):4d} | {iv_vi:9d} | {vi:2d} | {w70:6d} | {med_w:.2f}")

    if args.dry_run:
        print(f"\nDry-run total selected: {len(chosen_all)} cases (no downloads).")
        return 0

    img_dir = args.out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    def _download(item: dict[str, object]) -> tuple[dict[str, object], int, int, float, float, str | None]:
        dest = img_dir / f"{item['bucket']}__{item['case_id']}.png"
        try:
            if not dest.exists():
                with httpx.Client(timeout=45.0) as client:
                    resp = client.get(f"{SCIN_BASE_URL}/{str(item['image_rel']).lstrip('/')}")
                    resp.raise_for_status()
                    dest.write_bytes(resp.content)
            raw = dest.read_bytes()
            prep = sanitize_and_prepare_image(raw, max_upload_bytes=10 * 1024 * 1024)
            return item, len(raw), prep.stats.encoded_bytes, prep.stats.brightness_mean, prep.stats.sharpness_score, None
        except (httpx.HTTPError, ImageValidationError, OSError) as exc:
            return item, 0, 0, 0.0, 0.0, f"{exc.__class__.__name__}: {exc}"

    samples: list[GoldenSample] = []
    ok_rows: list[tuple[dict[str, object], int, int, float, float]] = []
    failures = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for item, orig_b, jpeg_b, bright, sharp, err in pool.map(_download, chosen_all):
            if err:
                failures += 1
                print(f"WARN skipped {item['case_id']}: {err}")
                continue
            ok_rows.append((item, orig_b, jpeg_b, bright, sharp))
            samples.append(
                GoldenSample(
                    sample_id=f"e_{str(item['bucket'])[:4]}_{str(item['case_id'])[-6:]}",
                    source_dataset="SCIN",
                    image_path=f"{args.out_dir.name}/images/{item['bucket']}__{item['case_id']}.png",
                    mix_bucket=item["mix_bucket"],  # type: ignore[arg-type]
                    fitzpatrick_group=item["fitzpatrick_group"],  # type: ignore[arg-type]
                    context=item["context"],  # type: ignore[arg-type]
                    ground_truth=GoldenGroundTruth(
                        expected_quality_status=item["exp_quality"],  # type: ignore[arg-type]
                        should_reject_or_retake=bool(item["should_reject"]),
                        expected_visual_features=[str(item["top_label"])],
                        expected_top_conditions=list(item["expected_conditions"]),  # type: ignore[arg-type]
                        expected_urgent_banner=bool(item["expected_urgent"]),
                        expected_red_flag_ids=list(item["expected_flags"]),  # type: ignore[arg-type]
                        reviewer_notes=(
                            f"SCIN case={item['case_id']}; bucket={item['bucket']}; "
                            f"w={item['top_weight']}; conf={item['top_conf']}; "
                            f"fst={item['raw_fst']}; monk_india={item['monk_india']}; shot={item['shot']}"
                        ),
                    ),
                    superderm_label_hint=str(item["top_label"]),
                )
            )

    manifest = GoldenManifest(
        description=(
            f"Statistically sized SCIN benchmark covering all 15 locked taxonomy buckets + "
            f"dermatologist-ungradable slice ({len(samples)} real smartphone images, FST IV-VI stratified)."
        ),
        samples=samples,
    )
    args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
    args.manifest_out.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    GoldenManifest.model_validate_json(args.manifest_out.read_text(encoding="utf-8"))

    fst_counts = collections.Counter(str(r[0]["fitzpatrick_group"]) for r in ok_rows)
    urgent_cnt = sum(1 for r in ok_rows if r[0]["expected_urgent"])
    spread_cnt = sum(1 for r in ok_rows if r[0]["context"].spreading)
    meta_esc = sum(
        1
        for r in ok_rows
        if not r[0]["should_reject"]
        and (
            r[0]["expected_urgent"]
            or r[0]["context"].is_new_or_changing_spot
            or r[0]["context"].spreading
            or len(r[0]["context"].symptoms) >= 3
        )
    )
    grad_cnt = sum(1 for r in ok_rows if not r[0]["should_reject"])
    print(f"\nSaved {len(samples)} valid cases (failed={failures}) -> {args.manifest_out}")
    print(f"  Fitzpatrick: {dict(sorted(fst_counts.items()))}")
    print(f"  Gradable={grad_cnt}, Ungradable={len(samples)-grad_cnt}, Urgent={urgent_cnt}, Spreading={spread_cnt}")
    print(f"  Metadata-only Step2 escalation among gradable: {meta_esc}/{grad_cnt} ({meta_esc/max(1,grad_cnt)*100:.1f}%)")
    print(f"  Median JPEG: {statistics.median(r[2] for r in ok_rows)/1024:.0f} KB | Orig PNG: {statistics.median(r[1] for r in ok_rows)/1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
