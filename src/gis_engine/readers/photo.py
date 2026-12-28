"""Read raw drone photos: DJI, Autel, Parrot, Skydio, senseFly, Sony, and similar."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from gis_engine.checksum import sha256_file
from gis_engine.readers.exif_xmp import as_float, dms_to_deg, read_exif_xmp
from gis_engine.schema import SensorMetadata
from gis_engine.timeutil import parse_timestamp

# Approximate sensor widths used only when the photo does not store sensor size.
# GSD computed from these values is labeled as an estimate.
KNOWN_SENSOR_WIDTH_MM = {
    "fc6310": 13.2,  # Phantom 4 Pro 1-inch class, approximate
    "fc330": 6.17,
    "fc220": 6.17,
    "m3e": 17.3,
    "zenmuse p1": 35.9,
    "ilce-7rm4": 35.7,
    "dsc-rx1rm2": 35.9,
    "sequoia": 4.8,
    "rededge": 4.8,
    "altum": 7.12,
}


def read_photo_metadata(path: Path, family_hint: str | None = None) -> SensorMetadata:
    tags = read_exif_xmp(path)
    make = _first(tags, "Make", "CameraMake")
    model = _first(tags, "Model", "CameraModelName", "CameraModel")
    family = family_hint or _guess_family(path, tags, make, model)
    product = "raw_image"
    if family == "thermal":
        product = "thermal_image"
    elif family == "multispectral":
        product = "multispectral_image"

    meta = SensorMetadata(
        source_path=str(path),
        file_name=path.name,
        file_size_bytes=path.stat().st_size,
        sha256=sha256_file(path),
        sensor_family=family,
        product_type=product,
        file_format=path.suffix.lower().lstrip(".").upper(),
        platform_make=_platform_from_make(make, model),
        platform_model=model,
        sensor_make=make,
        sensor_model=model,
        serial_number=_first(tags, "BodySerialNumber", "SerialNumber", "CameraSerial"),
    )
    try:
        with Image.open(path) as image:
            meta.width, meta.height = image.size
    except Exception:
        meta.width = int(as_float(_first(tags, "ExifImageWidth", "ImageWidth")) or 0) or None
        meta.height = int(as_float(_first(tags, "ExifImageHeight", "ImageLength")) or 0) or None

    lat = dms_to_deg(tags.get("GPSLatitude"), tags.get("GPSLatitudeRef"))
    lon = dms_to_deg(tags.get("GPSLongitude"), tags.get("GPSLongitudeRef"))
    if lat is None:
        lat = as_float(_first(tags, "GPSLatitude", "Latitude"))
    if lon is None:
        lon = as_float(_first(tags, "GPSLongitude", "GPSLongtitude", "Longitude"))
    meta.gps_lat = lat
    meta.gps_lon = lon
    meta.gps_alt_m = as_float(_first(tags, "AbsoluteAltitude", "GPSAltitude"))
    meta.relative_altitude_m = as_float(tags.get("RelativeAltitude"))
    meta.rtk_flag = _stringify(_first(tags, "RtkFlag", "GpsStatus", "RtkFlag"))
    meta.rtk_status = interpret_rtk(meta.rtk_flag)
    meta.gimbal_roll_deg = as_float(tags.get("GimbalRollDegree"))
    meta.gimbal_pitch_deg = as_float(tags.get("GimbalPitchDegree"))
    meta.gimbal_yaw_deg = as_float(tags.get("GimbalYawDegree"))
    meta.flight_roll_deg = as_float(tags.get("FlightRollDegree"))
    meta.flight_pitch_deg = as_float(tags.get("FlightPitchDegree"))
    meta.flight_yaw_deg = as_float(tags.get("FlightYawDegree"))
    meta.focal_length_mm = as_float(_first(tags, "FocalLength", "CalibratedFocalLength"))
    meta.sensor_width_mm, meta.sensor_height_mm = _sensor_size_mm(tags, model, meta.width, meta.height)
    meta.gsd_m = estimate_gsd_m(meta)
    meta.band_name = _stringify(tags.get("BandName"))
    meta.irradiance = as_float(_first(tags, "HorizontalIrradiance", "Irradiance"))
    meta.emissivity = as_float(tags.get("Emissivity"))
    wavelength = _first(tags, "CentralWavelength", "Wavelength", "BandFreq")
    meta.band_wavelength_nm = as_float(wavelength)

    stamp = _first(tags, "DateTimeOriginal", "DateTime", "GPSDateStamp")
    raw, utc, note = parse_timestamp(stamp)
    meta.timestamp_raw = raw
    meta.timestamp_utc = utc
    meta.timezone_note = note

    std_h = as_float(tags.get("RtkStdHgt"))
    std_lat = as_float(tags.get("RtkStdLat"))
    if std_h is not None or std_lat is not None:
        meta.accuracy.vertical_m = std_h
        meta.accuracy.horizontal_m = std_lat
        meta.accuracy.source = "Camera RTK standard-deviation tags"
        meta.accuracy.notes.append(
            "These are receiver-reported sigmas, not independent checkpoint RMSE."
        )

    meta.extra["make"] = make
    meta.extra["software"] = tags.get("Software")
    meta.extra["xmp_keys"] = sorted(k for k in tags if not k.startswith("_"))[:80]
    if tags.get("_exiftool_used"):
        meta.extra["exiftool_used"] = True

    if meta.gps_lat is None or meta.gps_lon is None:
        meta.mark_missing("gps")
        meta.warnings.append("Photo has no GPS latitude/longitude.")
    if not meta.timestamp_utc:
        meta.mark_missing("timestamp_utc")
    if meta.rtk_status in {None, "unknown"}:
        meta.warnings.append("RTK fix status was not found. Treat positions as unverified.")
    if meta.gsd_m is None:
        meta.mark_missing("gsd")
    if meta.gps_alt_m is not None:
        meta.warnings.append(
            "Photo altitude may be ellipsoid height, takeoff-relative height, or sea-level height. Confirm before mixing with survey elevations."
        )
        meta.height_type = "unknown"
        meta.mark_missing("vertical_datum")
    return meta


def interpret_rtk(flag: str | None) -> str | None:
    if flag is None:
        return None
    text = str(flag).strip().lower()
    if text in {"rtk", "fixed", "fix"}:
        return "fixed"
    if text in {"float", "floating"}:
        return "float"
    if text in {"normal", "single", "gps"}:
        return "single"
    try:
        code = int(float(text))
    except ValueError:
        return text or "unknown"
    if code == 50:
        return "fixed"
    if 32 <= code <= 49:
        return "float"
    if code == 16:
        return "single"
    if code == 0:
        return "failed"
    return f"code_{code}"


def estimate_gsd_m(meta: SensorMetadata) -> float | None:
    """GSD = (sensor width * flying height) / (focal length * image width)."""
    height = meta.relative_altitude_m
    if height is None:
        return None
    if not meta.focal_length_mm or not meta.sensor_width_mm or not meta.width:
        return None
    gsd = (meta.sensor_width_mm / 1000.0 * height) / (meta.focal_length_mm / 1000.0 * meta.width)
    meta.extra["gsd_assumption"] = (
        "GSD uses relative altitude above takeoff and the detected or looked-up sensor width. "
        "It is not height above the ground under the drone."
    )
    return float(gsd)


def _sensor_size_mm(tags: dict, model: str | None, width: int | None, height: int | None) -> tuple[float | None, float | None]:
    # FocalPlaneResolution is pixels per unit. Combined with image size it gives sensor size.
    xres = as_float(tags.get("FocalPlaneXResolution"))
    yres = as_float(tags.get("FocalPlaneYResolution"))
    unit = str(tags.get("FocalPlaneResolutionUnit") or "")
    if xres and width:
        # EXIF unit 2 = inches, 3 = cm.
        if "3" in unit or "cm" in unit.lower():
            sensor_w = width / xres * 10.0
            sensor_h = (height / yres * 10.0) if yres and height else None
            return sensor_w, sensor_h
        if "2" in unit or "inch" in unit.lower() or unit == "":
            sensor_w = width / xres * 25.4
            sensor_h = (height / yres * 25.4) if yres and height else None
            return sensor_w, sensor_h
    if model:
        key = model.lower()
        for name, size in KNOWN_SENSOR_WIDTH_MM.items():
            if name in key:
                return size, None
    return None, None


def _guess_family(path: Path, tags: dict, make: str | None, model: str | None) -> str:
    blob = " ".join(str(v) for v in [path.name, make, model, tags.get("BandName"), tags.get("ImageSource")] if v).lower()
    if any(token in blob for token in ("thermal", "flir", "xt2", "h20t", "m3t", "r-jpeg", "radiometric")):
        return "thermal"
    if any(token in blob for token in ("micasense", "rededge", "altum", "sequoia", "multispectral", "m3m")) or tags.get("BandName"):
        return "multispectral"
    return "photogrammetry"


def _platform_from_make(make: str | None, model: str | None) -> str | None:
    blob = f"{make or ''} {model or ''}".lower()
    for name in ("dji", "autel", "parrot", "skydio", "sensefly", "sony", "micasense", "flir"):
        if name in blob:
            return name.upper() if name != "sensefly" else "senseFly"
    return make


def _first(tags: dict, *keys: str):
    for key in keys:
        if key in tags and tags[key] not in (None, ""):
            return tags[key]
    return None


def _stringify(value) -> str | None:
    if value is None:
        return None
    return str(value)
