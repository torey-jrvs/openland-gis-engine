"""Quarry helpers: blast-face slope screening and production reconciliation."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from gis_engine.analytics.result import AnalyticResult, skipped, stub
from gis_engine.analytics.terrain import run_slope
from gis_engine.io_utils import write_csv


def run_blast_bench(surface_path: Path | None, out_dir: Path) -> AnalyticResult:
    name = "Quarry Blast Bench Burden & Muckpile Fragmentation Analyzer"
    if surface_path is None:
        return skipped("AI-10", name, "No elevation surface was found for bench screening.")
    slope = run_slope(surface_path, out_dir, max_hv=0.5)  # steep faces, about 63 degrees / 0.5H:1V
    if slope.status != "ok":
        return slope
    return AnalyticResult(
        task_id="AI-10",
        name=name,
        status="ok",
        summary=(
            f"Flagged {slope.metrics.get('steep_cells')} very steep cells as possible bench faces. "
            "Rock-size P50/P80 is not computed in this version."
        ),
        metrics={
            **slope.metrics,
            "fragmentation_implemented": False,
        },
        assumptions=[
            "Nadir elevation grids miss overhangs. Oblique photos or LiDAR are needed for true burden.",
            "This first version only maps very steep cells as a face proxy.",
            "Fragmentation sizing needs a scale object and a rock-outline model. That part is still a stub.",
        ],
        warnings=["Do not use this map for flyrock burden design."],
        outputs=slope.outputs,
    )


def run_reconciliation(
    volumes_csv: Path | None,
    tickets_csv: Path | None,
    belt_csv: Path | None,
    out_dir: Path,
) -> AnalyticResult:
    name = "Quarry Production Reconciliation (Drone vs. Belt Scale vs. Sales)"
    if volumes_csv is None or not Path(volumes_csv).exists():
        return skipped("AI-11", name, "Need a drone volume-change CSV plus optional belt-scale and ticket CSVs.")
    volumes = pd.read_csv(volumes_csv)
    metrics = {"drone_rows": int(len(volumes))}
    warnings = []
    vol_col = next((c for c in volumes.columns if "yd3" in c.lower() or "volume" in c.lower()), None)
    drone_total = float(pd.to_numeric(volumes[vol_col], errors="coerce").sum()) if vol_col else None
    metrics["drone_volume_sum"] = drone_total

    def _sum(path: Path | None, label: str) -> float | None:
        if path is None or not Path(path).exists():
            warnings.append(f"No {label} CSV was provided.")
            return None
        table = pd.read_csv(path)
        col = next((c for c in table.columns if c.lower() in {"tons", "tonnes", "net_tons", "net", "tph_total"}), None)
        if not col:
            warnings.append(f"{label} CSV has no tons column.")
            return None
        return float(pd.to_numeric(table[col], errors="coerce").sum())

    tickets = _sum(tickets_csv, "scale ticket")
    belt = _sum(belt_csv, "belt scale")
    metrics["ticket_tons"] = tickets
    metrics["belt_tons"] = belt
    rows = [{"source": "drone_volume", "value": drone_total, "unit": vol_col}]
    if tickets is not None:
        rows.append({"source": "tickets", "value": tickets, "unit": "tons"})
    if belt is not None:
        rows.append({"source": "belt", "value": belt, "unit": "tons"})
    if tickets is not None and belt is not None and belt != 0:
        metrics["ticket_vs_belt_percent"] = 100.0 * (tickets - belt) / belt
    write_csv(out_dir / "reconciliation.csv", rows)
    return AnalyticResult(
        task_id="AI-11",
        name=name,
        status="ok",
        summary="Built a reconciliation table from the CSVs that were supplied. Density was not invented.",
        metrics=metrics,
        assumptions=[
            "Drone volumes stay in volume units unless the user also supplies a density.",
            "Ticket and belt totals are simple sums. Moisture, tare drift, and time-window matching are not automatic yet.",
        ],
        warnings=warnings,
        outputs={"reconciliation_csv": str(out_dir / "reconciliation.csv")},
        tables={"sources": rows},
    )
