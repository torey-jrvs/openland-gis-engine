"""Coordinate-system helpers: units, datums, and common California pitfalls."""

from __future__ import annotations

from typing import Any

from pyproj import CRS
from pyproj.exceptions import CRSError

from gis_engine.constants import INTERNATIONAL_FOOT_M, US_SURVEY_FOOT_M


def parse_crs(value: Any) -> CRS | None:
    if value is None or value == "":
        return None
    try:
        return CRS.from_user_input(value)
    except CRSError:
        try:
            return CRS.from_wkt(str(value))
        except CRSError:
            return None


def unit_code_from_crs(crs: CRS | None) -> tuple[str | None, str | None]:
    """Return (plain name, short code) for the horizontal unit."""
    if crs is None:
        return None, None
    horiz = crs
    if crs.is_compound and crs.sub_crs_list:
        horiz = crs.sub_crs_list[0]
    if not horiz.axis_info:
        return None, None
    axis = horiz.axis_info[0]
    name = (axis.unit_name or "").lower()
    factor = axis.unit_conversion_factor
    if "degree" in name:
        return "degree", "deg"
    if factor is None:
        return axis.unit_name, None
    if abs(factor - 1.0) < 1e-12:
        return "metre", "m"
    if abs(factor - US_SURVEY_FOOT_M) < 1e-9:
        return "US survey foot", "ftUS"
    if abs(factor - INTERNATIONAL_FOOT_M) < 1e-9:
        return "international foot", "ft"
    return axis.unit_name, None


def vertical_info(crs: CRS | None) -> dict[str, Any]:
    info: dict[str, Any] = {
        "vertical_crs_name": None,
        "vertical_epsg": None,
        "vertical_unit": None,
        "height_type": "unknown",
        "geoid_model": None,
    }
    if crs is None:
        return info

    vertical = None
    if crs.is_compound and len(crs.sub_crs_list) > 1:
        vertical = crs.sub_crs_list[1]
    elif crs.is_vertical:
        vertical = crs
    elif crs.is_geographic and crs.to_3d() == crs:
        info["height_type"] = "ellipsoidal"
        info["vertical_crs_name"] = crs.name
        return info

    if vertical is None:
        # Many drone GeoTIFFs store only a 2D horizontal CRS. Height type is unknown.
        info["height_type"] = "unknown"
        return info

    info["vertical_crs_name"] = vertical.name
    info["vertical_epsg"] = vertical.to_epsg()
    if vertical.axis_info:
        info["vertical_unit"] = vertical.axis_info[0].unit_name
    name = (vertical.name or "").lower()
    if any(token in name for token in ("navd", "ngvd", "egm", "geoid", "msl", "height")):
        if "ellips" in name:
            info["height_type"] = "ellipsoidal"
        else:
            info["height_type"] = "orthometric"
    elif "ellips" in name or "wgs 84" in name:
        info["height_type"] = "ellipsoidal"
    if "geoid18" in name or "geoid 18" in name:
        info["geoid_model"] = "GEOID18"
    elif "geoid12b" in name or "geoid 12b" in name:
        info["geoid_model"] = "GEOID12B"
    elif "geoid12a" in name:
        info["geoid_model"] = "GEOID12A"
    return info


def crs_summary(crs: CRS | None) -> dict[str, Any]:
    if crs is None:
        return {
            "crs_wkt": None,
            "crs_epsg": None,
            "crs_name": None,
            "horizontal_unit": None,
            "horizontal_unit_code": None,
            **vertical_info(None),
        }
    unit_name, unit_code = unit_code_from_crs(crs)
    epsg = crs.to_epsg()
    if epsg is None and crs.sub_crs_list:
        epsg = crs.sub_crs_list[0].to_epsg()
    summary = {
        "crs_wkt": crs.to_wkt(),
        "crs_epsg": epsg,
        "crs_name": crs.name,
        "horizontal_unit": unit_name,
        "horizontal_unit_code": unit_code,
    }
    summary.update(vertical_info(crs))
    return summary


def linear_unit_to_metres(unit_code: str | None) -> float | None:
    if unit_code == "m":
        return 1.0
    if unit_code == "ftUS":
        return US_SURVEY_FOOT_M
    if unit_code == "ft":
        return INTERNATIONAL_FOOT_M
    return None
