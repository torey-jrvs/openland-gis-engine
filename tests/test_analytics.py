from __future__ import annotations

from pathlib import Path

import numpy as np

from gis_engine.analytics.checkpoint import run_checkpoint_qa
from gis_engine.analytics.ground import classify_ground_points, run_ground_classification
from gis_engine.analytics.hydrology import run_drainage
from gis_engine.analytics.indices import ndvi, run_indices
from gis_engine.analytics.landfill import run_airspace, run_change_detection, run_cover_thickness
from gis_engine.analytics.later import run_lab_edd, run_scada_stub
from gis_engine.analytics.stockpile import run_stockpile_volumes
from gis_engine.analytics.terrain import run_slope
from gis_engine.analytics.thermal_analytics import run_thermal_hotspots
from gis_engine.analytics.wind import circular_mean_deg, run_wind_attribution
from gis_engine.readers.lidar import load_lidar_xyz


def test_ndvi_known_values() -> None:
    nir = np.array([[0.5, 0.2]])
    red = np.array([[0.1, 0.2]])
    out = ndvi(nir, red)
    assert abs(out[0, 0] - (0.4 / 0.6)) < 1e-9
    assert abs(out[0, 1] - 0.0) < 1e-9


def test_ground_filter_keeps_low_points() -> None:
    xs, ys, zs = [], [], []
    for x in range(12):
        for y in range(12):
            xs.append(x)
            ys.append(y)
            zs.append(10.0)
    # vegetation points
    xs.extend([3, 4, 5])
    ys.extend([3, 4, 5])
    zs.extend([14.0, 15.0, 13.5])
    mask = classify_ground_points(np.array(xs, float), np.array(ys, float), np.array(zs, float), cell=1.0)
    assert mask[:144].mean() > 0.8
    assert mask[144:].sum() <= 1


def test_stockpile_volume_positive(demo_dir: Path, tmp_path: Path) -> None:
    result = run_stockpile_volumes(demo_dir / "site_dsm.tif", tmp_path, min_height=0.6)
    assert result.status == "ok"
    assert result.metrics["pile_count"] >= 1
    assert result.metrics["total_volume_m3"] > 10
    assert (tmp_path / "stockpile_volumes.csv").exists()


def test_checkpoint_rmse_is_computed_not_invented(demo_dir: Path, tmp_path: Path) -> None:
    result = run_checkpoint_qa(demo_dir / "checkpoints.csv", demo_dir / "site_dsm.tif", tmp_path)
    assert result.status == "ok"
    assert result.metrics["rmse_z"] is not None
    assert result.metrics["rmse_z"] < 0.2
    assert "nssda_vertical_95" in result.metrics
    skipped = run_checkpoint_qa(None, demo_dir / "site_dsm.tif", tmp_path)
    assert skipped.status == "skipped"
    assert "rmse_z" not in skipped.metrics


def test_change_and_cover_and_airspace(demo_dir: Path, tmp_path: Path) -> None:
    change = run_change_detection(demo_dir / "site_dsm.tif", demo_dir / "site_dsm_later.tif", tmp_path)
    assert change.status == "ok"
    assert change.metrics["cut_m3"] > 0
    assert change.metrics["fill_m3"] > 0
    cover = run_cover_thickness(demo_dir / "site_dsm.tif", demo_dir / "site_dsm_later.tif", tmp_path)
    assert cover.status == "ok"
    air = run_airspace(demo_dir / "site_dsm.tif", demo_dir / "final_grade.tif", tmp_path, demo_dir / "tickets.csv")
    assert air.status == "ok"
    assert air.metrics["remaining_m3"] > 0
    assert air.metrics["ticket_tons"] == 39.2


def test_slope_drainage_thermal_indices_wind(demo_dir: Path, tmp_path: Path) -> None:
    slope = run_slope(demo_dir / "site_dtm.tif", tmp_path)
    assert slope.status == "ok"
    drain = run_drainage(demo_dir / "site_dtm.tif", tmp_path)
    assert drain.status == "ok"
    assert (tmp_path / "flow_accum.tif").exists()
    thermal = run_thermal_hotspots(demo_dir / "site_thermal_celsius.tif", tmp_path, demo_dir / "wells.csv")
    assert thermal.status == "ok"
    assert thermal.metrics["hotspot_count"] >= 1
    assert thermal.metrics["well_flag_count"] >= 1
    indices = run_indices(demo_dir / "site_multispectral.tif", tmp_path)
    assert indices.status == "ok"
    assert indices.metrics["ndvi_median"] > 0
    wind = run_wind_attribution(demo_dir / "weather.csv", demo_dir / "monitors.csv", tmp_path)
    assert wind.status == "ok"
    # 350, 10, 5 should average near north, not south.
    assert wind.metrics["vector_mean_wind_from_deg"] < 30 or wind.metrics["vector_mean_wind_from_deg"] > 330
    assert abs(circular_mean_deg(np.array([350.0, 10.0])) - 0.0) < 15 or abs(circular_mean_deg(np.array([350.0, 10.0])) - 360) < 15


def test_ground_classification_writes_dtm(demo_dir: Path, tmp_path: Path) -> None:
    result = run_ground_classification(demo_dir / "site_lidar.las", tmp_path, crs="EPSG:32611")
    assert result.status == "ok"
    assert result.metrics["ground_count"] > 0
    cloud = load_lidar_xyz(demo_dir / "site_lidar.las")
    assert cloud["x"].size == result.metrics["point_count"]


def test_edd_preserves_nondetect_and_stub(demo_dir: Path, tmp_path: Path) -> None:
    edd = run_lab_edd(demo_dir / "edd.csv", tmp_path)
    assert edd.status == "ok"
    assert edd.metrics["non_detect_count"] == 1
    stub = run_scada_stub()
    assert stub.status == "stub"
    assert stub.metrics["implemented"] is False
