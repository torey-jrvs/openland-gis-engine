"""Build tiny synthetic survey files for demos and tests. No real client data."""

from __future__ import annotations

import json
from pathlib import Path

import laspy
import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_origin

from gis_engine.io_utils import ensure_dir, write_csv, write_geotiff


# Horizontal: WGS 84 / UTM zone 11N. Vertical: NAVD88 height, so the demo files
# carry a sea-level datum instead of looking like raw GPS ellipsoid height.
DEMO_CRS = "EPSG:32611+5703"
ORIGIN_X = 385000.0
ORIGIN_Y = 3765000.0
CELL = 1.0
SIZE = 40


def write_demo_dataset(folder: Path) -> dict:
    folder = ensure_dir(Path(folder))
    rng = np.random.default_rng(7)
    dsm, dtm, later, final_grade = _surfaces(rng)
    transform = from_origin(ORIGIN_X, ORIGIN_Y + SIZE * CELL, CELL, CELL)

    write_geotiff(folder / "site_dsm.tif", dsm, transform, DEMO_CRS, nodata=-9999.0, dtype="float32")
    write_geotiff(folder / "site_dtm.tif", dtm, transform, DEMO_CRS, nodata=-9999.0, dtype="float32")
    write_geotiff(folder / "site_dsm_later.tif", later, transform, DEMO_CRS, nodata=-9999.0, dtype="float32")
    write_geotiff(folder / "final_grade.tif", final_grade, transform, DEMO_CRS, nodata=-9999.0, dtype="float32")
    _write_lidar(folder / "site_lidar.las", dsm, rng)
    _write_thermal(folder / "site_thermal_celsius.tif", transform)
    _write_multispectral(folder / "site_multispectral.tif", transform)
    _write_dji_photo(folder / "flight_dji.jpg")
    _write_ms_photo(folder / "flight_rededge_nir.tif")

    checkpoints = _checkpoints(dsm)
    write_csv(folder / "checkpoints.csv", checkpoints)
    write_csv(
        folder / "tickets.csv",
        [{"ticket": 1, "tons": 18.2, "material": "cover"}, {"ticket": 2, "tons": 21.0, "material": "waste"}],
    )
    write_csv(
        folder / "wells.csv",
        [
            {"well": "GW-1", "o2": 1.2, "temp_f": 110.0, "ch4": 52.0},
            {"well": "GW-2", "o2": 6.4, "temp_f": 138.0, "ch4": 31.0},
        ],
    )
    write_csv(
        folder / "weather.csv",
        [
            {"wind_dir_deg": 350.0, "wind_speed": 6.0},
            {"wind_dir_deg": 10.0, "wind_speed": 7.0},
            {"wind_dir_deg": 5.0, "wind_speed": 5.5},
        ],
    )
    write_csv(
        folder / "monitors.csv",
        [
            {"role": "upwind", "value": 22.0},
            {"role": "downwind", "value": 41.0},
        ],
    )
    write_csv(
        folder / "belt.csv",
        [{"tons": 40.0}, {"tons": 12.5}],
    )
    write_csv(
        folder / "edd.csv",
        [
            {"sample": "MW-1", "analyte": "benzene", "result": 0.8, "qualifier": "", "reporting_limit": 0.5},
            {"sample": "MW-2", "analyte": "benzene", "result": "<0.5", "qualifier": "U", "reporting_limit": 0.5},
        ],
    )
    _write_centerline(folder / "haul_centerline.geojson")
    return {
        "compare": folder / "site_dsm_later.tif",
        "checkpoints": folder / "checkpoints.csv",
        "final_grade": folder / "final_grade.tif",
        "tickets": folder / "tickets.csv",
        "wells": folder / "wells.csv",
        "weather": folder / "weather.csv",
        "monitors": folder / "monitors.csv",
        "centerline": folder / "haul_centerline.geojson",
        "belt": folder / "belt.csv",
        "edd": folder / "edd.csv",
        "base_elevation": None,
        "density": 1.6,
    }


def _surfaces(rng: np.random.Generator):
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    ground = 100.0 + 0.04 * xx + 0.02 * yy
    pile = 4.5 * np.exp(-((xx - 14) ** 2 + (yy - 16) ** 2) / 18.0)
    pile2 = 3.2 * np.exp(-((xx - 28) ** 2 + (yy - 26) ** 2) / 12.0)
    truck = np.zeros_like(ground)
    truck[30:33, 8:12] = 2.4
    dsm = ground + pile + pile2 + truck
    dtm = ground + pile + pile2
    later = dsm.copy()
    later = np.where(dsm == -9999.0, dsm, dsm + 0.20)  # about 8 inches of cover
    later[10:18, 10:18] = dsm[10:18, 10:18] + 0.04  # thin-cover patch, about 1.6 inches
    later[22:26, 22:28] = dsm[22:26, 22:28] + 0.30  # thicker fill patch
    later[30:35, 30:35] = dsm[30:35, 30:35] - 0.18  # settlement / cut patch
    # A steep face on the east edge of the pile.
    dsm[16:22, 20] += 2.5
    final_grade = np.full_like(ground, 108.0)
    dsm = dsm.astype(np.float32)
    dtm = dtm.astype(np.float32)
    later = later.astype(np.float32)
    # Sprinkle a few nodata cells.
    dsm[0, 0] = -9999.0
    return dsm, dtm, later.astype(np.float32), final_grade.astype(np.float32)


