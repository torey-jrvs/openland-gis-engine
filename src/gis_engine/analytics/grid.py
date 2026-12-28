"""Shared raster math: alignment, slope, volumes, connected piles."""

from __future__ import annotations

from typing import Any

import numpy as np
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject
from scipy import ndimage

from gis_engine.constants import INTERNATIONAL_FOOT_M, US_SURVEY_FOOT_M
from gis_engine.readers.raster import valid_mask


def cell_area_m2(transform: Affine, unit_code: str | None) -> float:
    width = abs(transform.a)
    height = abs(transform.e)
    area = width * height
    if unit_code == "ftUS":
        return area * (US_SURVEY_FOOT_M ** 2)
    if unit_code == "ft":
        return area * (INTERNATIONAL_FOOT_M ** 2)
    return area  # metres, or unknown treated as native units with a warning upstream


def cubic_metres_to_yards(volume_m3: float) -> float:
    return volume_m3 / 0.764554857984


def align_to(
    source: np.ndarray,
    src_profile: dict[str, Any],
    dst_profile: dict[str, Any],
) -> np.ndarray:
    destination = np.full((dst_profile["height"], dst_profile["width"]), np.nan, dtype=float)
    reproject(
        source=np.asarray(source, dtype=float),
        destination=destination,
        src_transform=src_profile["transform"],
        src_crs=src_profile["crs"],
        dst_transform=dst_profile["transform"],
        dst_crs=dst_profile["crs"],
        src_nodata=src_profile.get("nodata"),
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return destination


def masked_elevation(array: np.ndarray, nodata: float | None) -> np.ndarray:
    data = np.asarray(array, dtype=float)
    mask = valid_mask(data, nodata)
    out = data.copy()
    out[~mask] = np.nan
    return out


def slope_degrees(dem: np.ndarray, transform: Affine) -> np.ndarray:
    dx = abs(transform.a)
    dy = abs(transform.e)
    filled = np.where(np.isfinite(dem), dem, np.nanmedian(dem))
    gy, gx = np.gradient(filled, dy, dx)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    slope[~np.isfinite(dem)] = np.nan
    return slope


def aspect_degrees(dem: np.ndarray, transform: Affine) -> np.ndarray:
    dx = abs(transform.a)
    dy = abs(transform.e)
    filled = np.where(np.isfinite(dem), dem, np.nanmedian(dem))
    gy, gx = np.gradient(filled, dy, dx)
    aspect = np.degrees(np.arctan2(-gx, gy))
    aspect = np.where(aspect < 0, 90.0 - aspect, 450.0 - aspect) % 360.0
    aspect[~np.isfinite(dem)] = np.nan
    return aspect


def cut_fill(
    before: np.ndarray,
    after: np.ndarray,
    cell_area: float,
) -> dict[str, float]:
    """Positive change means the later surface is higher (fill)."""
    valid = np.isfinite(before) & np.isfinite(after)
    diff = np.where(valid, after - before, np.nan)
    fill = float(np.nansum(np.where(diff > 0, diff, 0.0)) * cell_area)
    cut = float(np.nansum(np.where(diff < 0, -diff, 0.0)) * cell_area)
    return {
        "valid_cells": int(valid.sum()),
        "cut_m3": cut,
        "fill_m3": fill,
        "net_m3": fill - cut,
        "cut_yd3": cubic_metres_to_yards(cut),
        "fill_yd3": cubic_metres_to_yards(fill),
        "net_yd3": cubic_metres_to_yards(fill - cut),
        "mean_change": float(np.nanmean(diff)) if valid.any() else float("nan"),
        "diff": diff,
    }


def volume_above_base(surface: np.ndarray, base: np.ndarray | float, cell_area: float, mask: np.ndarray | None = None) -> float:
    if np.isscalar(base):
        delta = surface - float(base)
    else:
        delta = surface - base
    if mask is not None:
        delta = np.where(mask, delta, np.nan)
    delta = np.where(np.isfinite(delta) & (delta > 0), delta, 0.0)
    return float(np.nansum(delta) * cell_area)


def local_ground(dem: np.ndarray, size: int = 15) -> np.ndarray:
    """Estimate a smooth ground by a large median filter.

    Stockpiles that are wider than the window will leak into this estimate.
    The stockpile task therefore also supports a user base elevation.
    """
    finite = np.isfinite(dem)
    fill = np.where(finite, dem, np.nanmedian(dem))
    ground = ndimage.median_filter(fill, size=size)
    ground[~finite] = np.nan
    return ground


def label_mounds(height: np.ndarray, min_height: float, min_cells: int = 12) -> tuple[np.ndarray, int]:
    mask = np.isfinite(height) & (height >= min_height)
    labeled, count = ndimage.label(mask)
    if count == 0:
        return labeled, 0
    keep = np.zeros_like(labeled)
    new_id = 0
    for idx in range(1, count + 1):
        cells = labeled == idx
        if int(cells.sum()) >= min_cells:
            new_id += 1
            keep[cells] = new_id
    return keep, new_id


def polygon_from_mask(mask: np.ndarray, transform: Affine) -> list[list[float]]:
    """Trace a simple bounding ring from mask edge cells. Good enough for GeoJSON preview."""
    rows, cols = np.where(mask)
    if rows.size == 0:
        return []
    # Convex-ish outline: use min/max cells on the boundary via marching fallback to bbox
    # if shapely is available we raster-polygonize later. Here return bbox ring.
    min_r, max_r = int(rows.min()), int(rows.max())
    min_c, max_c = int(cols.min()), int(cols.max())
    corners = [
        (min_c, min_r),
        (max_c + 1, min_r),
        (max_c + 1, max_r + 1),
        (min_c, max_r + 1),
        (min_c, min_r),
    ]
    ring = []
    for col, row in corners:
        x, y = transform @ (col, row)
        ring.append([float(x), float(y)])
    return ring
