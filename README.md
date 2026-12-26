# DermaCortex Triage PWA

A privacy-first, mobile/iPad/desktop Vision-Language Model (VLM) skin triage Progressive Web App (PWA) framed for **visual skin observations and educational considerations** (non-diagnostic), designed with India CDSCO Medical Device Rules awareness and DPDP privacy-by-design defaults.

## Scope & Positioning

- **Intended use:** Structured visual observation across **16 locked buckets** (**11 common patterns** + **3 urgent-check lesion patterns: BCC-like, SCC-like, melanoma-like** + `normal_skin` + `other_unclear` with anti-force-fitting prompt guardrails), deterministic red-flag escalation, and dermatologist visit preparation.
- **Not a medical device claim:** Never diagnoses conditions, confirms malignancy/benignity, or prescribes medications or dosages. Hard-coded red-flag rules (`active_bleeding`, `systemic_fever`, `airway_face_swelling`, `spreading_warmth_swelling`, `painful_blistering`, `possible_secondary_infection`, `unusual_or_changing_lesion`) remain enforced deterministically even though `urgent_evaluation_lesion` and `seborrheic_dermatitis` were removed from the classification buckets.
- **Fast Standard-tier two-tier routing:** `gemini-3.5-flash-lite` runs Step 1 (quality/glare/reject gate + objective features + `visible_body_region`); non-rejected cases escalate to `gemini-4-hydrogen` with the resized JPEG attached for Step 2 verification and synthesis. Use `VLM_SERVICE_TIER=flex` only for offline batch benchmarks (50% cheaper, queued latency).
- **Privacy-by-design:** Uploaded photos are resized client-side (max 1024 px JPEG), EXIF-stripped and processed strictly in memory server-side, and discarded immediately after inference.

## Repository Layout

- `docs/phase1_regulatory_scope.md` — Locked 13-bucket taxonomy, positioning, wording guardrails, and DPDP/CDSCO framing.
- `docs/comparison_track.md` — Side-by-side plan for `MedSigLIP` / `Derm Foundation`, `SuperDerm-424K`, and `Malek-logh`.
- `data/golden_set/` — Benchmark schema, example manifest, and gitignored image/dataset folders.
- `backend/` — FastAPI server (mounts API at both `/` and `/api/*` and serves `frontend/dist` when built), locked Pydantic v2 schemas, deterministic safety layer, OpenAI-compatible VLM adapter (`json_schema` / `json_object`, `standard` / `flex` / `priority`, `429`/`503` backoff with spend-cap fail-fast), checkpointed benchmark CLI, and SCIN prep scripts.
- `frontend/` — React + Vite + Tailwind CSS + `vite-plugin-pwa` 4-screen responsive PWA with **Take Photo** (rear camera on phone/iPad), **Photo Library**, and **Browse Files / drag-and-drop**, adaptive light/dark theme, interactive dermatologist checklist, and copy/save-`.txt` doctor summary.
- `Dockerfile` — Multi-stage single-origin production image (builds `frontend/dist` and serves API + installable PWA from FastAPI on `$PORT`).

## Quickstart

### 1. Zero-Key Local Quickstart (No API Key Required)

No `.env` or API key is needed to run the full 4-screen PWA + FastAPI pipeline end-to-end — without keys, the backend automatically runs in deterministic offline `mock` mode.

To run live inference, copy `.env.example` to `.env` (or set server-side secrets on Render/Fly.io/Railway/Cloud Run — **never commit keys to Git**):
- **Default through `2026-12-31` UTC (Path B — Anthropic):** Set `ANTHROPIC_API_KEY` (`ANTHROPIC_ENABLED=true`, `claude-haiku-5-5` → `claude-opus-5-6`, prompt-cached).
- **Automatic fallback from `2027-01-01` UTC (Path A — Gemini):** Set `VLM_PROVIDER=openai_compatible` and `VLM_API_KEY` (`gemini-3.5-flash-lite` → `gemini-4-hydrogen`, `VLM_SERVICE_TIER=standard` for fast interactive responses; use `flex` for 50%-off evals).

*Model comparison summary (120 blind clinical ISIC photos):* Through December 31, 2026, DermaCortex defaults to Anthropic with a dedicated calibrated profile (`ANTHROPIC_PROFILE`: `claude-haiku-5-5` → `claude-opus-5-6`, **`98.3%` any-urgent cancer recall / `81.7%` exact Top-1 / `100%` urgent banner**, cutting benign any-urgent false alarms from **`95.0%` → `46.7%`** for **`75.8%` any-urgent balanced accuracy**, `~14s`, `~$0.023`/scan) before automatically reverting on January 1, 2027 to Gemini with its separate frozen profile (`GEMINI_PROFILE`: `gemini-3.5-flash-lite` → `gemini-4-hydrogen`, `82.3%` Top-1 balanced accuracy, `65.0%` any-urgent balanced accuracy, `~$0.0104`/scan).

### 2. Run Locally as a Unified PWA (Single Origin)

```bash
cd frontend && npm ci && npm run build
cd ../backend && python3.13 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` (or test over HTTPS on Android/iPhone/iPad via Render/Fly.io/Railway using `Dockerfile` so camera capture & PWA install work natively).

### 3. Tests & Benchmarks

```bash
cd backend && source .venv/bin/activate
pytest -v
ruff check .
# Offline smoke test:
VLM_PROVIDER=mock python -m scripts.run_benchmark --generate-smoke
# Live resumable benchmark (optional Flex 50% off):
python -m scripts.run_benchmark \
  --manifest ../data/golden_set/eval_250_all15_manifest.json \
  --service-tier flex --concurrency 5 --resume \
  --output benchmark_reports/eval_report.json
```

### 4. Production Container Build (Render / Fly.io / Railway / Cloud Run)

```bash
docker build -t dermacortex-pwa .
docker run --rm -p 8000:8000 --env-file .env dermacortex-pwa
```
