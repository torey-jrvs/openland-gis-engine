"""Guess what kind of survey file we are looking at."""

from __future__ import annotations

from pathlib import Path

from gis_engine.constants import (
    IMAGE_EXTENSIONS,
    LIDAR_EXTENSIONS,
    MS_HINTS,
    RASTER_EXTENSIONS,
    THERMAL_HINTS,
)
from gis_engine.readers.raster import classify_raster


def detect_file(path: Path) -> dict[str, str]:
    path = Path(path)
    suffix = path.suffix.lower()
    name = path.name.lower()

    if suffix in LIDAR_EXTENSIONS or name.endswith(".copc.laz"):
        return {"sensor_family": "lidar", "product_type": "point_cloud", "reader": "lidar"}

    if suffix in {".tif", ".tiff", ".img"}:
        try:
            import rasterio

            with rasterio.open(path) as src:
                family, product = classify_raster(path, src, src.tags())
            reader = {
                "thermal": "thermal",
                "multispectral": "multispectral",
            }.get(family, "raster")
            return {"sensor_family": family, "product_type": product, "reader": reader}
        except Exception:
            if any(h in name for h in THERMAL_HINTS):
                return {"sensor_family": "thermal", "product_type": "thermal_image", "reader": "thermal"}
            return {"sensor_family": "photogrammetry", "product_type": "raster", "reader": "raster"}

    if suffix in IMAGE_EXTENSIONS:
        tags = {}
        try:
            from gis_engine.readers.exif_xmp import read_exif_xmp

            tags = read_exif_xmp(path)
        except Exception:
            tags = {}
        blob = f"{name} {tags.get('Make', '')} {tags.get('Model', '')} {tags.get('BandName', '')}".lower()
        if any(h in blob for h in THERMAL_HINTS) or tags.get("Emissivity") is not None:
            return {"sensor_family": "thermal", "product_type": "thermal_image", "reader": "thermal"}
        if any(h in blob for h in MS_HINTS) or tags.get("BandName"):
            return {"sensor_family": "multispectral", "product_type": "multispectral_image", "reader": "multispectral"}
        return {"sensor_family": "photogrammetry", "product_type": "raw_image", "reader": "photo"}

    if suffix in {".csv", ".txt"}:
        return {"sensor_family": "table", "product_type": "table", "reader": "table"}
    if suffix in {".geojson", ".json", ".gpkg", ".shp"}:
        return {"sensor_family": "vector", "product_type": "vector", "reader": "vector"}
    return {"sensor_family": "unknown", "product_type": "unknown", "reader": "unknown"}


def discover_files(target: Path) -> list[Path]:
    target = Path(target)
    if target.is_file():
        return [target]
    files: list[Path] = []
    skip = {".git", ".venv", "__pycache__", "outputs"}
    for path in sorted(target.rglob("*")):
        if not path.is_file():
            continue
        if any(part in skip for part in path.parts):
            continue
        if path.suffix.lower() in {
            ".las",
            ".laz",
            ".e57",
            ".tif",
            ".tiff",
            ".jpg",
            ".jpeg",
            ".img",
            ".csv",
            ".geojson",
            ".json",
            ".gpkg",
        } or path.name.lower().endswith(".copc.laz"):
            files.append(path)
    return files
