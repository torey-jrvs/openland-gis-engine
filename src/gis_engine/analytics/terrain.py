"""Slope, aspect, and over-steep flags used by landfill and drainage tasks."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from gis_engine.analytics.grid import aspect_degrees, cell_area_m2, masked_elevation, slope_degrees
from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.constants import DEFAULT_MAX_SLOPE_HV
from gis_engine.io_utils import write_geotiff
from gis_engine.readers.raster import read_raster_array, read_raster_metadata


def run_slope(surface_path: Path | None, out_dir: Path, max_hv: float = DEFAULT_MAX_SLOPE_HV) -> AnalyticResult:
    name = "Slope and steep-slope screening"
    if surface_path is None:
        return skipped("AI-07", name, "No elevation surface was found for slope.")
    meta = read_raster_metadata(surface_path)
    array, profile = read_raster_array(surface_path)
    if array.ndim == 3:
        return skipped("AI-07", name, "Slope needs a single-band elevation raster.")
    dem = masked_elevation(array, profile.get("nodata"))
    slope = slope_degrees(dem, profile["transform"])
    aspect = aspect_degrees(dem, profile["transform"])
    # 3H:1V means rise/run = 1/3, angle = arctan(1/3).
    limit_deg = float(np.degrees(np.arctan(1.0 / max_hv)))
    steep = np.isfinite(slope) & (slope > limit_deg)
    write_geotiff(out_dir / "slope_degrees.tif", np.nan_to_num(slope, nan=-9999.0), profile["transform"], profile.get("crs"))
    write_geotiff(out_dir / "aspect_degrees.tif", np.nan_to_num(aspect, nan=-9999.0), profile["transform"], profile.get("crs"))
    write_geotiff(out_dir / "steep_slope_mask.tif", steep.astype("uint8"), profile["transform"], profile.get("crs"), nodata=255, dtype="uint8")
    area = cell_area_m2(profile["transform"], meta.horizontal_unit_code)
    return AnalyticResult(
        task_id="AI-07",
        name=name,
        status="ok",
        summary=f"{int(steep.sum())} cells are steeper than {max_hv:.1f}H:1V ({limit_deg:.1f} degrees).",
        metrics={
            "max_slope_deg": float(np.nanmax(slope)),
            "median_slope_deg": float(np.nanmedian(slope)),
            "steep_cells": int(steep.sum()),
            "steep_area_m2": float(steep.sum() * area),
            "limit_hv": max_hv,
            "limit_deg": limit_deg,
        },
        assumptions=[
            "Slope is computed from the elevation grid with numpy gradients.",
            f"The default steep-slope flag is {max_hv}H:1V, the inventory example. The site permit may use another ratio.",
            "Tension-crack detection from imagery is not in this first version. Over-steep cells are the screening output.",
        ],
        outputs={
            "slope_tif": str(out_dir / "slope_degrees.tif"),
            "aspect_tif": str(out_dir / "aspect_degrees.tif"),
            "steep_mask_tif": str(out_dir / "steep_slope_mask.tif"),
        },
    )
