"""AI-13: circular wind math and a straight-line upwind screening trajectory."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.io_utils import write_csv


NAME = "Fence-Line Dust, Odor & Methane Wind Back-Trajectory Attribution"


def circular_mean_deg(directions: np.ndarray) -> float:
    radians = np.deg2rad(directions)
    return float(np.rad2deg(np.arctan2(np.mean(np.sin(radians)), np.mean(np.cos(radians)))) % 360.0)


def run_wind_attribution(
    weather_csv: Path | None,
    monitors_csv: Path | None,
    out_dir: Path,
) -> AnalyticResult:
    if weather_csv is None or not Path(weather_csv).exists():
        return skipped("AI-13", NAME, "Need a weather CSV with wind_dir_deg (and optionally wind_speed).")
    weather = pd.read_csv(weather_csv)
    weather.columns = [c.strip().lower() for c in weather.columns]
    dir_col = next((c for c in weather.columns if c in {"wind_dir_deg", "wind_direction", "dir", "wd"}), None)
    if not dir_col:
        return skipped("AI-13", NAME, "Weather CSV needs a wind direction column such as wind_dir_deg.")
    directions = pd.to_numeric(weather[dir_col], errors="coerce").dropna().to_numpy()
    mean_dir = circular_mean_deg(directions)
    upwind = (mean_dir + 180.0) % 360.0
    metrics = {
        "sample_count": int(directions.size),
        "vector_mean_wind_from_deg": mean_dir,
        "upwind_bearing_deg": upwind,
    }
    speed_col = next((c for c in weather.columns if c in {"wind_speed", "wind_mph", "ws"}), None)
    if speed_col:
        metrics["mean_wind_speed"] = float(pd.to_numeric(weather[speed_col], errors="coerce").mean())

    rows = [{"metric": k, "value": v} for k, v in metrics.items()]
    monitor_note = "No monitor CSV was provided, so upwind vs downwind concentrations were not compared."
    if monitors_csv and Path(monitors_csv).exists():
        monitors = pd.read_csv(monitors_csv)
        monitors.columns = [c.strip().lower() for c in monitors.columns]
        if {"role", "value"}.issubset(monitors.columns):
            up = monitors.loc[monitors["role"].str.lower() == "upwind", "value"]
            down = monitors.loc[monitors["role"].str.lower() == "downwind", "value"]
            if len(up) and len(down):
                metrics["upwind_mean"] = float(pd.to_numeric(up, errors="coerce").mean())
                metrics["downwind_mean"] = float(pd.to_numeric(down, errors="coerce").mean())
                metrics["downwind_minus_upwind"] = metrics["downwind_mean"] - metrics["upwind_mean"]
                monitor_note = "Compared mean upwind and downwind monitor values from the role column."
    write_csv(out_dir / "wind_attribution.csv", rows)
    return AnalyticResult(
        task_id="AI-13",
        name=NAME,
        status="ok",
        summary=f"Vector-mean wind is from {mean_dir:.1f} degrees. Upwind bearing is {upwind:.1f} degrees.",
        metrics=metrics,
        assumptions=[
            "Wind direction is averaged with sine/cosine so 350 deg and 10 deg do not become 180 deg.",
            "The back-trajectory is a straight line opposite the mean wind. This is not HYSPLIT and does not model terrain or inversions.",
            monitor_note,
        ],
        warnings=["Calm winds below about 1 mph make vanes unreliable."],
        outputs={"wind_csv": str(out_dir / "wind_attribution.csv")},
    )
