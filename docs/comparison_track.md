# Side-by-Side Comparison Track: Foundation Models & Open-Source Benchmarks

This POC ships a clean two-step **VLM pipeline** first (easy to validate on real smartphone images and diverse Fitzpatrick IV–VI tones), while keeping an explicit evaluation track for three research references you identified.

## 1. Track Summary

| Track | Source | Strength | Key Caveat / License | Integration Plan |
| --- | --- | --- | --- | --- |
| **A. Primary POC (Implemented)** | Two-step VLM via OpenAI-compatible REST (`Gemini Flash` / `GPT-4.1-mini` / `Ollama Qwen-VL`) | Handles messy smartphone lighting, combines image + user context chips, returns strict Pydantic JSON | Prompt sensitivity; must measure invalid-photo rejection & red-flag recall on Golden Test Set | Active in `backend/app/pipeline.py` |
| **B. Visual Embedding Track** | `Google-Health/derm-foundation` (`google/derm-foundation` on HF) | High-signal 6,144-d dermatology visual embeddings trained on large-scale skin image data | Gated HF access + Health AI Developer Foundations license (code Apache 2.0, weights restricted). Takes serialized `tf.train.Example` (`"image/encoded"`). **Note:** Google marks Derm Foundation as legacy and also recommends evaluating newer MedSigLIP embeddings for greenfield work. | Linear-probe / k-NN baseline interface defined in `backend/scripts/compare_embeddings.py` |
| **C. Clinical Photo Benchmark & Taxonomy** | `SuperDerm/SuperDerm-Release` (`SuperDerm-424K`) | 214-diagnosis taxonomy, quality tiers, and open-ended community scorer focused on clinical photos (not just dermoscopy) | Align mappings carefully so consumer-facing labels remain educational & within our 15-bucket scope | Map Golden Test Set ground-truth labels -> SuperDerm IDs to run community scorer side-by-side |
| **D. Classical CV & RAG Reference** | `Malek-logh/Multimodal-AI-Dermatological-Diagnosis-System` | OpenCV hair-artifact removal, K-means segmentation, border scoring, FAISS abstract RAG | Heavy dependencies; dermoscopic preprocessing (hair removal/K-means) can distort diffuse smartphone rashes (eczema, hives, hyperpigmentation) | Do **not** clone blindly into production; only test optional OpenCV preprocessing or curated dermatology RAG citations on the Golden Test Set if Step 1 misses visual features |

## 2. Fair Head-to-Head Evaluation Protocol

Run every candidate against the **same 30–50 image Golden Test Set** (`data/golden_set/manifest.json`) with identical splits:

1. **Primary metrics (safety-critical):**
   - Invalid-photo rejection accuracy (15% blurry/dark/non-skin slice)
   - Red-flag recall (urgent cases never downgraded)
   - JSON schema validity rate (target 100%)
2. **Quality metrics (stratified by Fitzpatrick I–III vs. IV–VI):**
   - Top-3 consideration hit rate against ground truth
   - Objective visual feature completeness (rubric check in Phase 6 clinician review)
   - False-reassurance rate on `urgent_evaluation_lesion` cases
3. **Operational metrics:**
   - Median/p95 latency per scan
   - Cost per scan (API tokens vs. GPU hosting)
   - Memory/bundle footprint

## 3. Running the Comparison Harness

The harness in `backend/scripts/compare_embeddings.py` evaluates any registered predictor/embedding backend against the manifest and emits side-by-side metrics JSON:

```bash
cd backend
source .venv/bin/activate
# Run baseline mock/VLM report first:
python -m scripts.run_benchmark --generate-smoke --output benchmark_reports/vlm_smoke.json
# Inspect available comparison tracks and protocol requirements:
python -m scripts.compare_embeddings --list-tracks
```

To plug in real `google/derm-foundation` embeddings once you accept the Hugging Face terms and install optional ML extras (`tensorflow`, `huggingface_hub`, `scikit-learn`) in a **separate** experiment venv:
1. Extract 6,144-d vectors using `tf.train.Example` with `"image/encoded"` bytes.
2. Save `{sample_id: [float, ...]}` to a JSON file (gitignored — keeps NumPy/TensorFlow out of the thin serving container).
3. Pass `--embeddings-json path/to/derm_foundation.json --manifest ../data/golden_set/manifest.json` to `scripts.compare_embeddings` to run leave-one-out cosine k-NN top-1 and top-3 accuracy stratified by Fitzpatrick tier without pulling TensorFlow into the thin FastAPI serving container.
