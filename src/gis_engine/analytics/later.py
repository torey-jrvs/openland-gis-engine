"""Working basic versions and tested stubs for priority 2 and 3 tasks."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from gis_engine.analytics.result import AnalyticResult, skipped, stub
from gis_engine.io_utils import write_csv, write_geojson
from gis_engine.readers.raster import read_raster_array, read_raster_metadata
from gis_engine.analytics.grid import masked_elevation


def run_breaklines(surface_path: Path | None, out_dir: Path) -> AnalyticResult:
    name = "3D Breakline, Contour & Scan-to-CAD / BIM Geometry Extractor"
    if surface_path is None:
        return skipped("AI-14", name, "Need an elevation surface to extract contours.")
    array, profile = read_raster_array(surface_path)
    if array.ndim == 3:
        return skipped("AI-14", name, "Contours need a single-band elevation raster.")
    dem = masked_elevation(array, profile.get("nodata"))
    finite = dem[np.isfinite(dem)]
    if finite.size == 0:
        return skipped("AI-14", name, "Elevation raster is empty.")
    levels = np.linspace(float(np.nanmin(finite)), float(np.nanmax(finite)), 6)[1:-1]
    features = []
    transform = profile["transform"]
    for level in levels:
        mask = np.isfinite(dem) & (dem >= level)
        # Boundary cells of the filled contour region.
        edge = mask & ~np.pad(mask[1:, :], ((0, 1), (0, 0)), constant_values=False)
        rows, cols = np.where(edge)
        for r, c in zip(rows[:: max(1, len(rows) // 200 or 1)], cols[:: max(1, len(cols) // 200 or 1)]):
            x, y = transform @ (c + 0.5, r + 0.5)
            features.append(
                {
                    "type": "Feature",
                    "properties": {"elevation": float(level)},
                    "geometry": {"type": "Point", "coordinates": [float(x), float(y)]},
                }
            )
    path = write_geojson(out_dir / "contour_samples.geojson", features)
    return AnalyticResult(
        task_id="AI-14",
        name=name,
        status="ok",
        summary=f"Sampled contour edges at {len(levels)} elevations. CAD breaklines and BIM solids are not extracted yet.",
        metrics={"contour_levels": [float(v) for v in levels], "sample_points": len(features)},
        assumptions=[
            "This basic version samples elevation-band edges. It does not fit curbs, pipes, or BIM solids.",
            "Smoothing without breaklines would round off engineered edges, so no smoothing is applied.",
        ],
        outputs={"contours_geojson": str(path)},
    )


def run_lab_edd(edd_csv: Path | None, out_dir: Path) -> AnalyticResult:
    name = "Environmental Lab EDD Validator & Censored-Data Trend Engine"
    if edd_csv is None or not Path(edd_csv).exists():
        return stub(
            "AI-19",
            name,
            "Lab EDD validation is registered. Provide a CSV with result, qualifier, and reporting_limit columns.",
            ["edd_csv"],
        )
    table = pd.read_csv(edd_csv)
    table.columns = [c.strip().lower() for c in table.columns]
    rows = []
    for _, row in table.iterrows():
        qualifier = str(row.get("qualifier", "")).upper()
        value = row.get("result")
        rl = row.get("reporting_limit", row.get("rl"))
        note = "detected"
        if qualifier in {"U", "ND", "<"} or (isinstance(value, str) and str(value).startswith("<")):
            note = "non_detect_preserved"
        elif qualifier == "J":
            note = "estimated"
        rows.append({**row.to_dict(), "engine_note": note, "replaced_with_zero": False})
    write_csv(out_dir / "edd_validated.csv", rows)
    nondetects = sum(1 for r in rows if r["engine_note"] == "non_detect_preserved")
    return AnalyticResult(
        task_id="AI-19",
        name=name,
        status="ok",
        summary=f"Read {len(rows)} lab rows and preserved {nondetects} non-detects. Trend tests are not run yet.",
        metrics={"row_count": len(rows), "non_detect_count": nondetects},
        assumptions=[
            "Non-detects are kept as non-detects. They are never replaced with zero.",
            "Kaplan-Meier / Mann-Kendall trend tests are not in this first version.",
        ],
        outputs={"validated_csv": str(out_dir / "edd_validated.csv")},
        tables={"edd": rows},
    )


def run_permit_stub() -> AnalyticResult:
    return stub(
        "AI-20",
        "Permit Condition & Spatial Setback Compliance Monitor",
        "Permit monitoring needs parsed permit limits and site boundary layers. Those feeds are not wired yet.",
        ["permit_table", "site_boundary", "activity_layers"],
    )


def run_crack_stub() -> AnalyticResult:
    return stub(
        "AI-17",
        "Pavement, Bridge Deck & Structural Crack / Delamination Inspector",
        "Crack mapping needs high-resolution orthomosaics and a trained segmentation model. Not in this first version.",
        ["orthomosaic", "optional_thermal"],
    )


def run_powerline_stub() -> AnalyticResult:
    return stub(
        "AI-18",
        "Overhead Powerline Clearance & Utility Paint-Mark Digitizer",
        "Wire fitting needs classified corridor LiDAR. Paint-mark digitizing needs a high-res orthomosaic.",
        ["lidar_corridor", "orthomosaic"],
    )


def run_scada_stub() -> AnalyticResult:
    return stub(
        "AI-22",
        "Industrial SCADA & Rotating-Asset Predictive Maintenance",
        "Predictive maintenance needs historian tags and failure labels. Later roadmap item.",
        ["scada_csv", "vibration", "cmms_labels"],
    )


def run_energy_stub() -> AnalyticResult:
    return stub(
        "AI-23",
        "Plant Energy Intensity, Peak Demand & Fleet Fuel Optimizer",
        "Energy optimization needs meter, tariff, and production logs. Later roadmap item.",
        ["meter_csv", "tariff", "production"],
    )


def run_subsurface_stub() -> AnalyticResult:
    return stub(
        "AI-24",
        "Subsurface 3D Geotech & Contamination Plume Interpolator",
        "3D subsurface models need boring logs and well chemistry. Later roadmap item.",
        ["borings", "wells", "lab_edd"],
    )
