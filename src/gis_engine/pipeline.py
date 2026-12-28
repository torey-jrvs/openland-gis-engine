"""End-to-end ingest and analytics for one file or a folder."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from gis_engine.analytics.brief import run_brief
from gis_engine.analytics.checkpoint import run_checkpoint_qa
from gis_engine.analytics.ground import run_ground_classification
from gis_engine.analytics.haul_road import run_haul_road
from gis_engine.analytics.hydrology import run_drainage
from gis_engine.analytics.indices import run_indices
from gis_engine.analytics.landfill import (
    run_airspace,
    run_change_detection,
    run_cover_thickness,
    run_cut_fill_task,
)
from gis_engine.analytics.later import (
    run_breaklines,
    run_crack_stub,
    run_energy_stub,
    run_lab_edd,
    run_permit_stub,
    run_powerline_stub,
    run_scada_stub,
    run_subsurface_stub,
)
from gis_engine.analytics.quarry import run_blast_bench, run_reconciliation
from gis_engine.analytics.result import AnalyticResult
from gis_engine.analytics.stockpile import run_stockpile_volumes
from gis_engine.analytics.terrain import run_slope
from gis_engine.analytics.thermal_analytics import run_thermal_hotspots
from gis_engine.analytics.wind import run_wind_attribution
from gis_engine.detect import detect_file, discover_files
from gis_engine.io_utils import ensure_dir, write_json
from gis_engine.qa.ingest import review_metadata_collection
from gis_engine.readers.dispatch import read_metadata
from gis_engine.report import write_markdown_report
from gis_engine.schema import SensorMetadata


def run_pipeline(
    target: Path,
    out_dir: Path,
    compare: Path | None = None,
    checkpoints: Path | None = None,
    final_grade: Path | None = None,
    tickets: Path | None = None,
    wells: Path | None = None,
    weather: Path | None = None,
    monitors: Path | None = None,
    centerline: Path | None = None,
    belt: Path | None = None,
    volumes_csv: Path | None = None,
    edd: Path | None = None,
    base_elevation: float | None = None,
    density: float | None = None,
) -> dict[str, Any]:
    target = Path(target)
    out_dir = ensure_dir(Path(out_dir))
    files = discover_files(target)
    records: list[SensorMetadata] = []
    detections = []
    for path in files:
        detected = detect_file(path)
        detections.append({"path": str(path), **detected})
        if detected["reader"] in {"lidar", "raster", "photo", "thermal", "multispectral"}:
            records.append(read_metadata(path))

    qa = review_metadata_collection(records)
    write_json(out_dir / "metadata.json", [r.to_dict() for r in records])
    write_json(out_dir / "ingest_qa.json", qa)

    by_family = _index_records(records, files)
    elevation = _first_existing(
        by_family.get("dtm"),
        by_family.get("dsm"),
        compare if compare and compare.suffix.lower() in {".tif", ".tiff"} else None,
    )
    dsm = _first_existing(by_family.get("dsm"), elevation)
    lidar = by_family.get("lidar")
    thermal = by_family.get("thermal")
    multispectral = by_family.get("multispectral")
    before = elevation
    after = compare if compare else None

    results: list[AnalyticResult] = []
    results.append(
        AnalyticResult(
            task_id="AI-01",
            name="Automated Survey Ingest, CRS & Datum Verification",
            status="ok" if qa["status"] != "fail" else "warn",
            summary=f"Ingest QA status: {qa['status']} across {qa['file_count']} sensor files.",
            metrics={"qa_status": qa["status"], "file_count": qa["file_count"]},
            assumptions=qa["assumptions"],
            warnings=[c["message"] for c in qa.get("conflicts") or []],
            outputs={"ingest_qa": str(out_dir / "ingest_qa.json"), "metadata": str(out_dir / "metadata.json")},
        )
    )

    surface_for_z = dsm or elevation
    results.append(run_checkpoint_qa(checkpoints, Path(surface_for_z) if surface_for_z else (Path(lidar) if lidar else None), out_dir))
    results.append(run_ground_classification(Path(lidar) if lidar else None, out_dir, crs=_crs_of(records, lidar)))
    results.append(run_stockpile_volumes(Path(dsm) if dsm else None, out_dir, base_elevation=base_elevation, density_t_per_m3=density))

    current_surface = Path(dsm) if dsm else None
    results.append(run_airspace(current_surface, Path(final_grade) if final_grade else None, out_dir, tickets))

    if after and before:
        results.append(run_cover_thickness(Path(before), Path(after), out_dir))
        change = run_change_detection(Path(before), Path(after), out_dir)
        results.append(change)
        slope = run_slope(Path(after), out_dir)
        # Keep AI-07 as the change result, and attach slope metrics.
        change.metrics["slope"] = slope.metrics
        change.outputs.update({f"slope_{k}": v for k, v in slope.outputs.items()})
        change.assumptions.extend(slope.assumptions)
        results.append(run_cut_fill_task(Path(before), Path(after), out_dir))
    else:
        results.append(run_cover_thickness(None, None, out_dir))
        slope = run_slope(Path(dsm) if dsm else None, out_dir)
        slope.task_id = "AI-07"
        slope.name = "Differential Settlement, Side-Slope & Tension-Crack Monitor"
        if slope.status == "ok":
            slope.summary = "Only one survey date was available, so settlement was not computed. " + slope.summary
            slope.warnings.append("Provide --compare with a second DSM/DTM to measure settlement or cut/fill.")
        results.append(slope)
        results.append(run_cut_fill_task(None, None, out_dir))

    results.append(run_thermal_hotspots(Path(thermal) if thermal else None, out_dir, wells, task_id="AI-08"))
    results.append(run_haul_road(Path(dsm) if dsm else None, Path(centerline) if centerline else None, out_dir))
    results.append(run_blast_bench(Path(dsm) if dsm else None, out_dir))
    vol_csv = volumes_csv or (out_dir / "stockpile_volumes.csv")
    results.append(run_reconciliation(Path(vol_csv) if Path(vol_csv).exists() else None, tickets, belt, out_dir))
    results.append(run_drainage(Path(dsm) if dsm else None, out_dir))
    results.append(run_wind_attribution(Path(weather) if weather else None, Path(monitors) if monitors else None, out_dir))
    results.append(run_breaklines(Path(dsm) if dsm else None, out_dir))
    results.append(run_thermal_hotspots(Path(thermal) if thermal else None, out_dir, wells, task_id="AI-16"))
    results.append(run_crack_stub())
    results.append(run_powerline_stub())
    results.append(run_lab_edd(Path(edd) if edd else None, out_dir))
    results.append(run_permit_stub())
    results.append(run_indices(Path(multispectral) if multispectral else None, out_dir))
    results.append(run_scada_stub())
    results.append(run_energy_stub())
    results.append(run_subsurface_stub())

    brief = run_brief(qa, results, out_dir, [str(p) for p in files])
    results.append(brief)

    payload = {
        "input": str(target),
        "detections": detections,
        "metadata": [r.to_dict() for r in records],
        "ingest_qa": qa,
        "results": [r.to_dict() for r in results],
    }
    write_json(out_dir / "report.json", payload)
    write_markdown_report(out_dir / "report.md", payload)
    return payload


def _index_records(records: list[SensorMetadata], files: list[Path]) -> dict[str, str]:
    index: dict[str, str] = {}
    for record in records:
        if record.sensor_family == "lidar" and "lidar" not in index:
            index["lidar"] = record.source_path
        name = Path(record.source_path).name.lower()
        if record.product_type == "dsm" and "later" not in name and "compare" not in name:
            if "dsm" not in index or "dsm" in name:
                index["dsm"] = record.source_path
        if record.product_type == "dtm" and "dtm" not in index:
            index["dtm"] = record.source_path
        if record.sensor_family == "thermal" and record.product_type == "thermal" and "thermal" not in index:
            index["thermal"] = record.source_path
        if record.sensor_family == "thermal" and "thermal" not in index:
            index["thermal"] = record.source_path
        if record.sensor_family == "multispectral" and (record.band_count or 0) >= 4:
            index["multispectral"] = record.source_path
        elif record.sensor_family == "multispectral" and "multispectral" not in index:
            index["multispectral"] = record.source_path
        if record.product_type == "orthomosaic" and "ortho" not in index:
            index["ortho"] = record.source_path
    return index


def _first_existing(*paths: str | Path | None) -> str | None:
    for path in paths:
        if path:
            return str(path)
    return None


def _crs_of(records: list[SensorMetadata], lidar_path: str | None):
    if not lidar_path:
        return None
    for record in records:
        if record.source_path == lidar_path:
            return record.crs_wkt
    return None
