"""AI-02: checkpoint RMSE in an ASPRS-style report. No invented accuracy."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import rasterio

from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.constants import (
    ASPRS_MIN_CHECKPOINTS_ED1,
    ASPRS_MIN_CHECKPOINTS_ED2,
    NSSDA_HORIZONTAL_95,
    NSSDA_VERTICAL_95,
)
from gis_engine.readers.lidar import load_lidar_xyz


NAME = "Drone Survey Accuracy & Checkpoint QA Auditor"


def run_checkpoint_qa(
    checkpoints_csv: Path | None,
    surface_path: Path | None,
    out_dir: Path | None = None,
) -> AnalyticResult:
    if checkpoints_csv is None or not Path(checkpoints_csv).exists():
        return skipped(
            "AI-02",
            NAME,
            "No checkpoint CSV was provided, so survey accuracy cannot be certified.",
            assumptions=["Accuracy is reported only from independent checkpoints, never from GCPs used in processing."],
        )
    table = pd.read_csv(checkpoints_csv)
    table.columns = [c.strip().lower() for c in table.columns]
    required_xy = {"x", "y"}
    if not required_xy.issubset(table.columns):
        return skipped("AI-02", NAME, "Checkpoint CSV needs columns x,y and either z or z_map / sampled surface.")

    sampled = _sample_surface(table, surface_path)
    residuals = _residuals(sampled)
    if residuals["n_z"] == 0 and residuals["n_xy"] == 0:
        return skipped("AI-02", NAME, "Checkpoints could not be compared with the survey surface.")

    metrics: dict[str, Any] = {
        "checkpoint_count": int(len(sampled)),
        "rmse_x": residuals["rmse_x"],
        "rmse_y": residuals["rmse_y"],
        "rmse_r": residuals["rmse_r"],
        "rmse_z": residuals["rmse_z"],
        "mean_error_x": residuals["mean_x"],
        "mean_error_y": residuals["mean_y"],
        "mean_error_z": residuals["mean_z"],
        "asprs_edition2_note": "Edition 2 (2023) reports RMSE. 95% NSSDA numbers are also shown because many current contracts still ask for them.",
    }
    if residuals["rmse_r"] is not None:
        metrics["nssda_horizontal_95"] = NSSDA_HORIZONTAL_95 * residuals["rmse_r"]
    if residuals["rmse_z"] is not None:
        metrics["nssda_vertical_95"] = NSSDA_VERTICAL_95 * residuals["rmse_z"]

    warnings = []
    n = max(residuals["n_z"], residuals["n_xy"])
    if n < ASPRS_MIN_CHECKPOINTS_ED1:
        warnings.append(
            f"Only {n} checkpoints were usable. ASPRS Edition 1 asks for at least {ASPRS_MIN_CHECKPOINTS_ED1}; Edition 2 asks for {ASPRS_MIN_CHECKPOINTS_ED2}."
        )
    if residuals["mean_z"] is not None and residuals["rmse_z"] not in (None, 0):
        if abs(residuals["mean_z"]) > 0.5 * residuals["rmse_z"]:
            warnings.append("Vertical mean error is large compared with RMSE. That is bias, not just random noise.")

    bowling = _bowling_test(sampled)
    metrics["bowling"] = bowling
    if bowling.get("flag"):
        warnings.append(bowling["message"])

    outputs = {}
    if out_dir is not None:
        from gis_engine.io_utils import write_csv, write_geojson

        rows = sampled.to_dict(orient="records")
        outputs["residuals_csv"] = str(write_csv(out_dir / "checkpoint_residuals.csv", rows))
        features = []
        for row in rows:
            features.append(
                {
                    "type": "Feature",
                    "properties": {k: row[k] for k in row if k not in {"x", "y"}},
                    "geometry": {"type": "Point", "coordinates": [row.get("x"), row.get("y")]},
                }
            )
        outputs["residuals_geojson"] = str(write_geojson(out_dir / "checkpoint_residuals.geojson", features))

    summary = (
        f"Compared {n} checkpoints. "
        + (f"RMSEz = {residuals['rmse_z']:.4f} map units. " if residuals["rmse_z"] is not None else "")
        + (f"RMSEr = {residuals['rmse_r']:.4f} map units." if residuals["rmse_r"] is not None else "")
    )
    return AnalyticResult(
        task_id="AI-02",
        name=NAME,
        status="ok",
        summary=summary.strip(),
        metrics=metrics,
        assumptions=[
            "Checkpoints are independent of the points used to build the map.",
            "RMSE is sqrt(mean of squared residuals).",
            "NSSDA 95% figures assume roughly normal errors and no leftover bias: 1.7308 * RMSEr and 1.9600 * RMSEz.",
            "Checkpoint survey error was not subtracted, because the CSV did not include a checkpoint uncertainty column unless one was present.",
            "No accuracy number is reported unless it was computed from the supplied checkpoints.",
        ],
        warnings=warnings,
        outputs=outputs,
        tables={"residuals": sampled.to_dict(orient="records")},
    )


def _sample_surface(table: pd.DataFrame, surface_path: Path | None) -> pd.DataFrame:
    df = table.copy()
    if surface_path is None:
        return df
    suffix = surface_path.suffix.lower()
    if suffix in {".tif", ".tiff"}:
        zs = []
        with rasterio.open(surface_path) as src:
            for _, row in df.iterrows():
                try:
                    sample = next(src.sample([(float(row["x"]), float(row["y"]))]))[0]
                    if src.nodata is not None and sample == src.nodata:
                        zs.append(np.nan)
                    else:
                        zs.append(float(sample))
                except Exception:
                    zs.append(np.nan)
        df["z_map"] = zs
        return df
    if suffix in {".las", ".laz", ".e57"}:
        cloud = load_lidar_xyz(surface_path)
        zs = []
        for _, row in df.iterrows():
            zs.append(_nearest_z(cloud, float(row["x"]), float(row["y"])))
        df["z_map"] = zs
    return df


def _nearest_z(cloud: dict[str, np.ndarray], x: float, y: float, radius: float = 1.0) -> float:
    dx = cloud["x"] - x
    dy = cloud["y"] - y
    dist = np.hypot(dx, dy)
    nearby = dist <= radius
    if not np.any(nearby):
        idx = int(np.argmin(dist))
        return float(cloud["z"][idx])
    return float(np.median(cloud["z"][nearby]))


def _residuals(df: pd.DataFrame) -> dict[str, Any]:
    out: dict[str, Any] = {
        "rmse_x": None,
        "rmse_y": None,
        "rmse_r": None,
        "rmse_z": None,
        "mean_x": None,
        "mean_y": None,
        "mean_z": None,
        "n_xy": 0,
        "n_z": 0,
    }
    if {"x_map", "y_map"}.issubset(df.columns):
        dx = df["x_map"] - df["x"]
        dy = df["y_map"] - df["y"]
        valid = dx.notna() & dy.notna()
        if valid.any():
            out["n_xy"] = int(valid.sum())
            out["rmse_x"] = float(np.sqrt(np.mean(np.square(dx[valid]))))
            out["rmse_y"] = float(np.sqrt(np.mean(np.square(dy[valid]))))
            out["rmse_r"] = float(np.sqrt(out["rmse_x"] ** 2 + out["rmse_y"] ** 2))
            out["mean_x"] = float(dx[valid].mean())
            out["mean_y"] = float(dy[valid].mean())
    z_col = "z_map" if "z_map" in df.columns else None
    z_ref = "z" if "z" in df.columns else ("z_survey" if "z_survey" in df.columns else None)
    if z_col and z_ref:
        dz = df[z_col] - df[z_ref]
        valid = dz.notna()
        if valid.any():
            out["n_z"] = int(valid.sum())
            out["rmse_z"] = float(np.sqrt(np.mean(np.square(dz[valid]))))
            out["mean_z"] = float(dz[valid].mean())
            df.loc[valid, "dz"] = dz[valid]
    return out


def _bowling_test(df: pd.DataFrame) -> dict[str, Any]:
    if "dz" not in df.columns or df["dz"].notna().sum() < 6:
        return {"flag": False, "message": "Not enough vertical residuals to test for bowling."}
    sub = df.dropna(subset=["x", "y", "dz"])
    x = sub["x"].to_numpy(dtype=float)
    y = sub["y"].to_numpy(dtype=float)
    z = sub["dz"].to_numpy(dtype=float)
    x = (x - x.mean()) / (x.std() or 1.0)
    y = (y - y.mean()) / (y.std() or 1.0)
    design = np.column_stack([np.ones_like(x), x, y, x * x, y * y, x * y])
    try:
        coef, *_ = np.linalg.lstsq(design, z, rcond=None)
    except np.linalg.LinAlgError:
        return {"flag": False, "message": "Bowling fit failed."}
    curve = float(np.hypot(coef[3], coef[4]))
    rmse = float(np.sqrt(np.mean(z ** 2))) or 1.0
    flag = curve > rmse
    return {
        "flag": flag,
        "quadratic_magnitude": curve,
        "rmse_z": rmse,
        "message": (
            "Vertical residuals curve across the site (possible bowling / dome). Review the checkpoint map."
            if flag
            else "No strong bowling curve was detected in the checkpoint residuals."
        ),
    }
