"""Read EXIF and XMP from drone photos without GPL metadata libraries.

ExifRead covers standard EXIF. XMP packets are pulled from the JPEG/TIFF bytes
and parsed as XML. Optional ExifTool is used only if it is already installed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import exifread


XMP_START = b"<x:xmpmeta"
XMP_END = b"</x:xmpmeta>"

# Tags we care about, keyed by the short name after the namespace.
INTERESTING_TAGS = {
    "Make",
    "Model",
    "Software",
    "DateTimeOriginal",
    "DateTime",
    "GPSLatitude",
    "GPSLongitude",
    "GPSAltitude",
    "GPSDateStamp",
    "GPSTimeStamp",
    "FocalLength",
    "FocalLengthIn35mmFilm",
    "FocalPlaneXResolution",
    "FocalPlaneYResolution",
    "FocalPlaneResolutionUnit",
    "ExifImageWidth",
    "ExifImageHeight",
    "ImageWidth",
    "ImageLength",
    "BodySerialNumber",
    "SerialNumber",
    "LensModel",
    "RelativeAltitude",
    "AbsoluteAltitude",
    "RtkFlag",
    "RtkStdLat",
    "RtkStdLon",
    "RtkStdHgt",
    "GimbalRollDegree",
    "GimbalPitchDegree",
    "GimbalYawDegree",
    "FlightRollDegree",
    "FlightPitchDegree",
    "FlightYawDegree",
    "BandName",
    "CentralWavelength",
    "Wavelength",
    "Irradiance",
    "HorizontalIrradiance",
    "IrradianceYaw",
    "IrradiancePitch",
    "IrradianceRoll",
    "Emissivity",
    "ObjectDistance",
    "ReflectedApparentTemperature",
    "AtmosphericTemperature",
    "IRWindowTemperature",
    "RelativeHumidity",
    "PlanckR1",
    "PlanckB",
    "PlanckF",
    "PlanckO",
    "PlanckR2",
    "CameraModel",
    "CameraSerial",
    "SensorGain",
    "BlackLevel",
    "VignettingCenter",
    "RigCameraIndex",
    "BandSensitivity",
}


def read_exif_xmp(path: Path) -> dict[str, Any]:
    tags: dict[str, Any] = {}
    tags.update(_read_exifread(path))
    tags.update(_read_xmp_packet(path))
    if shutil.which("exiftool"):
        tags.update(_read_exiftool(path))
    return tags


def _read_exifread(path: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        with path.open("rb") as handle:
            raw = exifread.process_file(handle, details=False)
    except Exception:
        return out
    for key, value in raw.items():
        short = key.split()[-1]
        out[short] = _clean_exif_value(value)
        out[key] = _clean_exif_value(value)
    return out


def _clean_exif_value(value: Any) -> Any:
    text = str(value)
    if hasattr(value, "values"):
        try:
            values = list(value.values)
            if len(values) == 1:
                return _ratio_to_float(values[0])
            return [_ratio_to_float(v) for v in values]
        except Exception:
            return text
    return text


def _ratio_to_float(value: Any) -> Any:
    try:
        if hasattr(value, "num") and hasattr(value, "den") and value.den:
            return float(value.num) / float(value.den)
        return float(value)
    except Exception:
        return str(value)


def _read_xmp_packet(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    start = data.find(XMP_START)
    end = data.find(XMP_END)
    if start < 0 or end < 0:
        # Some TIFFs store XMP in a tag that rasterio/GDAL can expose later.
        return {}
    packet = data[start : end + len(XMP_END)]
    return parse_xmp_bytes(packet)


def parse_xmp_bytes(packet: bytes) -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        root = ET.fromstring(packet)
    except ET.ParseError:
        # Fall back to regex for messy packets.
        text = packet.decode("utf-8", errors="ignore")
        for name in INTERESTING_TAGS:
            match = re.search(rf"{name}[^>]*=\"([^\"]+)\"", text)
            if match:
                out[name] = match.group(1)
            match = re.search(rf"<{name}[^>]*>([^<]+)</", text)
            if match:
                out[name] = match.group(1).strip()
        return out

    for elem in root.iter():
        tag = _local(elem.tag)
        if tag in INTERESTING_TAGS and elem.text and elem.text.strip():
            out[tag] = elem.text.strip()
        for attr, value in elem.attrib.items():
            local = _local(attr)
            if local in INTERESTING_TAGS:
                out[local] = value
    return out


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    if ":" in tag:
        return tag.split(":", 1)[-1]
    return tag


def _read_exiftool(path: Path) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            ["exiftool", "-j", "-n", "-G1", str(path)],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if proc.returncode != 0 or not proc.stdout:
        return {}
    try:
        rows = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {}
    if not rows:
        return {}
    raw = rows[0]
    out: dict[str, Any] = {}
    for key, value in raw.items():
        short = key.split(":")[-1]
        if short in INTERESTING_TAGS or key.startswith("XMP") or key.startswith("EXIF") or key.startswith("GPS"):
            out[short] = value
            out[key] = value
    out["_exiftool_used"] = True
    return out


def dms_to_deg(value: Any, ref: str | None = None) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        deg = float(value)
    elif isinstance(value, (list, tuple)) and len(value) >= 3:
        deg = float(value[0]) + float(value[1]) / 60.0 + float(value[2]) / 3600.0
    else:
        text = str(value).strip()
        try:
            deg = float(text)
        except ValueError:
            parts = re.findall(r"[-+]?\d+(?:\.\d+)?", text)
            if len(parts) >= 3:
                deg = float(parts[0]) + float(parts[1]) / 60.0 + float(parts[2]) / 3600.0
            elif parts:
                deg = float(parts[0])
            else:
                return None
    if ref and str(ref).upper() in {"S", "W"}:
        deg = -abs(deg)
    return deg


def as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("+", "")
    match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None
