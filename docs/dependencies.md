# Dependency licenses

This project uses libraries with commercial-friendly licenses. Nothing in the default install is AGPL or non-commercial.

Licenses below were checked from package metadata or the upstream project on 23 December 2026. Recheck before a commercial release, especially GDAL binary builds, because a GDAL install can pull extra libraries.

## Python packages installed by `pip install -e .`

| Package | Role | License |
| --- | --- | --- |
| numpy | Array math | BSD-3-Clause (plus bundled 0BSD / MIT / Zlib / CC0 notices) |
| scipy | Filtering, labeling, morphology | BSD-3-Clause |
| pandas | Checkpoint, ticket, and lab tables | BSD-3-Clause |
| shapely | Haul-road centerlines | BSD-3-Clause |
| pyproj | CRS, EPSG, US survey foot vs international foot | MIT |
| rasterio | GeoTIFF read/write | BSD-3-Clause |
| GDAL (via rasterio wheels or system GDAL) | Raster I/O underneath rasterio | MIT (some files BSD) |
| laspy | LAS/LAZ/COPC headers and points | BSD-2-Clause |
| lazrs | LAZ compression backend for laspy | MIT (laz-rs crate Apache-2.0) |
| geopandas | Vector tables if later tasks need them | BSD-3-Clause |
| pyogrio | Fast vector I/O used by geopandas | MIT |
| ExifRead | Photo EXIF | BSD-style (Ianaré Sévi and contributors) |
| pillow | Image size and test JPEGs | MIT-CMU |
| pye57 | E57 point clouds | MIT |
| pyquaternion | pye57 dependency | MIT |
| openpyxl | Read the inventory workbook if needed | MIT |

## Development-only packages

| Package | Role | License |
| --- | --- | --- |
| pytest | Tests | MIT |
| piexif | Optional EXIF writing in experiments | MIT |

## Optional system tools

| Tool | Role | License |
| --- | --- | --- |
| ExifTool | Richer drone XMP if it is already installed | Perl Artistic License / GPL dual license. The engine works without it. |
| PROJ | CRS database used by pyproj | MIT |
| GEOS | Geometry engine used by shapely | LGPL-2.1. LGPL is usable in commercial software when the library stays dynamically linked. |

## Intentionally not used

| Library | Why it was left out |
| --- | --- |
| pyexiv2 | GPL |
| Ultralytics YOLO | AGPL |
| laszip Python extra | Not needed; `lazrs` is the MIT backend |
| PDAL Python bindings | Useful later, but not required for this first version. PDAL itself is BSD. |
| DJI Thermal SDK | Proprietary. Thermal photos are read for metadata; temperature conversion waits for a radiometric GeoTIFF or documented constants. |

## How to recheck a license

```bash
python -c "import importlib.metadata as m; print(m.metadata('rasterio')['License'])"
```
