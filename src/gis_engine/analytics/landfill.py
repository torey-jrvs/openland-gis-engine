"""Landfill wedge analytics: airspace, cover thickness, settlement."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from gis_engine.analytics.grid import (
    align_to,
    cell_area_m2,
    cubic_metres_to_yards,
    cut_fill,
    masked_elevation,
)
from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.constants import DAILY_COVER_INCHES, INTERMEDIATE_COVER_INCHES
from gis_engine.io_utils import write_csv, write_geotiff
from gis_engine.readers.raster import read_raster_array, read_raster_metadata


def _load_pair(path_a: Path, path_b: Path):
    a, pa = read_raster_array(path_a)
    b, pb = read_raster_array(path_b)
    if a.ndim == 3:
        a = a[0]
    if b.ndim == 3:
        b = b[0]
    a = masked_elevation(a, pa.get("nodata"))
    b = masked_elevation(b, pb.get("nodata"))
    if a.shape != b.shape or pa["transform"] != pb["transform"]:
        b = align_to(b, pb, {**pa, "height": a.shape[0], "width": a.shape[1]})
        pb = pa
    return a, b, pa


def run_airspace(
    current_path: Path | None,
    final_grade_path: Path | None,
    out_dir: Path,
    tickets_csv: Path | None = None,
) -> AnalyticResult:
    name = "Landfill Airspace Burn, Compaction Density & Life Forecast"
    if current_path is None or final_grade_path is None:
        return skipped(
            "AI-05",
            name,
            "Airspace needs the current landfill surface and the permitted final-grade surface.",
        )
    current, final, profile = _load_pair(current_path, final_grade_path)
    meta = read_raster_metadata(current_path)
    area = cell_area_m2(profile["transform"], meta.horizontal_unit_code)
    remaining = np.where(np.isfinite(current) & np.isfinite(final), final - current, np.nan)
    remaining_pos = np.where(remaining > 0, remaining, 0.0)
    remaining_m3 = float(np.nansum(remaining_pos) * area)
    overfill = np.where(remaining < 0, -remaining, 0.0)
    overfill_m3 = float(np.nansum(overfill) * area)
    write_geotiff(out_dir / "airspace_remaining.tif", np.nan_to_num(remaining, nan=-9999.0), profile["transform"], profile.get("crs"))

    metrics = {
        "remaining_m3": remaining_m3,
        "remaining_yd3": cubic_metres_to_yards(remaining_m3),
        "overfill_m3": overfill_m3,
        "overfill_yd3": cubic_metres_to_yards(overfill_m3),
        "cell_area_m2": area,
    }
    warnings = [
        "Temporary cover-soil piles sitting on trash reduce remaining airspace unless they are excluded.",
        "Life forecast is omitted unless a fill rate is supplied. None was invented.",
    ]
    assumptions = [
        "Remaining airspace is the volume between the current surface and the permitted final grade, counting only cells where final grade is higher.",
        "Both surfaces must share the same horizontal and vertical datum. AI-01 flags mismatches; this step does not silently convert geoids.",
    ]

    if tickets_csv and Path(tickets_csv).exists():
        tickets = pd.read_csv(tickets_csv)
        tons_col = next((c for c in tickets.columns if c.lower() in {"tons", "tonnes", "net_tons", "net"}), None)
        if tons_col:
            tons = float(pd.to_numeric(tickets[tons_col], errors="coerce").sum())
            metrics["ticket_tons"] = tons
            assumptions.append("Ticket tons were summed from the supplied CSV. Time windows were not auto-matched to the flight.")
        else:
            warnings.append("Scale ticket CSV had no tons column.")

    return AnalyticResult(
        task_id="AI-05",
        name=name,
        status="ok",
        summary=f"Remaining airspace is {metrics['remaining_yd3']:.2f} cubic yards under the supplied final grade.",
        metrics=metrics,
        assumptions=assumptions,
        warnings=warnings,
        outputs={"remaining_tif": str(out_dir / "airspace_remaining.tif")},
    )


def run_cover_thickness(
    before_path: Path | None,
    after_path: Path | None,
    out_dir: Path,
    cover_type: str = "daily",
    settlement_m: float = 0.0,
) -> AnalyticResult:
    name = "Landfill Daily & Intermediate Cover Thickness Compliance"
    if before_path is None or after_path is None:
        return skipped("AI-06", name, "Cover thickness needs two elevation surveys: before cover and after cover.")
    before, after, profile = _load_pair(before_path, after_path)
    meta = read_raster_metadata(after_path)
    thickness = after - before + settlement_m
    inches = thickness * (100.0 / 2.54) if meta.horizontal_unit_code == "m" or meta.horizontal_unit_code is None else thickness * 12.0
    # If CRS is metres, elevation is assumed metres. If feet, convert feet to inches.
    if meta.horizontal_unit_code in {"ft", "ftUS"}:
        inches = thickness * 12.0
        unit_note = "Elevation units were treated as feet because the CRS uses feet."
    else:
        inches = thickness * (100.0 / 2.54)
        unit_note = "Elevation units were treated as metres."

    limit = DAILY_COVER_INCHES if cover_type == "daily" else INTERMEDIATE_COVER_INCHES
    thin = np.isfinite(inches) & (inches < limit)
    write_geotiff(out_dir / "cover_thickness_in.tif", np.nan_to_num(inches, nan=-9999.0), profile["transform"], profile.get("crs"))
    write_geotiff(out_dir / "thin_cover_mask.tif", thin.astype("uint8"), profile["transform"], profile.get("crs"), nodata=255, dtype="uint8")
    metrics = {
        "cover_type": cover_type,
        "limit_inches": limit,
        "median_thickness_in": float(np.nanmedian(inches)),
        "thin_cell_count": int(thin.sum()),
        "thin_fraction": float(thin.mean()) if thin.size else 0.0,
        "settlement_m_applied": settlement_m,
    }
    return AnalyticResult(
        task_id="AI-06",
        name=name,
        status="ok",
        summary=f"{metrics['thin_cell_count']} cells are thinner than the {limit:.0f}-inch {cover_type} cover flag.",
        metrics=metrics,
        assumptions=[
            unit_note,
            "Cover thickness is later elevation minus earlier elevation, plus any settlement allowance the user typed in.",
            f"Default flags are {DAILY_COVER_INCHES} inches daily and {INTERMEDIATE_COVER_INCHES} inches intermediate, from the inventory. The site permit may differ.",
            "Overnight trash settlement can look like missing cover. If settlement_m is 0, no settlement was modeled.",
            "This is a screening map, not a CalRecycle compliance determination.",
        ],
        warnings=["Vertical accuracy must be checked before treating a 2-inch deficit as real."],
        outputs={
            "thickness_tif": str(out_dir / "cover_thickness_in.tif"),
            "thin_mask_tif": str(out_dir / "thin_cover_mask.tif"),
        },
    )


def run_change_detection(
    before_path: Path | None,
    after_path: Path | None,
    out_dir: Path,
    task_id: str = "AI-07",
) -> AnalyticResult:
    name = "Differential Settlement, Side-Slope & Tension-Crack Monitor"
    if before_path is None or after_path is None:
        return skipped(task_id, name, "Change detection needs two elevation surfaces from different dates.")
    before, after, profile = _load_pair(before_path, after_path)
    meta = read_raster_metadata(after_path)
    area = cell_area_m2(profile["transform"], meta.horizontal_unit_code)
    stats = cut_fill(before, after, area)
    diff = stats.pop("diff")
    write_geotiff(out_dir / "elevation_change.tif", np.nan_to_num(diff, nan=-9999.0), profile["transform"], profile.get("crs"))
    settlement = np.where(np.isfinite(diff) & (diff < 0), -diff, 0.0)
    metrics = {
        **{k: v for k, v in stats.items()},
        "max_settlement": float(np.nanmax(settlement)) if np.isfinite(settlement).any() else None,
        "mean_settlement_where_down": float(np.nanmean(np.where(diff < 0, -diff, np.nan))) if np.any(diff < 0) else 0.0,
    }
    return AnalyticResult(
        task_id=task_id,
        name=name if task_id == "AI-07" else "Cut/fill change detection",
        status="ok",
        summary=(
            f"Cut {metrics['cut_yd3']:.2f} yd³, fill {metrics['fill_yd3']:.2f} yd³, "
            f"net {metrics['net_yd3']:.2f} yd³ between the two surfaces."
        ),
        metrics=metrics,
        assumptions=[
            "Positive change means the later surface is higher.",
            "Cells that are NoData on either date are left out.",
            "If the two rasters used different grids, the later one was resampled onto the earlier grid.",
            "Vegetation growth on a photogrammetry DSM can hide real settlement.",
        ],
        outputs={"change_tif": str(out_dir / "elevation_change.tif")},
    )


def run_cut_fill_task(before_path: Path | None, after_path: Path | None, out_dir: Path) -> AnalyticResult:
    result = run_change_detection(before_path, after_path, out_dir, task_id="AI-15")
    result.name = "Construction Cut/Fill Mass Haul & As-Built Design Deviation"
    if result.status == "ok":
        result.assumptions.append(
            "This first version compares two surfaces. Design offsets for pavement thickness and shrinkage are not applied unless the user already baked them into the rasters."
        )
    return result
