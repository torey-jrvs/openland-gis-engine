"""Vegetation indices from multispectral stacks (AI-21 basic version)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from gis_engine.analytics.result import AnalyticResult, skipped
from gis_engine.io_utils import write_geotiff
from gis_engine.readers.multispectral import load_band_stack


NAME = "Vegetation Health, Erosion Rill & Habitat Buffer Monitor"


def _ratio(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    denom = a + b
    out = np.full_like(a, np.nan, dtype=float)
    ok = np.isfinite(a) & np.isfinite(b) & (denom != 0)
    out[ok] = (a[ok] - b[ok]) / denom[ok]
    return out


def ndvi(nir: np.ndarray, red: np.ndarray) -> np.ndarray:
    return _ratio(nir, red)


def ndre(nir: np.ndarray, rededge: np.ndarray) -> np.ndarray:
    return _ratio(nir, rededge)


def gndvi(nir: np.ndarray, green: np.ndarray) -> np.ndarray:
    return _ratio(nir, green)


def savi(nir: np.ndarray, red: np.ndarray, L: float = 0.5) -> np.ndarray:
    out = np.full_like(nir, np.nan, dtype=float)
    denom = nir + red + L
    ok = np.isfinite(nir) & np.isfinite(red) & (denom != 0)
    out[ok] = ((nir[ok] - red[ok]) / denom[ok]) * (1.0 + L)
    return out


def run_indices(ms_path: Path | None, out_dir: Path) -> AnalyticResult:
    if ms_path is None:
        return skipped("AI-21", NAME, "No multispectral raster was found.")
    if ms_path.suffix.lower() not in {".tif", ".tiff"}:
        return skipped("AI-21", NAME, "Index maps need a multispectral GeoTIFF stack, not a single raw band photo.")
    bands, meta, profile = load_band_stack(ms_path)
    if "nir" not in bands or "red" not in bands:
        return skipped("AI-21", NAME, f"Need NIR and red bands. Found: {', '.join(bands)}")
    products = {"ndvi": ndvi(bands["nir"], bands["red"])}
    if "rededge" in bands:
        products["ndre"] = ndre(bands["nir"], bands["rededge"])
    if "green" in bands:
        products["gndvi"] = gndvi(bands["nir"], bands["green"])
    products["savi"] = savi(bands["nir"], bands["red"])
    outputs = {}
    metrics = {}
    transform = profile["transform"]
    crs = profile.get("crs")
    for name, array in products.items():
        path = out_dir / f"{name}.tif"
        write_geotiff(path, np.nan_to_num(array, nan=-9999.0), transform, crs)
        outputs[name] = str(path)
        metrics[f"{name}_median"] = float(np.nanmedian(array))
        metrics[f"{name}_p10"] = float(np.nanpercentile(array, 10))
    stressed = products["ndvi"] < 0.2
    metrics["low_ndvi_fraction"] = float(np.nanmean(stressed.astype(float)))
    warnings = list(meta.warnings)
    return AnalyticResult(
        task_id="AI-21",
        name=NAME,
        status="ok",
        summary=f"Wrote {', '.join(products)} maps. Median NDVI is {metrics['ndvi_median']:.3f}.",
        metrics=metrics,
        assumptions=[
            "NDVI = (NIR - Red) / (NIR + Red). Other indices use the same normalized-difference form.",
            "If band names were missing, a default stack order was assumed and noted in metadata warnings.",
            "Uncalibrated RGB 'fake NDVI' is not used.",
            "Low NDVI is a stress flag, not a species or disease diagnosis.",
        ],
        warnings=warnings,
        outputs=outputs,
    )
