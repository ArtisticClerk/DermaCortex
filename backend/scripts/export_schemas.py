"""Export locked Pydantic JSON Schemas into data/golden_set and docs artifacts."""

from __future__ import annotations

import json
from pathlib import Path

from app.schemas import GoldenManifest, SkinTriageResult


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    manifest_schema_path = repo_root / "data" / "golden_set" / "manifest.schema.json"
    result_schema_path = repo_root / "docs" / "skin_triage_result.schema.json"

    manifest_schema_path.parent.mkdir(parents=True, exist_ok=True)
    result_schema_path.parent.mkdir(parents=True, exist_ok=True)

    manifest_schema_path.write_text(
        json.dumps(GoldenManifest.model_json_schema(), indent=2) + "\n",
        encoding="utf-8",
    )
    result_schema_path.write_text(
        json.dumps(SkinTriageResult.model_json_schema(), indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {manifest_schema_path}")
    print(f"Wrote {result_schema_path}")


if __name__ == "__main__":
    main()
