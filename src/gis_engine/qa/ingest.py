"""AI-01: check CRS, units, vertical datum, NoData, and timestamp problems."""

from __future__ import annotations

from collections import Counter
from typing import Any

from gis_engine.schema import SensorMetadata


def review_one(meta: SensorMetadata) -> dict[str, Any]:
    flags: list[dict[str, str]] = []
    if not meta.crs_wkt and meta.sensor_family in {"lidar", "photogrammetry", "thermal", "multispectral"}:
        if meta.product_type not in {"raw_image", "thermal_image", "multispectral_image"}:
            flags.append(_flag("missing_crs", "high", "No map coordinate system is stored on this file."))
    if meta.horizontal_unit_code == "ftUS":
        flags.append(
            _flag(
                "us_survey_foot",
                "medium",
                "Horizontal unit is the US survey foot. Mixing this with international feet shifts California State Plane coordinates by several feet.",
            )
        )
    if meta.horizontal_unit_code == "ft":
        flags.append(
            _flag(
                "international_foot",
                "medium",
                "Horizontal unit is the international foot. Confirm every other layer uses the same foot.",
            )
        )
    if meta.product_type in {"dsm", "dtm", "dem", "point_cloud"} and meta.height_type in {None, "unknown"}:
        flags.append(
            _flag(
                "missing_vertical_datum",
                "high",
                "Vertical datum is missing. Ellipsoid height and sea-level height differ by about 30-35 m in Southern California.",
            )
        )
    if meta.height_type == "ellipsoidal":
        flags.append(
            _flag(
                "ellipsoidal_height",
                "high",
                "Heights look ellipsoidal (GPS globe), not orthometric (sea level). Convert with the project geoid before volumes or drainage.",
            )
        )
    if meta.nodata is None and meta.product_type in {"dsm", "dtm", "dem", "thermal"}:
        flags.append(
            _flag(
                "undeclared_nodata",
                "high",
                "No NoData value is declared. Subtracting surfaces can turn empty borders into fake cliffs or pits.",
            )
        )
    if meta.timestamp_raw and not meta.timestamp_utc:
        flags.append(
            _flag(
                "timestamp_not_utc",
                "medium",
                meta.timezone_note or "Timestamp could not be normalized to UTC.",
            )
        )
    if meta.rtk_status in {"float", "single", "failed"}:
        flags.append(
            _flag(
                "rtk_not_fixed",
                "high",
                f"RTK status is {meta.rtk_status}. Positions may be off by decimetres or metres.",
            )
        )
    status = "fail" if any(f["severity"] == "high" for f in flags) else ("warn" if flags else "pass")
    return {
        "task_id": "AI-01",
        "file": meta.file_name,
        "status": status,
        "flags": flags,
        "missing_fields": meta.missing_fields,
        "assumptions": [
            "This check reads file headers and tags only. It does not re-survey the site.",
            "A pass means the metadata looks consistent, not that the survey is accurate.",
        ],
    }


def review_metadata_collection(records: list[SensorMetadata]) -> dict[str, Any]:
    per_file = [review_one(record) for record in records]
    conflicts: list[dict[str, str]] = []

    units = {r.horizontal_unit_code for r in records if r.horizontal_unit_code}
    if "ftUS" in units and "ft" in units:
        conflicts.append(
            _flag(
                "foot_mismatch",
                "high",
                "Some files use US survey feet and others use international feet. Reproject before any overlay or volume.",
            )
        )
    if "m" in units and ({"ft", "ftUS"} & units):
        conflicts.append(
            _flag(
                "metre_foot_mismatch",
                "high",
                "Some files are in metres and others are in feet.",
            )
        )

    height_types = {r.height_type for r in records if r.height_type and r.height_type != "unknown"}
    if "ellipsoidal" in height_types and "orthometric" in height_types:
        conflicts.append(
            _flag(
                "geoid_ellipsoid_mix",
                "high",
                "One file looks ellipsoidal and another looks orthometric. Mixing them ruins cut/fill and drainage.",
            )
        )

    geoids = {r.geoid_model for r in records if r.geoid_model}
    if len(geoids) > 1:
        conflicts.append(
            _flag(
                "geoid_version_mismatch",
                "high",
                f"More than one geoid model is tagged: {', '.join(sorted(geoids))}.",
            )
        )

    epsgs = {r.crs_epsg for r in records if r.crs_epsg}
    if len(epsgs) > 1:
        conflicts.append(
            _flag(
                "crs_mismatch",
                "high",
                f"Files use different EPSG codes: {', '.join(str(v) for v in sorted(epsgs))}.",
            )
        )

    high = sum(1 for item in per_file if item["status"] == "fail") + sum(
        1 for c in conflicts if c["severity"] == "high"
    )
    return {
        "task_id": "AI-01",
        "name": "Automated Survey Ingest, CRS & Datum Verification",
        "status": "fail" if high else ("warn" if any(i["status"] == "warn" for i in per_file) or conflicts else "pass"),
        "file_count": len(records),
        "files": per_file,
        "conflicts": conflicts,
        "unit_counts": dict(Counter(r.horizontal_unit_code or "unknown" for r in records)),
        "assumptions": [
            "Vertical datum is taken from the CRS or from explicit tags. If both are missing, the file is flagged rather than guessed.",
            "US survey foot vs international foot is detected from the CRS unit conversion factor.",
        ],
    }


def _flag(code: str, severity: str, message: str) -> dict[str, str]:
    return {"code": code, "severity": severity, "message": message}
