"""AI-12: fill pits, D8 flow, accumulation, ponding, and a simple stage-storage table."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from heapq import heappop, heappush

from gis_engine.analytics.grid import cell_area_m2, cubic_metres_to_yards, masked_elevation
from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.io_utils import write_csv, write_geotiff
from gis_engine.readers.raster import read_raster_array, read_raster_metadata


NAME = "Stormwater Watershed, Drainage Path & Basin Siltation Engine"

# D8 neighbour offsets: E, SE, S, SW, W, NW, N, NE
D8 = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)]


def fill_depressions(dem: np.ndarray) -> np.ndarray:
    """Priority-flood fill so every cell can drain to the border."""
    filled = dem.copy()
    rows, cols = dem.shape
    visited = np.zeros_like(dem, dtype=bool)
    heap: list[tuple[float, int, int]] = []
    for r in range(rows):
        for c in (0, cols - 1):
            if np.isfinite(dem[r, c]):
                heappush(heap, (float(dem[r, c]), r, c))
                visited[r, c] = True
    for c in range(cols):
        for r in (0, rows - 1):
            if np.isfinite(dem[r, c]) and not visited[r, c]:
                heappush(heap, (float(dem[r, c]), r, c))
                visited[r, c] = True
    while heap:
        elev, r, c = heappop(heap)
        for dr, dc in D8:
            rr, cc = r + dr, c + dc
            if rr < 0 or cc < 0 or rr >= rows or cc >= cols or visited[rr, cc]:
                continue
            if not np.isfinite(dem[rr, cc]):
                visited[rr, cc] = True
                continue
            filled[rr, cc] = max(float(dem[rr, cc]), elev)
            visited[rr, cc] = True
            heappush(heap, (float(filled[rr, cc]), rr, cc))
    return filled


def d8_flow(filled: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rows, cols = filled.shape
    direction = np.full((rows, cols), -1, dtype=np.int16)
    for r in range(rows):
        for c in range(cols):
            if not np.isfinite(filled[r, c]):
                continue
            best = 0.0
            best_k = -1
            for k, (dr, dc) in enumerate(D8):
                rr, cc = r + dr, c + dc
                if rr < 0 or cc < 0 or rr >= rows or cc >= cols or not np.isfinite(filled[rr, cc]):
                    continue
                drop = filled[r, c] - filled[rr, cc]
                dist = 1.4142 if dr and dc else 1.0
                slope = drop / dist
                if slope > best:
                    best = slope
                    best_k = k
            direction[r, c] = best_k
    accum = np.ones((rows, cols), dtype=np.float64)
    order = np.argsort(-np.nan_to_num(filled, nan=-1e30), axis=None)
    for flat in order:
        r, c = divmod(int(flat), cols)
        k = direction[r, c]
        if k < 0:
            continue
        dr, dc = D8[k]
        rr, cc = r + dr, c + dc
        if 0 <= rr < rows and 0 <= cc < cols:
            accum[rr, cc] += accum[r, c]
    return direction, accum


def run_drainage(surface_path: Path | None, out_dir: Path) -> AnalyticResult:
    if surface_path is None:
        return skipped("AI-12", NAME, "Drainage needs a DTM or DSM.")
    meta = read_raster_metadata(surface_path)
    array, profile = read_raster_array(surface_path)
    if array.ndim == 3:
        return skipped("AI-12", NAME, "Drainage needs a single-band elevation surface.")
    dem = masked_elevation(array, profile.get("nodata"))
    filled = fill_depressions(dem)
    direction, accum = d8_flow(filled)
    pond_depth = np.where(np.isfinite(dem), filled - dem, np.nan)
    transform = profile["transform"]
    crs = profile.get("crs")
    write_geotiff(out_dir / "filled_dem.tif", np.nan_to_num(filled, nan=-9999.0), transform, crs)
    write_geotiff(out_dir / "flow_accum.tif", accum.astype("float32"), transform, crs, nodata=-9999.0)
    write_geotiff(out_dir / "pond_depth.tif", np.nan_to_num(pond_depth, nan=-9999.0), transform, crs)
    write_geotiff(out_dir / "flow_direction.tif", direction.astype("int16"), transform, crs, nodata=-1, dtype="int16")

    area = cell_area_m2(transform, meta.horizontal_unit_code)
    stage_rows = _stage_storage(dem, area)
    write_csv(out_dir / "stage_storage.csv", stage_rows)
    pond_cells = int(np.nansum(pond_depth > 0.05))
    return AnalyticResult(
        task_id="AI-12",
        name=NAME,
        status="ok",
        summary=f"Mapped D8 flow paths and {pond_cells} ponding cells deeper than 0.05 map units after pit fill.",
        metrics={
            "pond_cells": pond_cells,
            "max_flow_accum": float(np.nanmax(accum)),
            "max_pond_depth": float(np.nanmax(pond_depth)) if np.isfinite(pond_depth).any() else 0.0,
            "stage_rows": len(stage_rows),
        },
        assumptions=[
            "Depressions were filled with a priority-flood so water can reach the raster edge.",
            "Flow uses D8 steepest descent. Culverts were not burned in, so roads may act like dams.",
            "Stage-storage slices the whole raster from its lowest valid elevation upward. It is not a surveyed basin unless the input raster is already clipped to the basin.",
            "Photogrammetry cannot see through muddy water.",
        ],
        warnings=["Hydro-enforce culverts before using this for permit drainage design."],
        outputs={
            "filled_dem": str(out_dir / "filled_dem.tif"),
            "flow_accum": str(out_dir / "flow_accum.tif"),
            "pond_depth": str(out_dir / "pond_depth.tif"),
            "stage_storage": str(out_dir / "stage_storage.csv"),
        },
        tables={"stage_storage": stage_rows},
    )


def _stage_storage(dem: np.ndarray, cell_area: float, steps: int = 8) -> list[dict]:
    finite = dem[np.isfinite(dem)]
    if finite.size == 0:
        return []
    zmin, zmax = float(finite.min()), float(finite.max())
    if zmax <= zmin:
        return []
    rows = []
    for stage in np.linspace(zmin, zmax, steps):
        depth = np.where(np.isfinite(dem) & (dem < stage), stage - dem, 0.0)
        vol = float(np.nansum(depth) * cell_area)
        rows.append(
            {
                "stage": float(stage),
                "volume_m3": vol,
                "volume_yd3": cubic_metres_to_yards(vol),
            }
        )
    return rows
