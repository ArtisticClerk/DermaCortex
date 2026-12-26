"""Side-by-side comparison harness for VLM vs. Derm Foundation embeddings and SuperDerm taxonomy.

Keeps TensorFlow / Hugging Face / FAISS completely outside the thin FastAPI serving container.
See docs/comparison_track.md for license gates and extraction instructions.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

from app.schemas import GoldenManifest


@dataclass(frozen=True, slots=True)
class ComparisonTrack:
    track_id: str
    name: str
    repo_or_model: str
    role: str
    caveat: str


TRACKS: tuple[ComparisonTrack, ...] = (
    ComparisonTrack(
        track_id="vlm_two_step",
        name="Two-Step VLM Pipeline (Active POC)",
        repo_or_model="Gemini Flash / GPT-4.1-mini / Ollama Qwen-VL",
        role="Primary intake, quality gate, visual markers, context fusion, structured JSON",
        caveat="Validate prompt drift & red-flag recall continuously on Golden Test Set.",
    ),
    ComparisonTrack(
        track_id="derm_foundation",
        name="Google Health Derm Foundation (or MedSigLIP)",
        repo_or_model="google/derm-foundation (Hugging Face gated, 6144-d embeddings)",
        role="Offline linear-probe / k-NN baseline over skin image embeddings",
        caveat=(
            "Health AI Developer Foundations license + tf.train.Example input API; "
            "Google marks Derm Foundation as legacy and suggests also evaluating MedSigLIP."
        ),
    ),
    ComparisonTrack(
        track_id="superderm_scorer",
        name="SuperDerm Clinical Photo Benchmark",
        repo_or_model="SuperDerm/SuperDerm-Release (SuperDerm-424K, 214 diagnoses)",
        role="External taxonomy alignment and open-ended clinical photo scoring",
        caveat="Map clinical labels carefully back into safe non-diagnostic consumer language.",
    ),
    ComparisonTrack(
        track_id="malek_logh_cv_rag",
        name="Classical CV + Literature RAG Reference",
        repo_or_model="Malek-logh/Multimodal-AI-Dermatological-Diagnosis-System",
        role="Optional hair removal / K-means lesion ROI / FAISS abstract citation experiments",
        caveat="Dermoscopy preprocessing may distort diffuse smartphone rashes (eczema, hives, melasma).",
    ),
)


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def evaluate_leave_one_out_knn(
    *,
    manifest_path: Path,
    embeddings_json_path: Path,
    k: int = 3,
) -> dict[str, object]:
    """Run deterministic leave-one-out cosine k-NN over pre-extracted embedding vectors JSON.

    Input JSON format: { "<sample_id>": [float, float, ...], ... }
    (Use JSON export so this thin container does not require NumPy or TensorFlow.)
    """
    manifest = GoldenManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    raw_embeddings = json.loads(embeddings_json_path.read_text(encoding="utf-8"))
    if not isinstance(raw_embeddings, dict):
        raise ValueError("Embeddings file must be a JSON object mapping sample_id -> float list.")

    labeled: list[tuple[str, str, set[str], list[float]]] = []
    for sample in manifest.samples:
        if sample.sample_id not in raw_embeddings:
            continue
        expected = set(sample.ground_truth.expected_top_conditions)
        if not expected:
            continue
        vec = [float(x) for x in raw_embeddings[sample.sample_id]]
        labeled.append((sample.sample_id, sample.fitzpatrick_group, expected, vec))

    if len(labeled) < 2:
        raise ValueError("Need at least 2 labeled samples present in both manifest and embeddings.")

    top1_hits = 0
    top3_hits = 0
    by_fitzpatrick: dict[str, list[bool]] = {}

    for idx, (sid, fst, expected, query_vec) in enumerate(labeled):
        scores: list[tuple[float, set[str]]] = []
        for jdx, (_other_id, _other_fst, other_labels, other_vec) in enumerate(labeled):
            if idx == jdx:
                continue
            if len(other_vec) != len(query_vec):
                raise ValueError(
                    f"Embedding dimension mismatch for {sid}: {len(query_vec)} vs {len(other_vec)}"
                )
            scores.append((_cosine_similarity(query_vec, other_vec), other_labels))
        scores.sort(key=lambda item: item[0], reverse=True)
        votes: dict[str, float] = {}
        for sim, labels in scores[:k]:
            weight = max(sim, 0.0)
            for label in labels:
                votes[label] = votes.get(label, 0.0) + weight
        ranked = [label for label, _w in sorted(votes.items(), key=lambda item: item[1], reverse=True)]
        if ranked and ranked[0] in expected:
            top1_hits += 1
        hit3 = bool(set(ranked[:3]) & expected)
        if hit3:
            top3_hits += 1
        by_fitzpatrick.setdefault(fst, []).append(hit3)

    n = len(labeled)
    return {
        "evaluated_samples": n,
        "k": k,
        "top1_hit_rate": round(top1_hits / n, 4),
        "top3_hit_rate": round(top3_hits / n, 4),
        "fitzpatrick_top3_hit_rate": {
            tier: round(sum(hits) / len(hits), 4) for tier, hits in sorted(by_fitzpatrick.items())
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Comparison track registry & embedding k-NN evaluator.")
    parser.add_argument("--list-tracks", action="store_true", help="Print registered comparison tracks.")
    parser.add_argument("--manifest", type=Path, help="Path to Golden Test Set manifest JSON.")
    parser.add_argument(
        "--embeddings-json",
        type=Path,
        help="Path to JSON dict mapping sample_id -> pre-extracted float embedding vector.",
    )
    parser.add_argument("--k", type=int, default=3, help="Number of nearest neighbors.")
    args = parser.parse_args()

    if args.list_tracks or (not args.manifest and not args.embeddings_json):
        for track in TRACKS:
            print(f"[{track.track_id}] {track.name}")
            print(f"  Source: {track.repo_or_model}")
            print(f"  Role:   {track.role}")
            print(f"  Caveat: {track.caveat}\n")
        return 0

    if not args.manifest or not args.embeddings_json:
        parser.error("Provide both --manifest and --embeddings-json to run k-NN evaluation.")

    summary = evaluate_leave_one_out_knn(
        manifest_path=args.manifest,
        embeddings_json_path=args.embeddings_json,
        k=args.k,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
