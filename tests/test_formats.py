from __future__ import annotations

from pathlib import Path

import laspy
import numpy as np
import pye57

from gis_engine.readers.dispatch import read_metadata
from gis_engine.readers.lidar import load_lidar_xyz


def test_laz_roundtrip(demo_dir: Path, tmp_path: Path) -> None:
    las = laspy.read(demo_dir / "site_lidar.las")
    laz_path = tmp_path / "site_lidar.laz"
    las.write(laz_path)
    meta = read_metadata(laz_path)
    assert meta.file_format == "LAZ"
    assert meta.point_count == las.header.point_count


def test_e57_read(tmp_path: Path) -> None:
    path = tmp_path / "scan.e57"
    with pye57.E57(str(path), mode="w") as writer:
        writer.write_scan_raw(
            {
                "cartesianX": np.array([0.0, 1.0, 2.0, 3.0]),
                "cartesianY": np.array([0.0, 0.5, 1.0, 1.5]),
                "cartesianZ": np.array([10.0, 10.2, 10.1, 10.4]),
            }
        )
    meta = read_metadata(path)
    assert meta.file_format == "E57"
    assert meta.point_count == 4
    cloud = load_lidar_xyz(path)
    assert cloud["z"].size == 4
