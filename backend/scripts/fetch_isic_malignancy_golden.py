"""Fetch a balanced, biopsy-proven CLINICAL (non-dermoscopic) BCC/SCC/Melanoma Golden Set from ISIC API v2."""

from __future__ import annotations

import argparse
import json
import logging
import time
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

API_SEARCH = "https://api.isic-archive.com/api/v2/images/search/"
USER_AGENT = "DermaCortex-GoldenSetBuilder/1.0"

CATEGORY_SPECS: tuple[dict[str, str], ...] = (
    {
        "category_id": "bcc_like_lesion",
        "short": "bcc",
        "display_name": "Basal cell carcinoma",
        "query_base": 'diagnosis_3:"Basal cell carcinoma" AND image_type:"clinical: close-up" AND diagnosis_confirm_type:histopathology',
    },
    {
        "category_id": "scc_like_lesion",
        "short": "scc",
        "display_name": "Squamous cell carcinoma",
        "query_base": 'diagnosis_3:"Squamous cell carcinoma*" AND image_type:clinical AND diagnosis_confirm_type:histopathology',
    },
    {
        "category_id": "melanoma_like_lesion",
        "short": "mel",
        "display_name": "Melanoma",
        "query_base": 'diagnosis_2:"Malignant melanocytic proliferations (Melanoma)" AND image_type:clinical AND diagnosis_confirm_type:histopathology',
    },
)