def _write_lidar(path: Path, dsm: np.ndarray, rng: np.random.Generator) -> None:
    rows, cols = np.where(dsm != -9999.0)
    # One point per cell plus a few vegetation points above ground.
    xs = ORIGIN_X + (cols + 0.5) * CELL
    ys = ORIGIN_Y + SIZE * CELL - (rows + 0.5) * CELL
    zs = dsm[rows, cols].astype(float)
    veg_n = 40
    vx = rng.uniform(ORIGIN_X + 2, ORIGIN_X + 10, veg_n)
    vy = rng.uniform(ORIGIN_Y + 2, ORIGIN_Y + 10, veg_n)
    vz = 100.0 + rng.uniform(1.5, 4.0, veg_n)
    x = np.concatenate([xs, vx])
    y = np.concatenate([ys, vy])
    z = np.concatenate([zs, vz])
    header = laspy.LasHeader(point_format=3, version="1.4")
    header.offsets = [float(x.min()), float(y.min()), float(z.min())]
    header.scales = [0.001, 0.001, 0.001]
    header.system_identifier = "Landgazzer-synth"
    header.generating_software = "gis-engine-demo"
    las = laspy.LasData(header)
    las.x = x
    las.y = y
    las.z = z
    las.classification = np.zeros(x.size, dtype=np.uint8)
    try:
        from pyproj import CRS

        las.header.add_crs(CRS.from_user_input(DEMO_CRS), keep_compatibility=False)
    except Exception:
        pass
    las.write(path)


def _write_thermal(path: Path, transform) -> None:
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    temp = 22.0 + 0.5 * np.sin(xx / 5.0)
    temp[18:22, 18:22] = 41.0  # hotspot
    write_geotiff(path, temp.astype(np.float32), transform, DEMO_CRS, nodata=-9999.0, dtype="float32")
    with rasterio.open(path, "r+") as src:
        src.update_tags(temperature_units="celsius", emissivity="0.95")


def _write_multispectral(path: Path, transform) -> None:
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    veg = ((xx - 30) ** 2 + (yy - 10) ** 2) < 36
    blue = np.where(veg, 400, 900).astype(np.float32)
    green = np.where(veg, 700, 1000).astype(np.float32)
    red = np.where(veg, 500, 1200).astype(np.float32)
    rededge = np.where(veg, 1400, 1300).astype(np.float32)
    nir = np.where(veg, 2800, 1400).astype(np.float32)
    stack = np.stack([blue, green, red, rededge, nir])
    profile = {
        "driver": "GTiff",
        "height": SIZE,
        "width": SIZE,
        "count": 5,
        "dtype": "float32",
        "crs": DEMO_CRS,
        "transform": transform,
        "nodata": -9999.0,
        "compress": "deflate",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(stack)
        for i, name in enumerate(["blue", "green", "red", "rededge", "nir"], start=1):
            dst.set_band_description(i, name)
        dst.update_tags(reflectance_calibrated="false")


def _write_dji_photo(path: Path) -> None:
    image = Image.new("RGB", (80, 60), (90, 110, 80))
    image.save(path, "JPEG", quality=85)
    xmp = """<?xpacket begin='' id='W5M0MpCehiHzreSzNTczkc9d'?>
<x:xmpmeta xmlns:x='adobe:ns:meta/'>
 <rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>
  <rdf:Description rdf:about=''
    xmlns:drone-dji='http://www.dji.com/drone-dji/1.0/'
    drone-dji:RelativeAltitude='+80.00'
    drone-dji:AbsoluteAltitude='+145.20'
    drone-dji:RtkFlag='50'
    drone-dji:GimbalPitchDegree='-90.00'
    drone-dji:GimbalYawDegree='12.00'
    drone-dji:GimbalRollDegree='0.10'
    drone-dji:FlightYawDegree='12.00'>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end='w'?>"""
    _inject_xmp(path, xmp.encode("utf-8"))


def _write_ms_photo(path: Path) -> None:
    # Single-band TIFF with XMP-like tags stored in raster tags; also a JPEG-style sidecar is overkill.
    data = np.full((16, 16), 1200, dtype=np.uint16)
    transform = from_origin(ORIGIN_X, ORIGIN_Y + 16, 1, 1)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=16,
        width=16,
        count=1,
        dtype="uint16",
        crs=DEMO_CRS,
        transform=transform,
    ) as dst:
        dst.write(data, 1)
        dst.update_tags(BandName="NIR", Irradiance="0.84", Make="MicaSense", Model="RedEdge-P")
        dst.set_band_description(1, "nir")


def _inject_xmp(path: Path, packet: bytes) -> None:
    data = path.read_bytes()
    header = b"http://ns.adobe.com/xap/1.0/\x00"
    payload = header + packet
    app1 = b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload
    path.write_bytes(data[:2] + app1 + data[2:])


def _checkpoints(dsm: np.ndarray) -> list[dict]:
    rows = []
    samples = [(5, 5), (10, 20), (20, 10), (25, 25), (32, 12), (8, 30), (18, 18), (28, 8)]
    for i, (r, c) in enumerate(samples, start=1):
        x = ORIGIN_X + (c + 0.5) * CELL
        y = ORIGIN_Y + SIZE * CELL - (r + 0.5) * CELL
        z = float(dsm[r, c]) if dsm[r, c] != -9999 else 100.0
        rows.append({"id": f"CP-{i:02d}", "x": x, "y": y, "z": z, "x_map": x + 0.01, "y_map": y - 0.02})
    return rows


def _write_centerline(path: Path) -> None:
    coords = [
        [ORIGIN_X + 2.0, ORIGIN_Y + 4.0],
        [ORIGIN_X + 20.0, ORIGIN_Y + 6.0],
        [ORIGIN_X + 36.0, ORIGIN_Y + 5.0],
    ]
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"name": "haul-1"},
                "geometry": {"type": "LineString", "coordinates": coords},
            }
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
