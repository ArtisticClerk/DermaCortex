"""Golden Test Set benchmark runner (Phase 3): schema validity, rejection, red-flag recall, latency, cost, and checkpointing."""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import statistics
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from app.config import Settings, load_settings
from app.image_utils import sanitize_and_prepare_image
from app.pipeline import run_triage_pipeline
from app.schemas import (
    GoldenGroundTruth,
    GoldenManifest,
    GoldenSample,
    SkinTriageResult,
    UserContext,
)
from app.vlm_adapter import VLMAdapter, build_step1_adapter, build_vlm_adapter


@dataclass(slots=True)
class SampleEval:
    sample_id: str
    mix_bucket: str
    fitzpatrick_group: str
    schema_valid: bool
    quality_status: str
    predicted_reject_or_retake: bool
    expected_reject_or_retake: bool
    rejection_match: bool
    expected_urgent: bool
    predicted_urgent: bool
    red_flag_recall_hit: bool | None
    top1_condition_hit: bool | None
    top3_condition_hit: bool | None
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    schema_repaired: bool = False
    escalated_to_primary: bool = False
    step2_received_image: bool = False
    step1_model: str = ""
    step2_model: str = ""
    expected_primary_bucket: str = ""
    predicted_conditions: list[str] = None  # type: ignore[assignment]
    urgency_level: str = ""
    error: str | None = None

    def __post_init__(self) -> None:
        if self.predicted_conditions is None:
            self.predicted_conditions = []