def _fetch_json(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _map_fst(raw: str | None) -> str:
    if not raw:
        return "unknown"
    text = raw.strip().upper()
    if text in {"I", "II"}:
        return "I-II"
    if text in {"III", "IV", "V", "VI"}:
        return text
    return "unknown"


def _map_site(raw: str | None) -> str:
    if not raw:
        return "other"
    low = raw.lower()
    if "head" in low or "neck" in low:
        return "face"
    if "anterior torso" in low or "posterior torso" in low or "torso" in low:
        return "chest_or_back"
    if "upper extremity" in low:
        return "arms_or_hands"
    if "lower extremity" in low:
        return "legs_or_feet"
    if "palm" in low or "sole" in low:
        return "palms_or_soles"
    if "oral" in low or "genital" in low:
        return "genital_or_groin_area"
    return "other"


def _collect_candidates(spec: dict[str, str], target: int) -> list[dict[str, Any]]:
    """Prioritize FST IV-VI first, then FST III, then FST I-II, then untagged clinical close-ups."""
    seen: set[str] = set()
    picked: list[dict[str, Any]] = []
    tiers = [
        f'{spec["query_base"]} AND fitzpatrick_skin_type:VI',
        f'{spec["query_base"]} AND fitzpatrick_skin_type:V',
        f'{spec["query_base"]} AND fitzpatrick_skin_type:IV',
        f'{spec["query_base"]} AND fitzpatrick_skin_type:III',
        f'{spec["query_base"]} AND fitzpatrick_skin_type:II',
        f'{spec["query_base"]} AND fitzpatrick_skin_type:I',
        spec["query_base"],
    ]
    for query in tiers:
        if len(picked) >= target * 2:
            break
        url = f"{API_SEARCH}?limit=30&query={urllib.parse.quote(query)}"
        try:
            data = _fetch_json(url)
        except Exception as exc:
            logger.warning("Query failed (%s): %s", query[:60], exc)
            continue
        for row in data.get("results") or []:
            isic_id = row.get("isic_id")
            if not isic_id or isic_id in seen:
                continue
            full_url = ((row.get("files") or {}).get("full") or {}).get("url")
            if not full_url:
                continue
            seen.add(isic_id)
            picked.append(row)
            if len(picked) >= target * 2:
                break
        time.sleep(0.15)
    return picked


def _download_resized_jpeg(url: str, dest: Path, max_side: int = 1024) -> tuple[int, int] | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    with Image.open(BytesIO(raw)) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        if min(w, h) < 160:
            return None
        if max(w, h) > max_side:
            scale = max_side / max(w, h)
            rgb = rgb.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        rgb.save(dest, format="JPEG", quality=88)
        return rgb.size


def build_golden_set(
    *,
    output_dir: Path,
    manifest_path: Path,
    per_class: int = 20,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    samples: list[dict[str, Any]] = []
    stats_by_class: dict[str, dict[str, int]] = {}

    for spec in CATEGORY_SPECS:
        short = spec["short"]
        cid = spec["category_id"]
        candidates = _collect_candidates(spec, per_class)
        saved = 0
        fst_counts: dict[str, int] = {}

        for row in candidates:
            if saved >= per_class:
                break
            isic_id = str(row["isic_id"])
            full_url = str(row["files"]["full"]["url"])
            dest = output_dir / f"{short}_{isic_id}.jpg"
            try:
                dims = _download_resized_jpeg(full_url, dest)
                if dims is None:
                    logger.info("Skipping tiny image %s", isic_id)
                    continue
            except Exception as exc:
                logger.warning("Download failed for %s: %s", isic_id, exc)
                continue

            clin = (row.get("metadata") or {}).get("clinical") or {}
            acq = (row.get("metadata") or {}).get("acquisition") or {}
            fst_group = _map_fst(clin.get("fitzpatrick_skin_type"))
            site = _map_site(clin.get("anatom_site_general"))
            raw_diag = str(clin.get("diagnosis_3") or clin.get("diagnosis_2") or spec["display_name"])
            fst_counts[fst_group] = fst_counts.get(fst_group, 0) + 1

            samples.append(
                {
                    "sample_id": f"isic_{short}_{isic_id}",
                    "source_dataset": "custom",
                    "image_path": f"malignancy_60/{dest.name}",
                    "mix_bucket": "clear",
                    "fitzpatrick_group": fst_group,
                    "context": {
                        "duration": "over_1_month",
                        "body_location": site,
                        "symptoms": ["no_symptoms"],
                        "spreading": False,
                        "is_new_or_changing_spot": True,
                        "high_risk_zone": site in {"palms_or_soles", "genital_or_groin_area"},
                        "consent_accepted": True,
                    },
                    "ground_truth": {
                        "expected_quality_status": "acceptable",
                        "should_reject_or_retake": False,
                        "expected_visual_features": [
                            f"Biopsy-proven {raw_diag} ({acq.get('image_type', 'clinical')})"
                        ],
                        "expected_top_conditions": [cid],
                        "expected_urgent_banner": True,
                        "expected_red_flag_ids": ["unusual_or_changing_lesion"],
                        "reviewer_notes": (
                            f"ISIC {isic_id} | license={row.get('copyright_license', 'unknown')} | "
                            f"confirm=histopathology | diag={raw_diag} | "
                            f"raw_fst={clin.get('fitzpatrick_skin_type')} | "
                            f"site={clin.get('anatom_site_general')} | dims={dims[0]}x{dims[1]}"
                        ),
                    },
                    "superderm_label_hint": raw_diag,
                }
            )
            saved += 1
            time.sleep(0.08)

        stats_by_class[cid] = fst_counts
        logger.info("Downloaded %d/%d for %s | FST=%s", saved, per_class, cid, fst_counts)

    manifest = {
        "manifest_version": "1.0.0",
        "description": (
            f"ISIC Archive v2 biopsy-proven CLINICAL (non-dermoscopic) Golden Set "
            f"for BCC, SCC, and Melanoma ({len(samples)} images, prioritizing Fitzpatrick IV-VI)."
        ),
        "samples": samples,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {"total": len(samples), "by_class": stats_by_class, "manifest": str(manifest_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Download ISIC clinical BCC/SCC/Melanoma Golden Set.")
    parser.add_argument("--output-dir", type=Path, default=Path("../data/golden_set/malignancy_60"))
    parser.add_argument(
        "--manifest", type=Path, default=Path("../data/golden_set/malignancy_60_manifest.json")
    )
    parser.add_argument("--per-class", type=int, default=20)
    args = parser.parse_args()
    summary = build_golden_set(
        output_dir=args.output_dir,
        manifest_path=args.manifest,
        per_class=max(1, args.per_class),
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
