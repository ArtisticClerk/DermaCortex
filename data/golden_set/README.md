# Golden Test Set (Phase 2)

Target benchmark size: **30–50 anonymized clinical / smartphone photographs** before optimizing prompts or comparing models.

## Target Composition

- **~50% clear shots** (well-lit, focused, representative lesions across the 12 target categories + `normal_skin` + `urgent_evaluation_lesion`)
- **~35% messy lighting / angled smartphone shots** (warm indoor bulbs, flash glare, slight skew, body hair, varied backgrounds)
- **~15% invalid / blurry / dark / non-skin shots** (verifies the Step 1 quality & rejection gate)
- **Skin-tone representation:** Prioritize **Fitzpatrick IV–VI** alongside I–III so darker skin tone erythema/pigment shifts are explicitly measured rather than averaged away.

## Recommended Public Research Sources

1. **SCIN (`google-research-datasets/scin`)** — Public GCS bucket `gs://dx-scin-public-data/dataset/` (`scin_cases.csv`, `scin_labels.csv`, `images/`). Best match for crowdsourced smartphone photos with estimated Fitzpatrick/Monk skin tones. Use `backend/scripts/prepare_scin.py --dry-run` to inspect candidates first.
2. **BCN20000 / DERM12345** — Use selectively for unusual/changing lesion escalation testing, noting that dermoscopy photos differ heavily from casual smartphone lighting.
3. **SuperDerm-424K (`SuperDerm/SuperDerm-Release`)** — Useful clinical-photo taxonomy and quality-tier cross-check (optional `superderm_label_hint` field in `manifest.json`).

## Files

- `manifest.schema.json` — Exported JSON Schema from `app.schemas.GoldenManifest`.
- `manifest.example.json` — 6 illustrative entries showing all 3 mix buckets (`clear`, `messy_lighting_angle`, `invalid_blurry`), Fitzpatrick tagging, and red-flag expectations.
- `images/` — Local image drop zone (gitignored except `.gitkeep`). **Never commit real patient photos or restricted dataset images to git.**

## Running Your Benchmark

Copy `manifest.example.json` to `manifest.json`, replace paths with your curated images, and run:

```bash
cd backend && source .venv/bin/activate
python -m scripts.run_benchmark --manifest ../data/golden_set/manifest.json
```