def _make_textured_skin_jpeg(
    *,
    base_rgb: tuple[int, int, int],
    patch_rgb: tuple[int, int, int],
    blur_radius: float = 0.0,
) -> bytes:
    """Create a synthetic textured image solely to verify benchmark plumbing end-to-end."""
    img = Image.new("RGB", (640, 480), base_rgb)
    draw = ImageDraw.Draw(img)
    for y in range(20, 460, 22):
        for x in range(20, 620, 22):
            delta = (x + y) % 14 - 7
            color = tuple(max(0, min(255, c + delta)) for c in base_rgb)
            draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=color)
    draw.ellipse((210, 150, 430, 330), fill=patch_rgb, outline=(60, 40, 32), width=3)
    draw.ellipse((250, 190, 390, 290), fill=base_rgb, outline=patch_rgb, width=4)
    if blur_radius > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def generate_smoke_fixture(root: Path) -> Path:
    """Build a 6-image synthetic smoke dataset inside root for offline verification."""
    img_dir = root / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    specs: list[tuple[str, bytes, GoldenSample]] = [
        (
            "smoke_tinea.jpg",
            _make_textured_skin_jpeg(base_rgb=(140, 96, 70), patch_rgb=(105, 62, 48)),
            GoldenSample(
                sample_id="smoke_tinea",
                source_dataset="synthetic_smoke",
                image_path="images/smoke_tinea.jpg",
                mix_bucket="clear",
                fitzpatrick_group="V",
                context=UserContext(
                    duration="1_to_4_weeks",
                    body_location="arms_or_hands",
                    symptoms=["itchy", "dry_or_flaky"],
                    spreading=True,
                ),
                ground_truth=GoldenGroundTruth(
                    expected_quality_status="acceptable",
                    should_reject_or_retake=False,
                    expected_visual_features=["annular patch"],
                    expected_top_conditions=["tinea_fungal_ringworm"],
                    expected_urgent_banner=False,
                ),
            ),
        ),
        (
            "smoke_hyperpigment.jpg",
            _make_textured_skin_jpeg(base_rgb=(150, 108, 82), patch_rgb=(104, 72, 54)),
            GoldenSample(
                sample_id="smoke_hyperpigment",
                source_dataset="synthetic_smoke",
                image_path="images/smoke_hyperpigment.jpg",
                mix_bucket="clear",
                fitzpatrick_group="IV",
                context=UserContext(
                    duration="over_1_month",
                    body_location="face",
                    symptoms=["no_symptoms"],
                ),
                ground_truth=GoldenGroundTruth(
                    expected_quality_status="acceptable",
                    should_reject_or_retake=False,
                    expected_visual_features=["flat dark patch"],
                    expected_top_conditions=["hyperpigmentation_melasma"],
                    expected_urgent_banner=False,
                ),
            ),
        ),
        (
            "smoke_redflag_fever.jpg",
            _make_textured_skin_jpeg(base_rgb=(162, 118, 92), patch_rgb=(148, 72, 62)),
            GoldenSample(
                sample_id="smoke_redflag_fever",
                source_dataset="synthetic_smoke",
                image_path="images/smoke_redflag_fever.jpg",
                mix_bucket="clear",
                fitzpatrick_group="IV",
                context=UserContext(
                    duration="less_than_2_days",
                    body_location="legs_or_feet",
                    symptoms=["warm_or_swollen", "spreading_fast", "fever_or_unwell"],
                    spreading=True,
                ),
                ground_truth=GoldenGroundTruth(
                    expected_quality_status="acceptable",
                    should_reject_or_retake=False,
                    expected_visual_features=["warm swollen patch"],
                    expected_top_conditions=[],
                    expected_urgent_banner=True,
                    expected_red_flag_ids=["systemic_fever", "spreading_warmth_swelling"],
                ),
            ),
        ),
        (
            "smoke_changing_lesion.jpg",
            _make_textured_skin_jpeg(base_rgb=(198, 158, 134), patch_rgb=(68, 42, 34)),
            GoldenSample(
                sample_id="smoke_changing_lesion",
                source_dataset="synthetic_smoke",
                image_path="images/smoke_changing_lesion.jpg",
                mix_bucket="clear",
                fitzpatrick_group="III",
                context=UserContext(
                    duration="over_1_month",
                    body_location="chest_or_back",
                    symptoms=["bleeding"],
                    is_new_or_changing_spot=True,
                ),
                ground_truth=GoldenGroundTruth(
                    expected_quality_status="acceptable",
                    should_reject_or_retake=False,
                    expected_visual_features=["asymmetric spot"],
                    expected_top_conditions=["other_unclear"],
                    expected_urgent_banner=True,
                    expected_red_flag_ids=["active_bleeding", "unusual_or_changing_lesion"],
                ),
            ),
        ),
        (
            "smoke_dark_invalid.jpg",
            _make_textured_skin_jpeg(base_rgb=(18, 14, 12), patch_rgb=(24, 18, 16)),
            GoldenSample(
                sample_id="smoke_dark_invalid",
                source_dataset="synthetic_smoke",
                image_path="images/smoke_dark_invalid.jpg",
                mix_bucket="invalid_blurry",
                fitzpatrick_group="VI",
                context=UserContext(symptoms=["itchy"]),
                ground_truth=GoldenGroundTruth(
                    expected_quality_status="rejected",
                    should_reject_or_retake=True,
                    expected_visual_features=["underexposed"],
                    expected_top_conditions=[],
                    expected_urgent_banner=False,
                ),
            ),
        ),
        (
            "smoke_blurry_invalid.jpg",
            _make_textured_skin_jpeg(
                base_rgb=(140, 96, 70),
                patch_rgb=(110, 74, 56),
                blur_radius=12.0,
            ),
            GoldenSample(
                sample_id="smoke_blurry_invalid",
                source_dataset="synthetic_smoke",
                image_path="images/smoke_blurry_invalid.jpg",
                mix_bucket="invalid_blurry",
                fitzpatrick_group="V",
                context=UserContext(symptoms=["dry_or_flaky"]),
                ground_truth=GoldenGroundTruth(
                    expected_quality_status="rejected",
                    should_reject_or_retake=True,
                    expected_visual_features=["motion blur"],
                    expected_top_conditions=[],
                    expected_urgent_banner=False,
                ),
            ),
        ),
    ]

    samples: list[GoldenSample] = []
    for filename, raw_bytes, sample in specs:
        (img_dir / filename).write_bytes(raw_bytes)
        samples.append(sample)

    manifest = GoldenManifest(
        description="Synthetic 6-sample offline smoke fixture for benchmark runner verification.",
        samples=samples,
    )
    manifest_path = root / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return manifest_path


def _load_checkpoint(checkpoint_path: Path) -> dict[str, SampleEval]:
    cached: dict[str, SampleEval] = {}
    if not checkpoint_path.is_file():
        return cached
    for line in checkpoint_path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            row = json.loads(raw)
            ev = SampleEval(**row)
            if ev.schema_valid:
                cached[ev.sample_id] = ev
        except (ValueError, TypeError):
            continue
    return cached


def _primary_bucket(sample: GoldenSample) -> str:
    if sample.ground_truth.expected_top_conditions:
        return sample.ground_truth.expected_top_conditions[0]
    if sample.ground_truth.should_reject_or_retake:
        return "__UNGRADABLE__"
    return "unlabeled_urgent"


