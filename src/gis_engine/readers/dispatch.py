"""Send each file to the right metadata reader."""

from __future__ import annotations

from pathlib import Path

from gis_engine.detect import detect_file
from gis_engine.readers.lidar import read_lidar_metadata
from gis_engine.readers.multispectral import read_multispectral_metadata
from gis_engine.readers.photo import read_photo_metadata
from gis_engine.readers.raster import read_raster_metadata
from gis_engine.readers.thermal import read_thermal_metadata
from gis_engine.schema import SensorMetadata


def read_metadata(path: str | Path) -> SensorMetadata:
    path = Path(path)
    detected = detect_file(path)
    reader = detected["reader"]
    if reader == "lidar":
        return read_lidar_metadata(path)
    if reader == "thermal":
        return read_thermal_metadata(path)
    if reader == "multispectral":
        return read_multispectral_metadata(path)
    if reader == "photo":
        return read_photo_metadata(path)
    if reader == "raster":
        return read_raster_metadata(path)
    meta = SensorMetadata(
        source_path=str(path),
        file_name=path.name,
        file_size_bytes=path.stat().st_size if path.exists() else None,
        sensor_family=detected["sensor_family"],
        product_type=detected["product_type"],
        file_format=path.suffix.lower().lstrip("."),
    )
    meta.warnings.append("No sensor reader is registered for this file type.")
    return meta
