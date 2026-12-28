"""Read GeoTIFF products: orthomosaic, DSM, DTM, thermal raster, multispectral stack."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.enums import ColorInterp

from gis_engine.checksum import sha256_file
from gis_engine.constants import DTM_HINTS, DSM_HINTS, MS_HINTS, ORTHO_HINTS, THERMAL_HINTS
from gis_engine.crs import crs_summary, parse_crs
from gis_engine.schema import SensorMetadata
from gis_engine.timeutil import parse_timestamp


def read_raster_metadata(path: Path) -> SensorMetadata:
    meta = SensorMetadata(
        source_path=str(path),
        file_name=path.name,
        file_size_bytes=path.stat().st_size,
        sha256=sha256_file(path),
        file_format="GeoTIFF" if path.suffix.lower() in {".tif", ".tiff"} else path.suffix.lower().lstrip("."),
    )
    with rasterio.open(path) as src:
        meta.width = src.width
        meta.height = src.height
        meta.band_count = src.count
        meta.nodata = None if src.nodata is None else float(src.nodata)
        meta.bbox = [src.bounds.left, src.bounds.bottom, src.bounds.right, src.bounds.top]
        if src.crs:
            summary = crs_summary(parse_crs(src.crs))
            for key, value in summary.items():
                setattr(meta, key, value)
        transform = src.transform
        if transform and meta.horizontal_unit_code in {"m", "ft", "ftUS"}:
            meta.gsd_m = abs(transform.a) * (1.0 if meta.horizontal_unit_code == "m" else 0.3048)
            if meta.horizontal_unit_code == "ftUS":
                meta.gsd_m = abs(transform.a) * (1200.0 / 3937.0)
        tags = {}
        tags.update(src.tags())
        for i in range(1, src.count + 1):
            tags.update({f"band{i}_{k}": v for k, v in src.tags(i).items()})
        meta.extra["raster_tags"] = tags
        meta.extra["dtypes"] = list(src.dtypes)
        meta.extra["colorinterp"] = [c.name for c in src.colorinterp]
        meta.extra["descriptions"] = list(src.descriptions)
        family, product = classify_raster(path, src, tags)
        meta.sensor_family = family
        meta.product_type = product
        timestamp = tags.get("TIFFTAG_DATETIME") or tags.get("DATETIME") or tags.get("timestamp")
        if timestamp:
            raw, utc, note = parse_timestamp(timestamp)
            meta.timestamp_raw = raw
            meta.timestamp_utc = utc
            meta.timezone_note = note
        if "GEOID" in " ".join(tags.keys()).upper() or "geoid" in str(tags).lower():
            meta.geoid_model = tags.get("GEOID") or tags.get("geoid_model") or meta.geoid_model

    if not meta.crs_wkt:
        meta.mark_missing("crs")
        meta.warnings.append("Raster has no coordinate system.")
    if meta.height_type in (None, "unknown") and meta.product_type in {"dsm", "dtm", "dem"}:
        meta.mark_missing("vertical_datum")
        meta.warnings.append("Elevation raster has no vertical datum tag.")
    if meta.nodata is None and meta.product_type in {"dsm", "dtm", "dem", "thermal"}:
        meta.warnings.append(
            "No NoData value is declared. Border zeros or -9999 could be treated as real measurements."
        )
        meta.mark_missing("nodata")
    if not meta.timestamp_utc:
        meta.mark_missing("timestamp_utc")
    return meta


def classify_raster(path: Path, src: rasterio.DatasetReader, tags: dict[str, Any]) -> tuple[str, str]:
    name = path.name.lower()
    descriptions = " ".join(d or "" for d in src.descriptions).lower()
    blob = f"{name} {descriptions} {tags}".lower()
    dtypes = src.dtypes
    count = src.count

    if any(h in blob for h in THERMAL_HINTS) or tags.get("temperature_units") or "thermal" in blob:
        return "thermal", "thermal"
    if count >= 5 or any(h in blob for h in MS_HINTS):
        return "multispectral", "multispectral"
    if count == 1 and np.issubdtype(np.dtype(dtypes[0]), np.floating):
        if any(h in name for h in ("final", "grade", "design")):
            return "photogrammetry", "design_surface"
        if any(h in name for h in DTM_HINTS):
            return "photogrammetry", "dtm"
        if any(h in name for h in DSM_HINTS):
            return "photogrammetry", "dsm"
        # Single-band float rasters from drone jobs are usually elevation.
        return "photogrammetry", "dsm"
    if count in {3, 4} or any(h in name for h in ORTHO_HINTS):
        if src.colorinterp and src.colorinterp[0] in {ColorInterp.red, ColorInterp.gray}:
            return "photogrammetry", "orthomosaic"
        return "photogrammetry", "orthomosaic"
    if count == 1:
        return "photogrammetry", "raster"
    return "photogrammetry", "raster"


def read_raster_array(path: Path, band: int | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    with rasterio.open(path) as src:
        if band is None:
            data = src.read()
            if data.shape[0] == 1:
                data = data[0]
        else:
            data = src.read(band)
        profile = src.profile.copy()
        profile["transform"] = src.transform
        profile["crs"] = src.crs
        profile["nodata"] = src.nodata
        profile["bounds"] = src.bounds
        return np.asarray(data), profile


def valid_mask(array: np.ndarray, nodata: float | None) -> np.ndarray:
    data = np.asarray(array, dtype=float)
    mask = np.isfinite(data)
    if nodata is not None:
        mask &= data != nodata
    # Guard against undeclared sentinels that still show up in drone exports.
    mask &= data > -1.0e10
    mask &= data < 1.0e10
    return mask
