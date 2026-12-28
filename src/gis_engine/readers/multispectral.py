"""Multispectral metadata, band lookup, and simple reflectance calibration."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from gis_engine.readers.photo import read_photo_metadata
from gis_engine.readers.raster import read_raster_array, read_raster_metadata
from gis_engine.schema import SensorMetadata

# Default band order used only when a stack has no band names. Reports say so.
DEFAULT_STACK_BANDS = {
    5: ["blue", "green", "red", "rededge", "nir"],
    4: ["green", "red", "rededge", "nir"],
    6: ["blue", "green", "red", "rededge", "nir", "thermal"],
}


def read_multispectral_metadata(path: Path) -> SensorMetadata:
    if path.suffix.lower() in {".tif", ".tiff"}:
        meta = read_raster_metadata(path)
        meta.sensor_family = "multispectral"
        meta.product_type = "multispectral"
        descriptions = [d for d in meta.extra.get("descriptions") or [] if d]
        if descriptions:
            meta.extra["band_names"] = [d.lower() for d in descriptions]
        elif meta.band_count in DEFAULT_STACK_BANDS:
            meta.extra["band_names"] = DEFAULT_STACK_BANDS[meta.band_count]
            meta.warnings.append(
                "Band names were not stored in the GeoTIFF. A default order was assumed: "
                + ", ".join(DEFAULT_STACK_BANDS[meta.band_count])
            )
        tags = meta.extra.get("raster_tags") or {}
        if str(tags.get("reflectance_calibrated", "")).lower() in {"true", "yes", "1"}:
            meta.reflectance_calibrated = True
        else:
            meta.reflectance_calibrated = False
            meta.warnings.append(
                "Reflectance calibration is not confirmed. NDVI can still be computed from raw bands, "
                "but it should not be compared across dates until panel or irradiance calibration is applied."
            )
        return meta
    meta = read_photo_metadata(path, family_hint="multispectral")
    meta.sensor_family = "multispectral"
    meta.product_type = "multispectral_image"
    if meta.irradiance is None:
        meta.warnings.append("No irradiance / sun-sensor value was found on this multispectral photo.")
        meta.mark_missing("irradiance")
    if not meta.band_name:
        meta.mark_missing("band_name")
    return meta


def load_band_stack(path: Path) -> tuple[dict[str, np.ndarray], SensorMetadata, dict]:
    meta = read_multispectral_metadata(path)
    array, profile = read_raster_array(path)
    if array.ndim == 2:
        array = array[np.newaxis, ...]
    names = meta.extra.get("band_names") or [f"band{i+1}" for i in range(array.shape[0])]
    bands = {}
    for index, name in enumerate(names):
        if index < array.shape[0]:
            bands[name.lower()] = np.asarray(array[index], dtype=float)
    return bands, meta, profile


def calibrate_with_panel(
    band: np.ndarray,
    panel_dn: float,
    panel_reflectance: float,
) -> np.ndarray:
    """Simple panel calibration: reflectance = DN * (panel_reflectance / panel_DN).

    This ignores vignetting and sun-angle change. The report must say that.
    """
    if panel_dn == 0:
        raise ValueError("Panel DN is zero; calibration cannot run.")
    return np.asarray(band, dtype=float) * (panel_reflectance / panel_dn)


def calibrate_with_irradiance(band: np.ndarray, irradiance: float, scale: float = 1.0) -> np.ndarray:
    """Very rough irradiance normalization: divide by sun-sensor irradiance.

    Real MicaSense workflows also use exposure, gain, and vignette models.
    """
    if not irradiance:
        raise ValueError("Irradiance is missing or zero.")
    return np.asarray(band, dtype=float) / (irradiance * scale)
