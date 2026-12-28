"""Shared constants used by readers, QA checks, and analytics."""

from __future__ import annotations

# ASPRS / NSSDA factors. These convert RMSE into a 95% figure only when the
# report states the usual assumptions: independent checkpoints, roughly normal
# errors, and no leftover systematic bias.
NSSDA_HORIZONTAL_95 = 1.7308
NSSDA_VERTICAL_95 = 1.9600

# ASPRS Edition 2 (2023) reports RMSE itself. Edition 1 also published the
# 95% NSSDA numbers. We compute both from the same residuals and label them.
ASPRS_MIN_CHECKPOINTS_ED1 = 20
ASPRS_MIN_CHECKPOINTS_ED2 = 30

US_SURVEY_FOOT_M = 1200.0 / 3937.0  # exact definition
INTERNATIONAL_FOOT_M = 0.3048

# Common raster sentinels that must never be treated as real elevations.
COMMON_NODATA_VALUES = (-9999.0, -99999.0, -32767.0, 3.4028235e38)

# Cover-thickness rules used as default flags. They are regulatory defaults
# from the inventory, not a site permit. The report always says so.
DAILY_COVER_INCHES = 6.0
INTERMEDIATE_COVER_INCHES = 12.0

# Typical landfill slope flag from the inventory example (3 horizontal : 1 vertical).
DEFAULT_MAX_SLOPE_HV = 3.0

# Thermal screening defaults. These are flags for a human to review, not a
# certified fire detection.
THERMAL_HOTSPOT_DELTA_C = 8.0

# Haul-road screening defaults from the inventory. Site rules can differ.
HAUL_ROAD_MAX_GRADE_PERCENT = 10.0
HAUL_ROAD_SAMPLE_SPACING_FT = 10.0

LIDAR_EXTENSIONS = {".las", ".laz", ".e57"}
RASTER_EXTENSIONS = {".tif", ".tiff", ".img", ".asc"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".tif", ".tiff"}
TABLE_EXTENSIONS = {".csv", ".txt", ".json", ".geojson", ".gpkg"}

# Filename hints used only after file headers are inspected.
DSM_HINTS = ("dsm", "surface")
DTM_HINTS = ("dtm", "dem", "bare", "terrain")
ORTHO_HINTS = ("ortho", "mosaic", "rgb")
THERMAL_HINTS = ("thermal", "temp", "lwir", "rjpeg", "r-jpeg", "flir")
MS_HINTS = ("multi", "ms_", "nir", "rededge", "sequoia", "micasense", "ndvi")
