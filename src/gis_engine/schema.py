"""One metadata record that every sensor reader fills in.

The rest of the engine never talks to LAS headers or EXIF tags directly.
It reads this common record, then flags anything missing or in conflict.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


SCHEMA_VERSION = "1.0"


@dataclass
class AccuracyInfo:
    """Accuracy numbers that came from the file or from a later checkpoint test.

    Empty fields mean the source did not provide a number. The engine never
    fills these in with guessed values.
    """

    horizontal_m: float | None = None
    vertical_m: float | None = None
    rmse_x: float | None = None
    rmse_y: float | None = None
    rmse_z: float | None = None
    source: str | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class SensorMetadata:
    """Normalized metadata for one LiDAR, photo, thermal, or multispectral file."""

    schema_version: str = SCHEMA_VERSION
    source_path: str = ""
    file_name: str = ""
    file_size_bytes: int | None = None
    sha256: str | None = None

    sensor_family: str = "unknown"  # lidar, photogrammetry, thermal, multispectral
    product_type: str = "unknown"  # point_cloud, dsm, dtm, orthomosaic, raw_image, ...
    file_format: str = "unknown"

    platform_make: str | None = None
    platform_model: str | None = None
    sensor_make: str | None = None
    sensor_model: str | None = None
    serial_number: str | None = None

    crs_wkt: str | None = None
    crs_epsg: int | None = None
    crs_name: str | None = None
    horizontal_unit: str | None = None  # metre, US survey foot, foot, degree
    horizontal_unit_code: str | None = None  # ftUS, ft, m, deg
    vertical_crs_name: str | None = None
    vertical_epsg: int | None = None
    vertical_unit: str | None = None
    height_type: str | None = None  # orthometric, ellipsoidal, unknown
    geoid_model: str | None = None
    epoch: str | None = None

    timestamp_raw: str | None = None
    timestamp_utc: str | None = None
    timezone_note: str | None = None

    bbox: list[float] | None = None  # minx, miny, maxx, maxy
    gsd_m: float | None = None
    width: int | None = None
    height: int | None = None
    band_count: int | None = None
    nodata: float | None = None
    point_count: int | None = None
    point_format: int | None = None
    las_version: str | None = None
    classifications: dict[str, int] = field(default_factory=dict)
    scanner_info: dict[str, Any] = field(default_factory=dict)

    gps_lat: float | None = None
    gps_lon: float | None = None
    gps_alt_m: float | None = None
    relative_altitude_m: float | None = None
    rtk_flag: str | None = None
    rtk_status: str | None = None
    gimbal_roll_deg: float | None = None
    gimbal_pitch_deg: float | None = None
    gimbal_yaw_deg: float | None = None
    flight_roll_deg: float | None = None
    flight_pitch_deg: float | None = None
    flight_yaw_deg: float | None = None
    focal_length_mm: float | None = None
    sensor_width_mm: float | None = None
    sensor_height_mm: float | None = None

    emissivity: float | None = None
    thermal_units: str | None = None
    thermal_conversion: str | None = None  # converted, raw_only, not_applicable
    band_name: str | None = None
    band_wavelength_nm: float | None = None
    irradiance: float | None = None
    reflectance_calibrated: bool | None = None

    accuracy: AccuracyInfo = field(default_factory=AccuracyInfo)
    extra: dict[str, Any] = field(default_factory=dict)
    missing_fields: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def mark_missing(self, *names: str) -> None:
        for name in names:
            if name not in self.missing_fields:
                self.missing_fields.append(name)
