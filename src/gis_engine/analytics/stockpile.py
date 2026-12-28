"""AI-04: find stockpiles on a DSM/DTM and measure volume above a base."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from gis_engine.analytics.grid import (
    cell_area_m2,
    cubic_metres_to_yards,
    label_mounds,
    local_ground,
    masked_elevation,
    polygon_from_mask,
    volume_above_base,
)
from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.io_utils import polygon_feature, write_csv, write_geojson, write_geotiff
from gis_engine.readers.raster import read_raster_array, read_raster_metadata


NAME = "Automated Stockpile Segmentation, Toe-Line & Volume Engine"


def run_stockpile_volumes(
    surface_path: Path | None,
    out_dir: Path,
    min_height: float = 0.6,
    base_elevation: float | None = None,
    density_t_per_m3: float | None = None,
) -> AnalyticResult:
    if surface_path is None:
        return skipped("AI-04", NAME, "No DSM or DTM was found for stockpile volumes.")
    meta = read_raster_metadata(surface_path)
    array, profile = read_raster_array(surface_path)
    if array.ndim == 3:
        return skipped("AI-04", NAME, "Stockpile volumes need a single-band elevation surface, not an RGB mosaic.")
    dem = masked_elevation(array, profile.get("nodata"))
    transform = profile["transform"]
    unit = meta.horizontal_unit_code
    area = cell_area_m2(transform, unit)
    warnings = []
    if unit not in {"m", "ft", "ftUS"}:
        warnings.append("Horizontal unit is unknown. Cell area was treated as square metres.")

    if base_elevation is not None:
        ground = np.full_like(dem, float(base_elevation))
        base_note = f"Used the user-supplied base elevation {base_elevation}."
    else:
        ground = local_ground(dem, size=21)
        base_note = "Base surface was estimated with a large median filter around each pile. A sloped yard can bias volume by several percent."
        warnings.append(base_note)

    height = dem - ground
    labels, count = label_mounds(height, min_height=min_height)
    rows = []
    features = []
    total_m3 = 0.0
    for idx in range(1, count + 1):
        mask = labels == idx
        vol = volume_above_base(dem, ground, area, mask)
        total_m3 += vol
        rows.append(
            {
                "pile_id": idx,
                "cells": int(mask.sum()),
                "area_m2": float(mask.sum() * area),
                "max_height": float(np.nanmax(height[mask])),
                "volume_m3": vol,
                "volume_yd3": cubic_metres_to_yards(vol),
                "tonnes_wet": None if density_t_per_m3 is None else vol * density_t_per_m3,
            }
        )
        ring = polygon_from_mask(mask, transform)
        if ring:
            features.append(polygon_feature(ring, rows[-1]))

    write_geotiff(out_dir / "stockpile_height.tif", np.nan_to_num(height, nan=-9999.0), transform, profile.get("crs"))
    write_geotiff(out_dir / "stockpile_labels.tif", labels.astype("int32"), transform, profile.get("crs"), nodata=0, dtype="int32")
    csv_path = write_csv(out_dir / "stockpile_volumes.csv", rows or [{"pile_id": 0, "volume_m3": 0}])
    geojson_path = write_geojson(out_dir / "stockpile_toes.geojson", features, meta.crs_name)

    metrics = {
        "pile_count": count,
        "total_volume_m3": total_m3,
        "total_volume_yd3": cubic_metres_to_yards(total_m3),
        "min_height": min_height,
        "cell_area_m2": area,
        "density_t_per_m3": density_t_per_m3,
    }
    if density_t_per_m3 is None:
        warnings.append("No material density was supplied, so tonnage was not computed.")
    else:
        metrics["total_tonnes_wet"] = total_m3 * density_t_per_m3

    return AnalyticResult(
        task_id="AI-04",
        name=NAME,
        status="ok",
        summary=f"Found {count} pile(s) with total volume {metrics['total_volume_yd3']:.2f} cubic yards above the assumed base.",
        metrics=metrics,
        assumptions=[
            base_note,
            f"A cell belongs to a pile when it stands at least {min_height} map units above the base.",
            "Toe polygons in this version are bounding outlines of the detected mound, not surveyed breaklines.",
            "Volume is the sum of (surface - base) * cell area. NoData cells are left out.",
            "No confidence interval is reported unless a later step supplies checkpoint RMSE and base-surface uncertainty.",
            "Trucks, conveyors, and brush left on the DSM inflate volume.",
        ],
        warnings=warnings,
        outputs={
            "height_tif": str(out_dir / "stockpile_height.tif"),
            "labels_tif": str(out_dir / "stockpile_labels.tif"),
            "volumes_csv": str(csv_path),
            "toes_geojson": str(geojson_path),
        },
        tables={"piles": rows},
    )