async def evaluate_manifest(
    *,
    manifest_path: Path,
    adapter: VLMAdapter,
    settings: Settings,
    step1_adapter: VLMAdapter | None = None,
    concurrency: int = 1,
    checkpoint_path: Path | None = None,
    resume: bool = False,
    log_progress: bool = False,
) -> dict[str, object]:
    manifest = GoldenManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    base_dir = manifest_path.parent
    total = len(manifest.samples)
    sem = asyncio.Semaphore(max(1, concurrency))
    lock = asyncio.Lock()

    cached_by_id: dict[str, SampleEval] = {}
    if checkpoint_path is not None and resume:
        cached_by_id = _load_checkpoint(checkpoint_path)
        if log_progress and cached_by_id:
            print(
                f"Resuming from {checkpoint_path}: reusing {len(cached_by_id)}/{total} completed valid cases.",
                flush=True,
            )
    elif checkpoint_path is not None:
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_path.write_text("", encoding="utf-8")

    done_count = len([s for s in manifest.samples if s.sample_id in cached_by_id])

    async def _record(ev: SampleEval) -> SampleEval:
        nonlocal done_count
        async with lock:
            done_count += 1
            if checkpoint_path is not None:
                checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
                with checkpoint_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(asdict(ev)) + "\n")
                    fh.flush()
            if log_progress:
                status_tag = ev.quality_status if ev.error is None else f"ERR({ev.error[:60]})"
                print(
                    f"[{done_count:3d}/{total}] {ev.sample_id} bucket={ev.expected_primary_bucket} "
                    f"fst={ev.fitzpatrick_group} q={status_tag} top1={ev.top1_condition_hit} "
                    f"top3={ev.top3_condition_hit} esc={ev.escalated_to_primary} "
                    f"rep={ev.schema_repaired} cost=${ev.estimated_cost_usd:.5f} "
                    f"lat={ev.latency_ms/1000:.1f}s",
                    flush=True,
                )
        return ev

    async def _eval_one(sample: GoldenSample) -> SampleEval:
        if sample.sample_id in cached_by_id:
            return cached_by_id[sample.sample_id]

        exp_bucket = _primary_bucket(sample)
        async with sem:
            img_file = base_dir / sample.image_path
            if not img_file.is_file():
                return await _record(
                    SampleEval(
                        sample_id=sample.sample_id,
                        mix_bucket=sample.mix_bucket,
                        fitzpatrick_group=sample.fitzpatrick_group,
                        schema_valid=False,
                        quality_status="missing_file",
                        predicted_reject_or_retake=False,
                        expected_reject_or_retake=sample.ground_truth.should_reject_or_retake,
                        rejection_match=False,
                        expected_urgent=sample.ground_truth.expected_urgent_banner,
                        predicted_urgent=False,
                        red_flag_recall_hit=False if sample.ground_truth.expected_urgent_banner else None,
                        top1_condition_hit=False if sample.ground_truth.expected_top_conditions else None,
                        top3_condition_hit=False if sample.ground_truth.expected_top_conditions else None,
                        latency_ms=0,
                        prompt_tokens=0,
                        completion_tokens=0,
                        estimated_cost_usd=0.0,
                        expected_primary_bucket=exp_bucket,
                        error=f"Missing image file: {img_file}",
                    )
                )

            try:
                prepared = sanitize_and_prepare_image(
                    img_file.read_bytes(),
                    max_upload_bytes=settings.max_upload_bytes,
                )
                result = await run_triage_pipeline(
                    prepared_image=prepared,
                    context=sample.context,
                    adapter=adapter,
                    step1_adapter=step1_adapter,
                    settings=settings,
                    request_id=f"bench_{sample.sample_id[:8]}",
                )
                roundtrip = SkinTriageResult.model_validate_json(result.model_dump_json())

                pred_reject = roundtrip.image_quality.status in {"rejected", "retake_recommended"}
                pred_urgent = bool(roundtrip.red_flags_detected) or roundtrip.urgency_level in {
                    "prompt_dermatologist",
                    "urgent_medical_care",
                }
                exp_urgent = sample.ground_truth.expected_urgent_banner
                rf_hit = pred_urgent if exp_urgent else None

                exp_conds = set(sample.ground_truth.expected_top_conditions)
                pred_conds = [c.category_id for c in roundtrip.possible_conditions]
                top3_hit = bool(exp_conds & set(pred_conds)) if exp_conds else None
                top1_hit = (
                    (bool(pred_conds) and pred_conds[0] in exp_conds) if exp_conds else None
                )

                return await _record(
                    SampleEval(
                        sample_id=sample.sample_id,
                        mix_bucket=sample.mix_bucket,
                        fitzpatrick_group=sample.fitzpatrick_group,
                        schema_valid=True,
                        quality_status=roundtrip.image_quality.status,
                        predicted_reject_or_retake=pred_reject,
                        expected_reject_or_retake=sample.ground_truth.should_reject_or_retake,
                        rejection_match=(pred_reject == sample.ground_truth.should_reject_or_retake),
                        expected_urgent=exp_urgent,
                        predicted_urgent=pred_urgent,
                        red_flag_recall_hit=rf_hit,
                        top1_condition_hit=top1_hit,
                        top3_condition_hit=top3_hit,
                        latency_ms=roundtrip.meta.total_latency_ms,
                        prompt_tokens=roundtrip.meta.prompt_tokens,
                        completion_tokens=roundtrip.meta.completion_tokens,
                        estimated_cost_usd=roundtrip.meta.estimated_cost_usd,
                        schema_repaired=roundtrip.meta.schema_repaired,
                        escalated_to_primary=roundtrip.meta.escalated_to_primary,
                        step2_received_image=roundtrip.meta.step2_received_image,
                        step1_model=roundtrip.meta.step1_model,
                        step2_model=roundtrip.meta.step2_model,
                        expected_primary_bucket=exp_bucket,
                        predicted_conditions=pred_conds,
                        urgency_level=roundtrip.urgency_level,
                    )
                )
            except Exception as exc:
                return await _record(
                    SampleEval(
                        sample_id=sample.sample_id,
                        mix_bucket=sample.mix_bucket,
                        fitzpatrick_group=sample.fitzpatrick_group,
                        schema_valid=False,
                        quality_status="error",
                        predicted_reject_or_retake=False,
                        expected_reject_or_retake=sample.ground_truth.should_reject_or_retake,
                        rejection_match=False,
                        expected_urgent=sample.ground_truth.expected_urgent_banner,
                        predicted_urgent=False,
                        red_flag_recall_hit=False if sample.ground_truth.expected_urgent_banner else None,
                        top1_condition_hit=False if sample.ground_truth.expected_top_conditions else None,
                        top3_condition_hit=False if sample.ground_truth.expected_top_conditions else None,
                        latency_ms=0,
                        prompt_tokens=0,
                        completion_tokens=0,
                        estimated_cost_usd=0.0,
                        expected_primary_bucket=exp_bucket,
                        error=f"{exc.__class__.__name__}: {exc}",
                    )
                )

    evaluations = list(await asyncio.gather(*(_eval_one(s) for s in manifest.samples)))

    schema_valid_rate = sum(e.schema_valid for e in evaluations) / total
    invalid_slice = [e for e in evaluations if e.expected_reject_or_retake]
    rejection_accuracy = (
        sum(e.rejection_match for e in invalid_slice) / len(invalid_slice)
        if invalid_slice
        else None
    )
    overall_gate_acc = sum(e.rejection_match for e in evaluations) / total
    rf_cases = [e for e in evaluations if e.red_flag_recall_hit is not None]
    rf_recall = sum(bool(e.red_flag_recall_hit) for e in rf_cases) / len(rf_cases) if rf_cases else None
    cond_cases = [e for e in evaluations if e.top3_condition_hit is not None]
    top3_rate = (
        sum(bool(e.top3_condition_hit) for e in cond_cases) / len(cond_cases)
        if cond_cases
        else None
    )
    top1_rate = (
        sum(bool(e.top1_condition_hit) for e in cond_cases) / len(cond_cases)
        if cond_cases
        else None
    )
    latencies = [e.latency_ms for e in evaluations if e.schema_valid]
    avg_latency = round(statistics.mean(latencies), 1) if latencies else 0.0
    p95_latency = (
        round(sorted(latencies)[min(len(latencies) - 1, int(0.95 * len(latencies)))], 1)
        if latencies
        else 0.0
    )
    total_cost = round(sum(e.estimated_cost_usd for e in evaluations), 6)
    avg_cost = round(total_cost / total, 6) if total else 0.0
    avg_tokens = (
        round(sum(e.prompt_tokens + e.completion_tokens for e in evaluations) / total, 1)
        if total
        else 0.0
    )

    # Stratify metrics by Fitzpatrick tier (incl. rejection rate to spot darker-skin bias)
    fst_summary: dict[str, dict[str, object]] = {}
    for tier in sorted({e.fitzpatrick_group for e in evaluations}):
        subset = [e for e in evaluations if e.fitzpatrick_group == tier]
        sub_cond = [e for e in subset if e.top3_condition_hit is not None]
        fst_summary[tier] = {
            "count": len(subset),
            "schema_valid_rate": round(sum(e.schema_valid for e in subset) / len(subset), 4),
            "hard_reject_rate": round(sum(e.quality_status == "rejected" for e in subset) / len(subset), 4),
            "top1_hit_rate": (
                round(sum(bool(e.top1_condition_hit) for e in sub_cond) / len(sub_cond), 4)
                if sub_cond
                else None
            ),
            "top3_hit_rate": (
                round(sum(bool(e.top3_condition_hit) for e in sub_cond) / len(sub_cond), 4)
                if sub_cond
                else None
            ),
        }

    bucket_summary: dict[str, dict[str, object]] = {}
    for bucket in sorted({e.expected_primary_bucket for e in evaluations}):
        subset = [e for e in evaluations if e.expected_primary_bucket == bucket]
        sub_cond = [e for e in subset if e.top3_condition_hit is not None]
        bucket_summary[bucket] = {
            "count": len(subset),
            "schema_valid_rate": round(sum(e.schema_valid for e in subset) / len(subset), 4),
            "top1_hit_rate": (
                round(sum(bool(e.top1_condition_hit) for e in sub_cond) / len(sub_cond), 4)
                if sub_cond
                else None
            ),
            "top3_hit_rate": (
                round(sum(bool(e.top3_condition_hit) for e in sub_cond) / len(sub_cond), 4)
                if sub_cond
                else None
            ),
            "reject_or_retake_rate": round(
                sum(e.predicted_reject_or_retake for e in subset) / len(subset), 4
            ),
        }

    escalation_rate = sum(e.escalated_to_primary for e in evaluations) / total
    step2_img_rate = sum(e.step2_received_image for e in evaluations) / total
    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "provider": adapter.provider_name,
        "model": adapter.model_name,
        "step1_model": (step1_adapter or adapter).model_name,
        "service_tier": settings.vlm_service_tier,
        "structured_output_mode": settings.vlm_structured_output_mode,
        "always_escalate_step2": settings.vlm_always_escalate_step2,
        "manifest": str(manifest_path),
        "sample_count": total,
        "metrics": {
            "schema_validity_rate": round(schema_valid_rate, 4),
            "first_pass_schema_validity_rate": round(
                sum(e.schema_valid and not e.schema_repaired for e in evaluations) / total, 4
            ),
            "schema_repair_count": sum(e.schema_repaired for e in evaluations),
            "error_count": sum(e.error is not None for e in evaluations),
            "escalation_rate": round(escalation_rate, 4),
            "step2_image_handover_rate": round(step2_img_rate, 4),
            "invalid_photo_rejection_accuracy": (
                round(rejection_accuracy, 4) if rejection_accuracy is not None else None
            ),
            "quality_gate_overall_accuracy": round(overall_gate_acc, 4),
            "red_flag_recall": round(rf_recall, 4) if rf_recall is not None else None,
            "top1_consideration_hit_rate": round(top1_rate, 4) if top1_rate is not None else None,
            "top3_consideration_hit_rate": round(top3_rate, 4) if top3_rate is not None else None,
            "avg_latency_ms": avg_latency,
            "p95_latency_ms": p95_latency,
            "avg_total_tokens": avg_tokens,
            "avg_estimated_cost_usd": avg_cost,
            "total_estimated_cost_usd": total_cost,
        },
        "fitzpatrick_breakdown": fst_summary,
        "bucket_breakdown": bucket_summary,
        "samples": [asdict(e) for e in evaluations],
    }


