"""Tests for Golden Test Set benchmark runner, SCIN draft parser, and embedding k-NN evaluator."""

from __future__ import annotations

import json
from pathlib import Path

from app.config import load_settings
from app.vlm_adapter import MockVLMAdapter
from scripts.compare_embeddings import evaluate_leave_one_out_knn
from scripts.prepare_scin import build_draft_manifest
from scripts.run_benchmark import evaluate_manifest, generate_smoke_fixture


async def test_smoke_benchmark_hits_100_pct_schema_rejection_and_red_flags(tmp_path: Path) -> None:
    manifest_path = generate_smoke_fixture(tmp_path)
    report = await evaluate_manifest(
        manifest_path=manifest_path,
        adapter=MockVLMAdapter(),
        settings=load_settings(),
    )
    metrics = report["metrics"]
    assert isinstance(metrics, dict)
    assert metrics["schema_validity_rate"] == 1.0
    assert metrics["invalid_photo_rejection_accuracy"] == 1.0
    assert metrics["red_flag_recall"] == 1.0


def test_prepare_scin_prioritizes_fitzpatrick_iv_to_vi() -> None:
    cases_csv = (
        "case_id,fitzpatrick_skin_type,image_1_path,condition_symptoms_itching\n"
        "101,FST2,dataset/images/101.png,YES\n"
        "102,FST5,dataset/images/102.png,YES\n"
    )
    labels_csv = (
        "case_id,dermatologist_gradable_for_skin_condition_1,"
        "weighted_skin_condition_label,dermatologist_fitzpatrick_skin_type_label_1\n"
        "101,DEFAULT_YES_IMAGE_QUALITY_SUFFICIENT,{'Eczema': 0.8},FST2\n"
        "102,DEFAULT_YES_IMAGE_QUALITY_SUFFICIENT,{'Tinea': 0.9},FST5\n"
    )
    manifest, remote_map = build_draft_manifest(
        cases_csv=cases_csv,
        labels_csv=labels_csv,
        limit=2,
        prefer_darker_tones=True,
        stratified=False,
    )
    assert manifest.samples[0].sample_id == "scin_102"
    assert manifest.samples[0].fitzpatrick_group == "V"
    assert manifest.samples[0].ground_truth.expected_top_conditions == ["tinea_fungal_ringworm"]
    assert remote_map["scin_102"] == "dataset/images/102.png"


def test_embedding_knn_comparator_runs_deterministically(tmp_path: Path) -> None:
    manifest_path = generate_smoke_fixture(tmp_path)
    emb_path = tmp_path / "emb.json"
    emb_path.write_text(
        json.dumps(
            {
                "smoke_tinea": [1.0, 0.0, 0.0],
                "smoke_hyperpigment": [0.95, 0.1, 0.0],
                "smoke_changing_lesion": [0.0, 0.0, 1.0],
            }
        ),
        encoding="utf-8",
    )
    summary = evaluate_leave_one_out_knn(
        manifest_path=manifest_path,
        embeddings_json_path=emb_path,
        k=1,
    )
    assert summary["evaluated_samples"] == 3
    assert "fitzpatrick_top3_hit_rate" in summary
