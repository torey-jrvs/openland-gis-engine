"""Thermal metadata and temperature conversion where the file actually supports it."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from gis_engine.readers.photo import read_photo_metadata
from gis_engine.readers.raster import read_raster_array, read_raster_metadata
from gis_engine.schema import SensorMetadata


def read_thermal_metadata(path: Path) -> SensorMetadata:
    suffix = path.suffix.lower()
    if suffix in {".tif", ".tiff"}:
        meta = read_raster_metadata(path)
        meta.sensor_family = "thermal"
        meta.product_type = "thermal"
        tags = meta.extra.get("raster_tags", {})
        units = tags.get("temperature_units") or tags.get("units")
        meta.thermal_units = units or _guess_thermal_units(path, meta)
        meta.emissivity = _maybe_float(tags.get("emissivity") or tags.get("Emissivity"))
        if meta.thermal_units in {"celsius", "C", "degC", "fahrenheit", "F"}:
            meta.thermal_conversion = "already_temperature"
        else:
            meta.thermal_conversion = "raw_or_unknown"
            meta.warnings.append(
                "Thermal raster units are not tagged as temperature. Hot-spot checks will use the stored numbers as-is and say so."
            )
        return meta

    meta = read_photo_metadata(path, family_hint="thermal")
    meta.sensor_family = "thermal"
    meta.product_type = "thermal_image"
    converted, note = try_temperature_conversion(path, meta)
    meta.thermal_conversion = "converted" if converted else "raw_only"
    meta.thermal_units = "celsius" if converted else None
    if note:
        meta.warnings.append(note)
    return meta


def load_thermal_celsius(path: Path) -> tuple[np.ndarray | None, SensorMetadata, list[str]]:
    """Return a Celsius array when conversion is possible, else None."""
    notes: list[str] = []
    suffix = path.suffix.lower()
    if suffix in {".tif", ".tiff"}:
        meta = read_thermal_metadata(path)
        array, profile = read_raster_array(path)
        if array.ndim == 3:
            array = array[0]
        data = np.asarray(array, dtype=float)
        nodata = profile.get("nodata")
        if nodata is not None:
            data = np.where(data == nodata, np.nan, data)
        units = (meta.thermal_units or "").lower()
        if units in {"fahrenheit", "f", "degf"}:
            data = (data - 32.0) * 5.0 / 9.0
            notes.append("Converted tagged Fahrenheit values to Celsius.")
            return data, meta, notes
        if units in {"celsius", "c", "degc"} or meta.thermal_conversion == "already_temperature":
            notes.append("Raster values were tagged as Celsius and used directly.")
            return data, meta, notes
        # Heuristic only when values look like Earth-surface Celsius, and we say so.
        finite = data[np.isfinite(data)]
        if finite.size and -40 <= np.nanmedian(finite) <= 80 and np.nanmax(finite) < 150:
            notes.append(
                "No temperature unit tag was found. Values look like Celsius surface temperatures, "
                "so they were treated as Celsius. Confirm this on a real camera export."
            )
            meta.thermal_units = "assumed_celsius"
            return data, meta, notes
        notes.append("Could not convert this thermal raster to Celsius. Analytics will use raw values.")
        return data, meta, notes

    meta = read_thermal_metadata(path)
    notes.append(
        "This is a thermal photo, not a temperature grid. Pixel temperatures need a radiometric "
        "export (GeoTIFF) or camera raw thermal data. Metadata was still read."
    )
    return None, meta, notes


def try_temperature_conversion(path: Path, meta: SensorMetadata) -> tuple[bool, str]:
    """FLIR-style Planck conversion is only attempted when constants exist.

    DJI R-JPEG files usually need the manufacturer's radiometric decoder. This
    engine does not invent temperatures from display JPEGs.
    """
    extra = meta.extra
    tags = extra.get("xmp_keys", [])
    if meta.emissivity is None:
        return False, "Emissivity was not found. Absolute temperatures would be unreliable even after conversion."
    return False, (
        "Radiometric conversion from this photo was not applied. Provide a thermal GeoTIFF "
        "with temperature values, or a FLIR file whose Planck constants can be read. "
        f"Tags seen: {', '.join(tags[:12])}."
    )


def _guess_thermal_units(path: Path, meta: SensorMetadata) -> str | None:
    name = path.name.lower()
    if "fahrenheit" in name or name.endswith("_f.tif"):
        return "fahrenheit"
    if "celsius" in name or "temp" in name:
        return "celsius"
    return None


def _maybe_float(value) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None