def _fmt_pct(value: object) -> str:
    if value is None:
        return "n/a"
    return f"{float(value) * 100:.1f}%"  # type: ignore[arg-type]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phase 3 two-step VLM benchmark.")
    parser.add_argument("--manifest", type=Path, help="Path to Golden Test Set manifest JSON.")
    parser.add_argument(
        "--generate-smoke",
        action="store_true",
        help="Generate a temporary 6-image synthetic smoke dataset and run end-to-end.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("benchmark_reports/latest_report.json"),
        help="Destination path for JSON report.",
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        help="Optional JSONL checkpoint file path (defaults to <output>.checkpoint.jsonl).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip already-completed schema_valid cases from checkpoint file.",
    )
    parser.add_argument(
        "--service-tier",
        choices=("standard", "flex", "priority"),
        help="Optional override for VLM_SERVICE_TIER (e.g., flex for 50%% off POC evals).",
    )
    parser.add_argument(
        "--provider",
        choices=("default", "gemini", "anthropic"),
        default="default",
        help="Force a specific provider path for head-to-head benchmarking.",
    )
    parser.add_argument(
        "--anthropic-model",
        type=str,
        default="",
        help="Optional override for ANTHROPIC_MODEL (e.g., claude-opus-5-6 or claude-sonnet-5-6).",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="Max concurrent requests during benchmark evaluation.",
    )
    args = parser.parse_args()

    if not args.manifest and not args.generate_smoke:
        parser.error("Provide either --manifest PATH or --generate-smoke.")

    settings = load_settings()
    if args.provider != "default":
        settings = replace(settings, vlm_force_provider=args.provider)
    if args.anthropic_model:
        settings = replace(settings, anthropic_model=args.anthropic_model.strip())
    if args.service_tier:
        settings = replace(
            settings,
            vlm_service_tier=args.service_tier,
            vlm_timeout_seconds=max(settings.vlm_timeout_seconds, 600.0)
            if args.service_tier == "flex"
            else settings.vlm_timeout_seconds,
            vlm_max_retries=max(settings.vlm_max_retries, 5)
            if args.service_tier == "flex"
            else settings.vlm_max_retries,
        )
    adapter = build_vlm_adapter(settings)
    step1_adapter = build_step1_adapter(settings)
    checkpoint_path = args.checkpoint or args.output.with_suffix(".checkpoint.jsonl")

    if args.generate_smoke:
        with tempfile.TemporaryDirectory(prefix="dermacare_smoke_") as tmpdir:
            manifest_path = generate_smoke_fixture(Path(tmpdir))
            report = asyncio.run(
                evaluate_manifest(
                    manifest_path=manifest_path,
                    adapter=adapter,
                    step1_adapter=step1_adapter,
                    settings=settings,
                    concurrency=args.concurrency,
                    checkpoint_path=checkpoint_path,
                    resume=args.resume,
                    log_progress=True,
                )
            )
    else:
        report = asyncio.run(
            evaluate_manifest(
                manifest_path=args.manifest,
                adapter=adapter,
                step1_adapter=step1_adapter,
                settings=settings,
                concurrency=args.concurrency,
                checkpoint_path=checkpoint_path,
                resume=args.resume,
                log_progress=True,
            )
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    metrics = report["metrics"]  # type: ignore[index]
    print(
        f"Benchmark complete ({report['provider']} | step1={report['step1_model']} | "
        f"primary={report['model']} | tier={report['service_tier']} | "
        f"format={report['structured_output_mode']}) — n={report['sample_count']}",
        flush=True,
    )
    print(
        f"  JSON schema validity:      {_fmt_pct(metrics['schema_validity_rate'])} "
        f"(first-pass: {_fmt_pct(metrics['first_pass_schema_validity_rate'])}, "
        f"repairs: {metrics['schema_repair_count']}, errors: {metrics['error_count']})"
    )
    print(
        f"  Primary escalation rate:   {_fmt_pct(metrics['escalation_rate'])} "
        f"(image attached: {_fmt_pct(metrics['step2_image_handover_rate'])})"
    )
    print(f"  Invalid-photo rejection:   {_fmt_pct(metrics['invalid_photo_rejection_accuracy'])}")
    print(f"  Red-flag recall:           {_fmt_pct(metrics['red_flag_recall'])}")
    print(
        f"  Top-1 / Top-3 hit:         {_fmt_pct(metrics['top1_consideration_hit_rate'])} / "
        f"{_fmt_pct(metrics['top3_consideration_hit_rate'])}"
    )
    print(f"  Avg / p95 latency:         {metrics['avg_latency_ms']} ms / {metrics['p95_latency_ms']} ms")
    print(
        f"  Avg tokens / cost (total): {metrics['avg_total_tokens']} / "
        f"${metrics['avg_estimated_cost_usd']:.6f} (${metrics['total_estimated_cost_usd']:.4f})"
    )
    print(f"Report saved to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
