from __future__ import annotations

from pathlib import Path

from gis_engine.cli import main
from gis_engine.pipeline import run_pipeline


def test_cli_tasks(capsys) -> None:
    assert main(["tasks"]) == 0
    out = capsys.readouterr().out
    assert "AI-01" in out
    assert "AI-25" in out


def test_cli_inspect(demo_dir: Path, capsys) -> None:
    assert main(["inspect", str(demo_dir / "site_lidar.las")]) == 0
    out = capsys.readouterr().out
    assert "lidar" in out
    assert "32611" in out


def test_pipeline_end_to_end(demo_dir: Path, demo_extras: dict, tmp_path: Path) -> None:
    out = tmp_path / "run"
    payload = run_pipeline(
        demo_dir,
        out,
        compare=demo_extras["compare"],
        checkpoints=demo_extras["checkpoints"],
        final_grade=demo_extras["final_grade"],
        tickets=demo_extras["tickets"],
        wells=demo_extras["wells"],
        weather=demo_extras["weather"],
        monitors=demo_extras["monitors"],
        centerline=demo_extras["centerline"],
        belt=demo_extras["belt"],
        edd=demo_extras["edd"],
        base_elevation=demo_extras["base_elevation"],
        density=demo_extras["density"],
    )
    assert (out / "report.md").exists()
    assert (out / "report.json").exists()
    assert (out / "brief.md").exists()
    families = {item["sensor_family"] for item in payload["detections"]}
    assert {"lidar", "photogrammetry", "thermal", "multispectral"} <= families
    by_id = {item["task_id"]: item for item in payload["results"]}
    for task_id in ["AI-01", "AI-02", "AI-03", "AI-04", "AI-05", "AI-06", "AI-07", "AI-08", "AI-12", "AI-21", "AI-25"]:
        assert by_id[task_id]["status"] in {"ok", "skipped", "warn"}
    assert by_id["AI-02"]["status"] == "ok"
    assert by_id["AI-04"]["metrics"]["total_volume_m3"] > 0
    assert by_id["AI-21"]["status"] == "ok"
    assert (out / "ndvi.tif").exists()
    assert by_id["AI-22"]["status"] == "stub"


def test_cli_demo(tmp_path: Path) -> None:
    out = tmp_path / "demo"
    assert main(["demo", "--out", str(out)]) == 0
    assert (out / "results" / "report.md").exists()
    assert (out / "samples" / "site_lidar.las").exists()
    assert (out / "samples" / "site_thermal_celsius.tif").exists()
    assert (out / "samples" / "site_multispectral.tif").exists()
    assert (out / "samples" / "site_dsm.tif").exists()
