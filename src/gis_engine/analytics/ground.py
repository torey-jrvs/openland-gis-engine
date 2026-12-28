"""AI-03: basic bare-earth classification and a ground DTM.

This is a progressive morphological-style filter written in NumPy. It is not
PDAL SMRF, and it is not a trained 3D deep-learning model.
"""

from __future__ import annotations

from pathlib import Path

import laspy
import numpy as np
from rasterio.transform import from_origin
from scipy import ndimage

from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.io_utils import write_geotiff
from gis_engine.readers.lidar import load_lidar_xyz


NAME = "Point-Cloud Bare-Earth Ground & Clutter Classification"


def classify_ground_points(
    x: np.ndarray,
    y: np.ndarray,
    z: np.ndarray,
    cell: float = 1.0,
    slope: float = 0.2,
    max_window: int = 8,
) -> np.ndarray:
    """Return a boolean mask that is True for likely ground points."""
    if x.size == 0:
        return np.zeros(0, dtype=bool)
    minx, miny = float(x.min()), float(y.min())
    cols = np.clip(((x - minx) / cell).astype(int), 0, None)
    rows = np.clip(((y - miny) / cell).astype(int), 0, None)
    width = int(cols.max()) + 1
    height = int(rows.max()) + 1
    grid = np.full((height, width), np.inf)
    np.minimum.at(grid, (rows, cols), z)
    surface = grid.copy()
    surface[~np.isfinite(surface)] = np.nan
    # Fill empty cells with nearest finite min so the opening has a surface.
    if np.isnan(surface).any():
        nearest = ndimage.distance_transform_edt(np.isnan(surface), return_distances=False, return_indices=True)
        surface = surface[tuple(nearest)]

    opened = surface.copy()
    window = 1
    while window <= max_window:
        eroded = ndimage.minimum_filter(opened, size=window)
        opened = ndimage.maximum_filter(eroded, size=window)
        window *= 2
    # Ground if the point is close to the opened surface, allowing slope.
    thresh = 0.15 + slope * cell
    ground_grid = (surface - opened) <= thresh
    return ground_grid[rows, cols] & (z <= opened[rows, cols] + thresh + 0.25)


def run_ground_classification(lidar_path: Path | None, out_dir: Path, crs=None) -> AnalyticResult:
    if lidar_path is None:
        return skipped("AI-03", NAME, "No LAS/LAZ/E57 file was found, so ground classification did not run.")
    cloud = load_lidar_xyz(lidar_path)
    x, y, z = cloud["x"], cloud["y"], cloud["z"]
    if x.size == 0:
        return skipped("AI-03", NAME, "The point cloud has no points.")

    cell = max(0.5, float(np.median(np.diff(np.unique(np.round(x, 3)))) or 1.0))
    # Use a stable cell size from extent / density.
    area = max((x.max() - x.min()) * (y.max() - y.min()), 1.0)
    density = x.size / area
    cell = float(np.clip(1.0 / np.sqrt(max(density, 1e-6)), 0.25, 2.0))

    ground = classify_ground_points(x, y, z, cell=cell)
    classified_path = out_dir / "classified_ground.las"
    _write_classified_las(lidar_path, classified_path, ground)

    dtm, transform = rasterize_min(x[ground], y[ground], z[ground], cell=cell)
    dtm_path = out_dir / "bare_earth_dtm.tif"
    write_geotiff(dtm_path, dtm, transform, crs, nodata=-9999.0, dtype="float32")

    return AnalyticResult(
        task_id="AI-03",
        name=NAME,
        status="ok",
        summary=(
            f"Labeled {int(ground.sum())} of {int(x.size)} points as ground "
            f"({100.0 * ground.mean():.1f}%) and wrote a bare-earth DTM."
        ),
        metrics={
            "point_count": int(x.size),
            "ground_count": int(ground.sum()),
            "nonground_count": int((~ground).sum()),
            "cell_size": cell,
            "density_pts_per_unit2": float(density),
        },
        assumptions=[
            "Ground is estimated with a progressive morphological opening on a min-Z grid.",
            "This is a first-pass filter. Sharp stockpile peaks and wall tops can be shaved, and low brush can remain.",
            "ASPRS class 2 is written for ground and class 1 for everything else. Vegetation and buildings are not split yet.",
            "Photogrammetry clouds cannot see through thick brush; only multi-return LiDAR can.",
        ],
        outputs={
            "classified_las": str(classified_path),
            "dtm": str(dtm_path),
        },
    )


def rasterize_min(x: np.ndarray, y: np.ndarray, z: np.ndarray, cell: float) -> tuple[np.ndarray, object]:
    minx, maxy = float(x.min()), float(y.max())
    cols = np.clip(((x - minx) / cell).astype(int), 0, None)
    rows = np.clip(((maxy - y) / cell).astype(int), 0, None)
    width = int(cols.max()) + 1
    height = int(rows.max()) + 1
    grid = np.full((height, width), np.nan, dtype=np.float32)
    # min z per cell
    order = np.argsort(z)
    grid[rows[order], cols[order]] = z[order]  # last write is highest; do min properly:
    grid[:, :] = np.nan
    tmp = np.full((height, width), np.inf)
    np.minimum.at(tmp, (rows, cols), z)
    grid = np.where(np.isfinite(tmp) & (tmp < np.inf), tmp, np.nan).astype(np.float32)
    transform = from_origin(minx, maxy, cell, cell)
    return grid, transform


def _write_classified_las(source: Path, dest: Path, ground: np.ndarray) -> None:
    if source.suffix.lower() == ".e57":
        # Write a fresh LAS from E57 points.
        cloud = load_lidar_xyz(source)
        header = laspy.LasHeader(point_format=3, version="1.2")
        header.offsets = [float(cloud["x"].min()), float(cloud["y"].min()), float(cloud["z"].min())]
        header.scales = [0.001, 0.001, 0.001]
        las = laspy.LasData(header)
        las.x = cloud["x"]
        las.y = cloud["y"]
        las.z = cloud["z"]
        las.classification = np.where(ground, 2, 1).astype(np.uint8)
        las.write(dest)
        return
    las = laspy.read(source)
    classification = np.asarray(las.classification).copy()
    classification[:] = np.where(ground, 2, np.where(classification == 2, 1, classification))
    # If the file had no useful classes, set non-ground to unclassified.
    classification[~ground & (classification == 0)] = 1
    las.classification = classification
    las.write(dest)
