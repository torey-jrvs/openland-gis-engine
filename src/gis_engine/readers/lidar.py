"""Read LiDAR point clouds: LAS, LAZ, COPC, and E57 where the library allows it."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from gis_engine.checksum import sha256_file
from gis_engine.crs import crs_summary, parse_crs
from gis_engine.schema import SensorMetadata
from gis_engine.timeutil import gps_seconds_to_utc, parse_timestamp


ASPRS_CLASS_NAMES = {
    0: "created_never_classified",
    1: "unclassified",
    2: "ground",
    3: "low_vegetation",
    4: "medium_vegetation",
    5: "high_vegetation",
    6: "building",
    7: "low_point_noise",
    9: "water",
    17: "bridge_deck",
    18: "high_noise",
}


def read_lidar_metadata(path: Path) -> SensorMetadata:
    suffix = path.suffix.lower()
    if suffix == ".e57":
        return _read_e57(path)
    return _read_las(path)


def load_lidar_xyz(path: Path) -> dict[str, np.ndarray]:
    """Load coordinates and useful extra dimensions for analytics."""
    if path.suffix.lower() == ".e57":
        return _load_e57_xyz(path)
    import laspy

    las = laspy.read(path)
    payload = {
        "x": np.asarray(las.x, dtype=float),
        "y": np.asarray(las.y, dtype=float),
        "z": np.asarray(las.z, dtype=float),
    }
    if hasattr(las, "classification"):
        payload["classification"] = np.asarray(las.classification)
    if hasattr(las, "intensity"):
        payload["intensity"] = np.asarray(las.intensity)
    if hasattr(las, "return_number"):
        payload["return_number"] = np.asarray(las.return_number)
    if hasattr(las, "number_of_returns"):
        payload["number_of_returns"] = np.asarray(las.number_of_returns)
    if hasattr(las, "point_source_id"):
        payload["point_source_id"] = np.asarray(las.point_source_id)
    return payload


def _read_las(path: Path) -> SensorMetadata:
    import laspy

    meta = SensorMetadata(
        source_path=str(path),
        file_name=path.name,
        file_size_bytes=path.stat().st_size,
        sha256=sha256_file(path),
        sensor_family="lidar",
        product_type="point_cloud",
        file_format=_las_format_name(path),
    )
    with laspy.open(path) as reader:
        header = reader.header
        meta.point_count = int(header.point_count)
        meta.point_format = int(header.point_format.id)
        meta.las_version = f"{header.version.major}.{header.version.minor}"
        meta.bbox = [
            float(header.mins[0]),
            float(header.mins[1]),
            float(header.maxs[0]),
            float(header.maxs[1]),
        ]
        meta.platform_make = _decode(getattr(header, "system_identifier", None))
        meta.sensor_model = _decode(getattr(header, "generating_software", None))
        meta.scanner_info = {
            "system_identifier": meta.platform_make,
            "generating_software": meta.sensor_model,
            "file_creation_day": getattr(header, "creation_date", None).isoformat()
            if getattr(header, "creation_date", None)
            else None,
            "scales": [float(v) for v in header.scales],
            "offsets": [float(v) for v in header.offsets],
            "uuid": str(getattr(header, "uuid", "")),
        }
        created = getattr(header, "creation_date", None)
        if created:
            raw, utc, note = parse_timestamp(created.isoformat(), assume_utc_if_naive=True)
            meta.timestamp_raw = raw
            meta.timestamp_utc = utc
            meta.timezone_note = note or "LAS creation date stored as a calendar date."

        crs = None
        try:
            crs = header.parse_crs()
        except Exception:
            crs = None
        if crs is None:
            # VLRs sometimes hold WKT even when laspy cannot build a CRS object.
            for vlr in header.vlrs:
                text = _vlr_text(vlr)
                if text and ("PROJCS" in text or "GEOGCS" in text or "COMPD_CS" in text or "PROJCRS" in text):
                    crs = parse_crs(text)
                    if crs:
                        break
        _apply_crs(meta, crs)

        # Classification counts need the points. Keep this cheap for small files
        # and sample large files so ingest still finishes.
        classifications: Counter[int] = Counter()
        gps_times: list[float] = []
        n = 0
        for chunk in reader.chunk_iterator(250_000):
            n += len(chunk)
            if hasattr(chunk, "classification"):
                values, counts = np.unique(np.asarray(chunk.classification), return_counts=True)
                for value, count in zip(values, counts):
                    classifications[int(value)] += int(count)
            if hasattr(chunk, "gps_time") and len(gps_times) < 5:
                gps_times.extend(float(v) for v in np.asarray(chunk.gps_time)[:5])
            if n >= 2_000_000:
                meta.warnings.append(
                    "Classification counts were sampled from the first 2 million points."
                )
                break
        meta.classifications = {
            ASPRS_CLASS_NAMES.get(code, f"class_{code}"): count
            for code, count in sorted(classifications.items())
        }
        if gps_times:
            # LAS GPS time may be GPS week seconds or adjusted standard GPS time.
            # We store the first value and convert only when it looks like
            # adjusted standard GPS time (seconds since 1980-01-06 minus 1e9).
            first = gps_times[0]
            meta.extra["gps_time_first"] = first
            if first > 1_000_000_000:
                try:
                    meta.timestamp_utc = gps_seconds_to_utc(first)
                    meta.timezone_note = (
                        "Converted LAS GPS time to UTC assuming Adjusted Standard GPS Time "
                        "and 18 leap seconds. Confirm this against the flight log."
                    )
                except Exception:
                    meta.warnings.append("LAS GPS time was present but could not be converted to UTC.")

    _flag_lidar_missing(meta)
    return meta


def _read_e57(path: Path) -> SensorMetadata:
    meta = SensorMetadata(
        source_path=str(path),
        file_name=path.name,
        file_size_bytes=path.stat().st_size,
        sha256=sha256_file(path),
        sensor_family="lidar",
        product_type="point_cloud",
        file_format="E57",
    )
    try:
        import pye57
    except ImportError:
        meta.warnings.append("pye57 is not installed, so this E57 file could not be opened.")
        meta.mark_missing("crs", "point_count", "timestamp")
        return meta

    try:
        e57 = pye57.E57(str(path))
        scan_count = e57.scan_count
        total = 0
        bbox = None
        for index in range(scan_count):
            header = e57.get_header(index)
            total += int(header.point_count)
            data = e57.read_scan(index, ignore_missing_fields=True)
            xs = np.asarray(data["cartesianX"], dtype=float)
            ys = np.asarray(data["cartesianY"], dtype=float)
            if xs.size:
                scan_box = [float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())]
                bbox = scan_box if bbox is None else [
                    min(bbox[0], scan_box[0]),
                    min(bbox[1], scan_box[1]),
                    max(bbox[2], scan_box[2]),
                    max(bbox[3], scan_box[3]),
                ]
        meta.point_count = total
        meta.bbox = bbox
        meta.scanner_info = {"scan_count": scan_count, "library": "pye57"}
        meta.warnings.append(
            "E57 files often have no map CRS. Coordinates may be local scanner space until a surveyor registers them."
        )
    except Exception as exc:
        meta.warnings.append(f"E57 read failed: {exc}")
    _flag_lidar_missing(meta)
    return meta


def _load_e57_xyz(path: Path) -> dict[str, np.ndarray]:
    import pye57

    e57 = pye57.E57(str(path))
    xs, ys, zs = [], [], []
    for index in range(e57.scan_count):
        data = e57.read_scan(index, ignore_missing_fields=True)
        xs.append(np.asarray(data["cartesianX"], dtype=float))
        ys.append(np.asarray(data["cartesianY"], dtype=float))
        zs.append(np.asarray(data["cartesianZ"], dtype=float))
    return {
        "x": np.concatenate(xs) if xs else np.array([]),
        "y": np.concatenate(ys) if ys else np.array([]),
        "z": np.concatenate(zs) if zs else np.array([]),
    }


def _las_format_name(path: Path) -> str:
    name = path.name.lower()
    if name.endswith(".copc.laz"):
        return "COPC"
    if path.suffix.lower() == ".laz":
        return "LAZ"
    return "LAS"


def _apply_crs(meta: SensorMetadata, crs: Any) -> None:
    summary = crs_summary(crs)
    for key, value in summary.items():
        setattr(meta, key, value)


def _flag_lidar_missing(meta: SensorMetadata) -> None:
    if not meta.crs_wkt:
        meta.mark_missing("crs")
        meta.warnings.append("No coordinate system was found in the point-cloud header.")
    if meta.height_type in (None, "unknown"):
        meta.mark_missing("vertical_datum")
        meta.warnings.append(
            "Vertical datum is missing. Heights might be ellipsoid or sea-level; do not mix them."
        )
    if not meta.timestamp_utc:
        meta.mark_missing("timestamp_utc")
    if not meta.point_count:
        meta.mark_missing("point_count")


def _decode(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="ignore")
    text = str(value).strip("\x00 ").strip()
    return text or None


def _vlr_text(vlr: Any) -> str | None:
    for attr in ("string", "parsed_body", "record_data"):
        raw = getattr(vlr, attr, None)
        if raw is None:
            continue
        if isinstance(raw, bytes):
            return raw.decode("utf-8", errors="ignore")
        return str(raw)
    return None
