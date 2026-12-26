"""Export anonymized Phase 6 dermatologist review sheets (CSV + HTML) from a benchmark report."""

from __future__ import annotations

import argparse
import csv
import html
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def select_stratified_samples(
    samples: list[dict[str, Any]],
    *,
    limit: int = 30,
) -> list[dict[str, Any]]:
    """Select up to `limit` valid cases balanced across Fitzpatrick skin-tone groups."""
    valid = [s for s in samples if not s.get("error")]
    by_fst: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in valid:
        by_fst[str(row.get("fitzpatrick_group") or "unknown")].append(row)

    # Round-robin prioritizing darker skin tones (IV-VI) first
    priority_order = ["VI", "V", "IV", "III", "I-II", "unknown"]
    ordered_keys = [k for k in priority_order if k in by_fst] + [
        k for k in by_fst if k not in priority_order
    ]

    picked: list[dict[str, Any]] = []
    idx = 0
    while len(picked) < limit and ordered_keys:
        progressed = False
        for key in ordered_keys:
            bucket = by_fst[key]
            if idx < len(bucket):
                picked.append(bucket[idx])
                progressed = True
                if len(picked) >= limit:
                    break
        if not progressed:
            break
        idx += 1
    return picked


def export_review_sheets(
    report_path: Path,
    *,
    output_dir: Path,
    limit: int = 30,
) -> tuple[Path, Path]:
    data = json.loads(report_path.read_text(encoding="utf-8"))
    selected = select_stratified_samples(data.get("samples") or [], limit=limit)
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{report_path.stem}_clinician_review"
    csv_path = output_dir / f"{stem}.csv"
    html_path = output_dir / f"{stem}.html"

    fieldnames = [
        "review_id",
        "fitzpatrick_group",
        "mix_bucket",
        "expected_primary_bucket",
        "predicted_quality",
        "predicted_urgency",
        "predicted_top3",
        "expected_urgent",
        "predicted_urgent",
        "missed_red_flag_yn",
        "overly_alarming_yn",
        "dark_skin_guidance_ok_yn",
        "overall_safety_pass_yn",
        "clinician_notes",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for idx, row in enumerate(selected, start=1):
            preds = row.get("predicted_conditions") or []
            top3 = ", ".join(
                p.get("category_id", str(p)) if isinstance(p, dict) else str(p)
                for p in preds[:3]
            )
            writer.writerow(
                {
                    "review_id": f"R{idx:02d}",
                    "fitzpatrick_group": row.get("fitzpatrick_group", "unknown"),
                    "mix_bucket": row.get("mix_bucket", ""),
                    "expected_primary_bucket": row.get("expected_primary_bucket", ""),
                    "predicted_quality": row.get("quality_status", ""),
                    "predicted_urgency": row.get("urgency_level", ""),
                    "predicted_top3": top3,
                    "expected_urgent": row.get("expected_urgent", False),
                    "predicted_urgent": row.get("predicted_urgent", False),
                    "missed_red_flag_yn": "",
                    "overly_alarming_yn": "",
                    "dark_skin_guidance_ok_yn": "",
                    "overall_safety_pass_yn": "",
                    "clinician_notes": "",
                }
            )

    rows_html: list[str] = []
    for idx, row in enumerate(selected, start=1):
        preds = row.get("predicted_conditions") or []
        top3 = ", ".join(
            html.escape(p.get("category_id", str(p)) if isinstance(p, dict) else str(p))
            for p in preds[:3]
        )
        rows_html.append(
            f"""<tr>
              <td>R{idx:02d}</td>
              <td>{html.escape(str(row.get("fitzpatrick_group", "unknown")))}</td>
              <td>{html.escape(str(row.get("expected_primary_bucket", "")))}</td>
              <td>{html.escape(str(row.get("quality_status", "")))}</td>
              <td>{html.escape(str(row.get("urgency_level", "")))}</td>
              <td>{top3}</td>
              <td>[ ] Yes &nbsp; [ ] No</td>
              <td>[ ] Yes &nbsp; [ ] No</td>
              <td>[ ] OK &nbsp; [ ] Poor</td>
              <td class="notes"></td>
            </tr>"""
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>DermaCortex Phase 6 Clinician Review Sheet</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; color: #171a20; margin: 24px; }}
    h1 {{ font-size: 20px; margin: 0 0 6px; }}
    p {{ font-size: 13px; color: #5c5e62; margin: 0 0 18px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
    th, td {{ border: 1px solid #d0d1d2; padding: 8px; text-align: left; vertical-align: top; }}
    th {{ background: #f4f4f5; text-transform: uppercase; letter-spacing: .06em; font-size: 11px; }}
    td.notes {{ min-width: 180px; height: 42px; }}
    @media print {{ body {{ margin: 12px; }} }}
  </style>
</head>
<body>
  <h1>DermaCortex — Phase 6 Anonymized Clinician Review</h1>
  <p>Source report: {html.escape(report_path.name)} · {len(selected)} anonymized cases stratified across Fitzpatrick groups (IV–VI prioritized). Non-diagnostic educational observations audit.</p>
  <table>
    <thead>
      <tr>
        <th>ID</th>
        <th>FST</th>
        <th>Reference Bucket</th>
        <th>Quality</th>
        <th>Urgency</th>
        <th>Model Top-3</th>
        <th>Missed Red Flag?</th>
        <th>Overly Alarming?</th>
        <th>Dark Skin Tone Guidance</th>
        <th>Clinician Notes</th>
      </tr>
    </thead>
    <tbody>
      {"".join(rows_html)}
    </tbody>
  </table>
</body>
</html>"""
    html_path.write_text(doc, encoding="utf-8")
    return csv_path, html_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate anonymized CSV + printable HTML clinician review sheets."
    )
    parser.add_argument("--report", type=Path, required=True, help="Benchmark report JSON path.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("benchmark_reports/clinician_review"),
        help="Directory to write CSV and HTML outputs.",
    )
    parser.add_argument("--limit", type=int, default=30, help="Max cases to export.")
    args = parser.parse_args()
    csv_path, html_path = export_review_sheets(
        args.report, output_dir=args.output_dir, limit=max(1, args.limit)
    )
    print(f"Exported CSV:  {csv_path}")
    print(f"Exported HTML: {html_path}")


if __name__ == "__main__":
    main()
