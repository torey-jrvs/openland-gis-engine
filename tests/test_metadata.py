from __future__ import annotations

from pathlib import Path

from gis_engine.crs import crs_summary, parse_crs
from gis_engine.detect import detect_file
from gis_engine.qa.ingest import review_metadata_collection
from gis_engine.readers.dispatch import read_metadata
from gis_engine.readers.photo import interpret_rtk
from gis_engine.schema import SensorMetadata


def test_detect_four_sensor_families(demo_dir: Path) -> None:
    assert detect_file(demo_dir / "site_lidar.las")["sensor_family"] == "lidar"
    assert detect_file(demo_dir / "site_dsm.tif")["product_type"] == "dsm"
    assert detect_file(demo_dir / "site_thermal_celsius.tif")["sensor_family"] == "thermal"
    assert detect_file(demo_dir / "site_multispectral.tif")["sensor_family"] == "multispectral"
    assert detect_file(demo_dir / "flight_dji.jpg")["sensor_family"] == "photogrammetry"


def test_lidar_metadata_has_crs_and_points(demo_dir: Path) -> None:
    meta = read_metadata(demo_dir / "site_lidar.las")
    assert meta.sensor_family == "lidar"
    assert meta.point_count and meta.point_count > 100
    assert meta.point_format is not None
    assert meta.crs_epsg == 32611
    assert meta.horizontal_unit_code == "m"
    assert meta.height_type == "orthometric"
    assert meta.sha256


def test_dsm_metadata_declares_nodata(demo_dir: Path) -> None:
    meta = read_metadata(demo_dir / "site_dsm.tif")
    assert meta.product_type == "dsm"
    assert meta.nodata == -9999.0
    assert meta.crs_epsg == 32611
    assert meta.gsd_m == 1.0
    assert meta.height_type == "orthometric"


def test_dji_photo_reads_rtk_and_gimbal(demo_dir: Path) -> None:
    meta = read_metadata(demo_dir / "flight_dji.jpg")
    assert meta.rtk_status == "fixed"
    assert meta.gimbal_pitch_deg == -90.0
    assert meta.relative_altitude_m == 80.0
    assert interpret_rtk("50") == "fixed"
    assert interpret_rtk("40") == "float"


def test_thermal_and_ms_metadata(demo_dir: Path) -> None:
    thermal = read_metadata(demo_dir / "site_thermal_celsius.tif")
    assert thermal.sensor_family == "thermal"
    assert thermal.thermal_units == "celsius"
    ms = read_metadata(demo_dir / "site_multispectral.tif")
    assert ms.band_count == 5
    assert ms.extra.get("band_names") == ["blue", "green", "red", "rededge", "nir"]


def test_us_survey_foot_vs_international_foot() -> None:
    us = crs_summary(parse_crs("EPSG:2229"))
    metres = crs_summary(parse_crs("EPSG:32611"))
    assert us["horizontal_unit_code"] == "ftUS"
    assert metres["horizontal_unit_code"] == "m"
    intl_wkt = """
    PROJCS["Example international foot",
        GEOGCS["NAD83",
            DATUM["North_American_Datum_1983",
                SPHEROID["GRS 1980",6378137,298.257222101]],
            PRIMEM["Greenwich",0],
            UNIT["degree",0.0174532925199433]],
        PROJECTION["Lambert_Conformal_Conic_2SP"],
        PARAMETER["latitude_of_origin",33.5],
        PARAMETER["central_meridian",-118],
        PARAMETER["standard_parallel_1",35.4666666666667],
        PARAMETER["standard_parallel_2",34.0333333333333],
        PARAMETER["false_easting",6561666.667],
        PARAMETER["false_northing",1640416.667],
        UNIT["foot",0.3048]]
    """
    intl = crs_summary(parse_crs(intl_wkt))
    assert intl["horizontal_unit_code"] == "ft"


def test_ingest_flags_missing_vertical_and_unit_conflict() -> None:
    a = SensorMetadata(
        file_name="a.tif",
        sensor_family="photogrammetry",
        product_type="dsm",
        crs_wkt="dummy",
        horizontal_unit_code="ftUS",
        height_type="unknown",
        nodata=-9999,
    )
    b = SensorMetadata(
        file_name="b.tif",
        sensor_family="photogrammetry",
        product_type="dsm",
        crs_wkt="dummy",
        horizontal_unit_code="ft",
        height_type="ellipsoidal",
        nodata=-9999,
    )
    qa = review_metadata_collection([a, b])
    codes = {c["code"] for c in qa["conflicts"]}
    assert "foot_mismatch" in codes
    assert qa["status"] == "fail"
