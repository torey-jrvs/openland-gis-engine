"""Write a plain-English Markdown report for a pipeline run."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_markdown_report(path: Path, payload: dict[str, Any]) -> Path:
    lines = [
        "# GIS AI Engine report",
        "",
        f"Input: `{payload.get('input')}`",
        "",
        "This report lists what was read, what metadata looks risky, and which analytics ran.",
        "Accuracy numbers appear only when they were computed from checkpoints or file tags.",
        "",
        "## Detected files",
    ]
    for item in payload.get("detections") or []:
        lines.append(
            f"- `{item['path']}` → {item['sensor_family']} / {item['product_type']}"
        )
    qa = payload.get("ingest_qa") or {}
    lines += ["", "## Ingest QA", f"Status: **{qa.get('status', 'unknown')}**"]
    for conflict in qa.get("conflicts") or []:
        lines.append(f"- {conflict['message']}")
    lines += ["", "## Task results"]
    for result in payload.get("results") or []:
        lines.append(f"### {result['task_id']} {result['name']}")
        lines.append(f"- Status: {result['status']}")
        lines.append(f"- {result['summary']}")
        for warning in result.get("warnings") or []:
            lines.append(f"- Warning: {warning}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
