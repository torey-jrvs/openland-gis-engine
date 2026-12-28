"""Thermal hotspot screening and optional gas-well fusion (AI-08, AI-16)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage

from gis_engine.analytics.grid import cell_area_m2
from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.constants import THERMAL_HOTSPOT_DELTA_C
from gis_engine.io_utils import write_csv, write_geotiff
from gis_engine.readers.raster import read_raster_metadata
from gis_engine.readers.thermal import load_thermal_celsius


def run_thermal_hotspots(
    thermal_path: Path | None,
    out_dir: Path,
    wells_csv: Path | None = None,
    delta: float = THERMAL_HOTSPOT_DELTA_C,
    task_id: str = "AI-08",
) -> AnalyticResult:
    name = (
        "Landfill Gas Wellhead Balance & Subsurface Fire Early Warning"
        if task_id == "AI-08"
        else "Solar Farm Thermal Anomaly & Inverter Power-Loss Mapper"
    )
    if thermal_path is None:
        return skipped(task_id, name, "No thermal raster or image was found.")
    array, meta, notes = load_thermal_celsius(thermal_path)
    if array is None:
        result = skipped(task_id, name, "Thermal photo metadata was read, but a temperature grid was not available.")
        result.warnings.extend(notes)
        result.metrics = {"metadata": meta.to_dict()}
        return result

    finite = array[np.isfinite(array)]
    if finite.size == 0:
        return skipped(task_id, name, "Thermal raster has no valid pixels.")
    median = float(np.median(finite))
    mad = float(np.median(np.abs(finite - median))) or 1.0
    threshold = median + max(delta, 3.0 * 1.4826 * mad)
    hot = np.isfinite(array) & (array >= threshold)
    labeled, count = ndimage.label(hot)
    rows = []
    for idx in range(1, count + 1):
        cells = labeled == idx
        rows.append(
            {
                "hotspot_id": idx,
                "cells": int(cells.sum()),
                "max_value": float(np.nanmax(array[cells])),
                "mean_value": float(np.nanmean(array[cells])),
            }
        )
    raster_meta = None
    try:
        raster_meta = read_raster_metadata(thermal_path)
        transform = None
        crs = None
        import rasterio

        with rasterio.open(thermal_path) as src:
            transform = src.transform
            crs = src.crs
        write_geotiff(out_dir / "thermal_hotspots.tif", hot.astype("uint8"), transform, crs, nodata=255, dtype="uint8")
        write_geotiff(out_dir / "thermal_celsius_or_raw.tif", np.nan_to_num(array, nan=-9999.0), transform, crs)
    except Exception:
        pass
    csv_path = write_csv(out_dir / "thermal_hotspots.csv", rows or [{"hotspot_id": 0, "cells": 0}])

    well_flags = []
    if wells_csv and Path(wells_csv).exists():
        wells = pd.read_csv(wells_csv)
        wells.columns = [c.strip().lower() for c in wells.columns]
        for _, row in wells.iterrows():
            flags = []
            o2 = row.get("o2")
            temp = row.get("temp_f", row.get("temp"))
            if pd.notna(o2) and float(o2) >= 5.0:
                flags.append("oxygen_high")
            if pd.notna(temp) and float(temp) >= 131.0:
                flags.append("temperature_high")
            if flags:
                well_flags.append({"well": row.get("well", row.get("id")), "flags": ",".join(flags), **row.to_dict()})
        if well_flags:
            write_csv(out_dir / "wellhead_flags.csv", well_flags)

    warnings = list(notes)
    if meta.emissivity is None:
        warnings.append("Emissivity was not tagged. Shiny metal can look falsely cool.")
    warnings.append("Midday sun can heat dark plastic and asphalt enough to look like a fire. Pre-dawn flights are preferred.")

    return AnalyticResult(
        task_id=task_id,
        name=name,
        status="ok",
        summary=f"Found {count} thermal hotspot patch(es) above {threshold:.2f} (median {median:.2f}).",
        metrics={
            "hotspot_count": count,
            "median": median,
            "mad": mad,
            "threshold": threshold,
            "delta_used": delta,
            "well_flag_count": len(well_flags),
            "units": meta.thermal_units,
            "conversion": meta.thermal_conversion,
        },
        assumptions=[
            "A hotspot is a pixel warmer than the scene median by a set delta, or by 3 robust standard deviations, whichever is larger.",
            "This is a screening flag for a person to review. It is not a confirmed subsurface fire or a failed solar diode.",
            "Absolute temperature is only as good as the radiometric conversion and emissivity.",
        ],
        warnings=warnings,
        outputs={
            "hotspots_csv": str(csv_path),
            "hotspots_tif": str(out_dir / "thermal_hotspots.tif"),
        },
        tables={"hotspots": rows, "wells": well_flags},
    )
