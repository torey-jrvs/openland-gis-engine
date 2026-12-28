"""AI-09: sample a haul-road centerline and flag steep grade or missing width data."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from shapely.geometry import LineString, shape

from gis_engine.analytics.grid import slope_degrees, masked_elevation
from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.constants import HAUL_ROAD_MAX_GRADE_PERCENT, HAUL_ROAD_SAMPLE_SPACING_FT
from gis_engine.io_utils import write_csv, write_geojson
from gis_engine.readers.raster import read_raster_array, read_raster_metadata


NAME = "Quarry Haul-Road Safety Berm, Grade & Width Auditor"


def run_haul_road(
    surface_path: Path | None,
    centerline_path: Path | None,
    out_dir: Path,
    max_grade_percent: float = HAUL_ROAD_MAX_GRADE_PERCENT,
) -> AnalyticResult:
    if surface_path is None:
        return skipped("AI-09", NAME, "Haul-road checks need an elevation surface.")
    if centerline_path is None or not Path(centerline_path).exists():
        return skipped(
            "AI-09",
            NAME,
            "No haul-road centerline GeoJSON was provided. Automatic centerline extraction is not in this first version.",
        )
    meta = read_raster_metadata(surface_path)
    array, profile = read_raster_array(surface_path)
    if array.ndim == 3:
        return skipped("AI-09", NAME, "Haul-road checks need a single-band elevation surface.")
    dem = masked_elevation(array, profile.get("nodata"))
    line = _read_line(centerline_path)
    spacing = HAUL_ROAD_SAMPLE_SPACING_FT if meta.horizontal_unit_code in {"ft", "ftUS"} else 3.048
    distances = np.arange(0, line.length + spacing, spacing)
    rows = []
    flags = []
    with rasterio.open(surface_path) as src:
        samples = []
        for dist in distances:
            pt = line.interpolate(float(dist))
            try:
                z = next(src.sample([(pt.x, pt.y)]))[0]
            except Exception:
                z = np.nan
            if src.nodata is not None and z == src.nodata:
                z = np.nan
            samples.append((dist, pt.x, pt.y, float(z) if np.isfinite(z) else np.nan))
    for i in range(1, len(samples)):
        d0, x0, y0, z0 = samples[i - 1]
        d1, x1, y1, z1 = samples[i]
        run = float(np.hypot(x1 - x0, y1 - y0)) or spacing
        grade = None if not (np.isfinite(z0) and np.isfinite(z1)) else 100.0 * (z1 - z0) / run
        row = {"distance": d1, "x": x1, "y": y1, "z": z1, "grade_percent": grade}
        rows.append(row)
        if grade is not None and abs(grade) > max_grade_percent:
            flags.append({**row, "flag": "steep_grade"})

    write_csv(out_dir / "haul_road_profile.csv", rows)
    features = [
        {
            "type": "Feature",
            "properties": flag,
            "geometry": {"type": "Point", "coordinates": [flag["x"], flag["y"]]},
        }
        for flag in flags
    ]
    write_geojson(out_dir / "haul_road_flags.geojson", features, meta.crs_name)
    slope = slope_degrees(dem, profile["transform"])
    return AnalyticResult(
        task_id="AI-09",
        name=NAME,
        status="ok",
        summary=f"Sampled {len(rows)} stations. {len(flags)} exceed {max_grade_percent:.1f}% grade.",
        metrics={
            "station_count": len(rows),
            "steep_count": len(flags),
            "max_abs_grade_percent": float(np.nanmax(np.abs([r["grade_percent"] for r in rows if r["grade_percent"] is not None])))
            if rows
            else None,
            "median_site_slope_deg": float(np.nanmedian(slope)),
        },
        assumptions=[
            f"Grade is sampled every {HAUL_ROAD_SAMPLE_SPACING_FT:.0f} feet (or 3.048 m) along the supplied centerline.",
            f"Steep grade is flagged above {max_grade_percent:.1f} percent, the inventory screening value.",
            "Berm height and road width need cross-sections. This version flags grade only unless those measurements are added later.",
            "MSHA berm height is typically half the largest truck tire diameter. That check is not automatic yet.",
        ],
        warnings=["Temporary construction ramps can look like defects. An engineer should dismiss those."],
        outputs={
            "profile_csv": str(out_dir / "haul_road_profile.csv"),
            "flags_geojson": str(out_dir / "haul_road_flags.geojson"),
        },
        tables={"stations": rows, "flags": flags},
    )


def _read_line(path: Path) -> LineString:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("type") == "FeatureCollection":
        geom = data["features"][0]["geometry"]
    elif data.get("type") == "Feature":
        geom = data["geometry"]
    else:
        geom = data
    line = shape(geom)
    if line.geom_type == "MultiLineString":
        line = list(line.geoms)[0]
    if not isinstance(line, LineString):
        raise ValueError("Centerline GeoJSON must contain a LineString.")
    return line
