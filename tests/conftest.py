from __future__ import annotations

from pathlib import Path

import pytest

from gis_engine.synthetic import write_demo_dataset


@pytest.fixture
def demo_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "samples"
    write_demo_dataset(folder)
    return folder


@pytest.fixture
def demo_extras(demo_dir: Path) -> dict:
    return {
        "compare": demo_dir / "site_dsm_later.tif",
        "checkpoints": demo_dir / "checkpoints.csv",
        "final_grade": demo_dir / "final_grade.tif",
        "tickets": demo_dir / "tickets.csv",
        "wells": demo_dir / "wells.csv",
        "weather": demo_dir / "weather.csv",
        "monitors": demo_dir / "monitors.csv",
        "centerline": demo_dir / "haul_centerline.geojson",
        "belt": demo_dir / "belt.csv",
        "edd": demo_dir / "edd.csv",
        "base_elevation": None,
        "density": 1.6,
    }
