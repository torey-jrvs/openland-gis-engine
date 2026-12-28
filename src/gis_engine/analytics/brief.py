"""AI-25: plain-English brief built only from computed results."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from gis_engine.analytics.result import AnalyticResult
from gis_engine.io_utils import write_json


NAME = "Plain-English Multi-Modal Executive & Engineer Brief Generator"


def run_brief(
    metadata_qa: dict[str, Any],
    results: list[AnalyticResult],
    out_dir: Path,
    source_files: list[str],
) -> AnalyticResult:
    lines = [
        "# Landgazzer survey brief",
        "",
        "This brief only repeats numbers that the engine computed from the files you provided.",
        "If a number is missing, the engine did not have the inputs to compute it.",
        "",
        "## Files read",
    ]
    for path in source_files:
        lines.append(f"- `{path}`")
    lines += ["", "## Metadata check (AI-01)", f"Status: **{metadata_qa.get('status', 'unknown')}**"]
    for conflict in metadata_qa.get("conflicts") or []:
        lines.append(f"- Conflict: {conflict['message']}")
    for item in metadata_qa.get("files") or []:
        if item["status"] != "pass":
            lines.append(f"- {item['file']}: {item['status']}")
            for flag in item.get("flags") or []:
                lines.append(f"  - {flag['message']}")

    lines += ["", "## Analytics"]
    for result in results:
        if result.task_id == "AI-25":
            continue
        lines.append(f"### {result.task_id} — {result.name}")
        lines.append(f"Status: {result.status}")
        lines.append(result.summary)
        if result.metrics:
            lines.append("")
            lines.append("Computed values:")
            for key, value in result.metrics.items():
                if key in {"diff"}:
                    continue
                if isinstance(value, float):
                    lines.append(f"- {key}: {value:.4f}")
                elif isinstance(value, (int, str, bool)) or value is None:
                    lines.append(f"- {key}: {value}")
        if result.assumptions:
            lines.append("")
            lines.append("Assumptions:")
            for assumption in result.assumptions:
                lines.append(f"- {assumption}")
        if result.warnings:
            lines.append("")
            lines.append("Warnings:")
            for warning in result.warnings:
                lines.append(f"- {warning}")
        lines.append("")

    lines += [
        "## What this brief is not",
        "- It is not a stamped survey certificate.",
        "- It does not invent RMSE, volumes, or compliance findings.",
        "- An engineer still has to review flags, toe lines, and permit limits.",
        "",
    ]
    md_path = out_dir / "brief.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    payload = {
        "task_id": "AI-25",
        "sources": source_files,
        "metadata_qa": metadata_qa,
        "results": [r.to_dict() for r in results if r.task_id != "AI-25"],
    }
    json_path = write_json(out_dir / "brief.json", payload)
    return AnalyticResult(
        task_id="AI-25",
        name=NAME,
        status="ok",
        summary="Wrote a plain-English brief from the computed task results.",
        metrics={"result_count": len(results)},
        assumptions=[
            "The brief quotes engine outputs and their assumptions. It does not add new measurements.",
        ],
        outputs={"brief_md": str(md_path), "brief_json": str(json_path)},
    )
