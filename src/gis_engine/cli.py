"""Command-line entry point.

Examples:
    gis-engine inspect path/to/file.las
    gis-engine analyze path/to/folder --out outputs/run1
    gis-engine demo --out outputs/demo
    gis-engine tasks
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from gis_engine.analytics.registry import TASKS
from gis_engine.detect import detect_file, discover_files
from gis_engine.pipeline import run_pipeline
from gis_engine.readers.dispatch import read_metadata
from gis_engine.synthetic import write_demo_dataset


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gis-engine",
        description="Read Landgazzer drone survey files, check metadata, and run analytics.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    inspect_p = sub.add_parser("inspect", help="Detect sensor type and print normalized metadata.")
    inspect_p.add_argument("target", type=Path)

    analyze_p = sub.add_parser("analyze", help="Auto-detect files, run QA and analytics, write a report.")
    analyze_p.add_argument("target", type=Path)
    analyze_p.add_argument("--out", type=Path, default=Path("outputs/latest"))
    analyze_p.add_argument("--compare", type=Path, help="Second DSM/DTM for change detection and cover thickness.")
    analyze_p.add_argument("--checkpoints", type=Path, help="Independent checkpoint CSV with x,y,z.")
    analyze_p.add_argument("--final-grade", type=Path, help="Permitted landfill final-grade GeoTIFF.")
    analyze_p.add_argument("--tickets", type=Path, help="Scale-house ticket CSV.")
    analyze_p.add_argument("--wells", type=Path, help="Landfill gas wellhead CSV.")
    analyze_p.add_argument("--weather", type=Path, help="Weather CSV with wind_dir_deg.")
    analyze_p.add_argument("--monitors", type=Path, help="Fence-line monitor CSV with role,value.")
    analyze_p.add_argument("--centerline", type=Path, help="Haul-road centerline GeoJSON.")
    analyze_p.add_argument("--belt", type=Path, help="Belt-scale CSV.")
    analyze_p.add_argument("--edd", type=Path, help="Lab EDD CSV.")
    analyze_p.add_argument("--base-elevation", type=float, default=None, help="Known stockpile base elevation.")
    analyze_p.add_argument("--density", type=float, help="Material density in tonnes per cubic metre.")

    demo_p = sub.add_parser("demo", help="Write small synthetic samples and run the full pipeline.")
    demo_p.add_argument("--out", type=Path, default=Path("outputs/demo"))

    sub.add_parser("tasks", help="List AI Task IDs and whether each one is implemented.")

    args = parser.parse_args(argv)
    if args.command == "inspect":
        return _inspect(args.target)
    if args.command == "analyze":
        payload = run_pipeline(
            args.target,
            args.out,
            compare=args.compare,
            checkpoints=args.checkpoints,
            final_grade=args.final_grade,
            tickets=args.tickets,
            wells=args.wells,
            weather=args.weather,
            monitors=args.monitors,
            centerline=args.centerline,
            belt=args.belt,
            edd=args.edd,
            base_elevation=args.base_elevation,
            density=args.density,
        )
        print(f"Wrote report to {args.out / 'report.md'}")
        print(f"Ingest QA: {payload['ingest_qa']['status']}")
        return 0
    if args.command == "demo":
        sample_dir = args.out / "samples"
        extras = write_demo_dataset(sample_dir)
        payload = run_pipeline(
            sample_dir,
            args.out / "results",
            compare=extras["compare"],
            checkpoints=extras["checkpoints"],
            final_grade=extras["final_grade"],
            tickets=extras["tickets"],
            wells=extras["wells"],
            weather=extras["weather"],
            monitors=extras["monitors"],
            centerline=extras["centerline"],
            belt=extras["belt"],
            edd=extras["edd"],
            base_elevation=extras.get("base_elevation"),
            density=extras["density"],
        )
        print(f"Demo samples: {sample_dir}")
        print(f"Demo report: {args.out / 'results' / 'report.md'}")
        print(f"Ingest QA: {payload['ingest_qa']['status']}")
        return 0
    if args.command == "tasks":
        for task_id, info in TASKS.items():
            print(f"{task_id}  {info['priority']:16}  {info['status']:18}  {info['name']}")
        return 0
    return 1


def _inspect(target: Path) -> int:
    files = discover_files(target)
    if not files:
        print(f"No readable survey files found in {target}", file=sys.stderr)
        return 1
    payload = []
    for path in files:
        detected = detect_file(path)
        record = None
        if detected["reader"] in {"lidar", "raster", "photo", "thermal", "multispectral"}:
            record = read_metadata(path).to_dict()
        payload.append({"path": str(path), "detected": detected, "metadata": record})
    print(json.dumps(payload, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
