"""Compute patch attributes (slope, soil, distances) from the downloaded data layers."""

import json

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import CRS
from rasterio.features import geometry_mask
from shapely import wkt
from shapely.geometry import LineString

from lullwater.db import PROJECT_CRS, US_SURVEY_FOOT_M
from lullwater.download import RAW_DIR

DEM_PATH = RAW_DIR / "3dep" / "dem_3dep.tif"
SOILS_PATH = RAW_DIR / "soils" / "soils_mapunits.json"
OSM_PATH = RAW_DIR / "osm" / "osm_trails_water.json"
NHD_FLOWLINES_PATH = RAW_DIR / "nhd" / "nhd_flowlines.geojson"

# OSM path types counted as trails (delegated to Claude by Jack, 2026-11-15; see docs/decisions.md).
TRAIL_HIGHWAY_TYPES = {"path", "footway", "track", "steps", "cycleway", "bridleway"}


def slope_percent(elevation_m: np.ndarray, pixel_size_m: float) -> np.ndarray:
    """Slope of each pixel as percent rise (100 * vertical change / horizontal distance)."""
    dz_dy, dz_dx = np.gradient(elevation_m, pixel_size_m)
    return 100 * np.hypot(dz_dx, dz_dy)


def mean_slope_percent(patches: gpd.GeoDataFrame, dem_path=DEM_PATH) -> list[float]:
    """Mean slope (percent) of the DEM pixels whose centres fall inside each patch."""
    with rasterio.open(dem_path) as dem:
        elevation = dem.read(1).astype(float)
        pixel_m = dem.res[0] * CRS.from_user_input(dem.crs).axis_info[0].unit_conversion_factor  # CRS unit -> metres
        slope = slope_percent(elevation, pixel_m)
        shapes = patches.to_crs(dem.crs).geometry
        means = []
        for geom in shapes:
            inside = geometry_mask([geom], out_shape=slope.shape, transform=dem.transform, invert=True)
            means.append(float(slope[inside].mean()) if inside.any() else float("nan"))
    return means


def load_soil_polygons(path=SOILS_PATH) -> gpd.GeoDataFrame:
    """SSURGO map-unit polygons from the Soil Data Access response, in the project CRS."""
    table = json.loads(path.read_text())["Table"]
    header, rows = table[0], table[1:]
    i_name, i_wkt = header.index("muname"), header.index("wkt")
    return gpd.GeoDataFrame({"muname": [r[i_name] for r in rows]},
                            geometry=[wkt.loads(r[i_wkt]) for r in rows], crs="EPSG:4326").to_crs(PROJECT_CRS)


def dominant_category(patches: gpd.GeoDataFrame, polygons: gpd.GeoDataFrame, column: str) -> list:
    """For each patch, the value of `column` covering the largest share of its area (None if no overlap)."""
    result = []
    for geom in patches.geometry:
        overlap = polygons.intersection(geom).area
        if overlap.max() <= 0:
            result.append(None)
            continue
        by_value = overlap.groupby(polygons[column]).sum()
        result.append(by_value.idxmax())
    return result


def load_trails(preserve) -> gpd.GeoSeries:
    """OSM paths, footways, tracks, and steps, clipped to the preserve."""
    elements = json.loads(OSM_PATH.read_text())["elements"]
    lines = [LineString([(p["lon"], p["lat"]) for p in e["geometry"]]) for e in elements
             if e["type"] == "way" and e["tags"].get("highway") in TRAIL_HIGHWAY_TYPES]
    trails = gpd.GeoSeries(lines, crs="EPSG:4326").to_crs(PROJECT_CRS)
    return trails.intersection(preserve)[lambda s: ~s.is_empty]


def load_streams() -> gpd.GeoSeries:
    """NHD flowlines (streams, and paths through lakes) near the preserve."""
    return gpd.read_file(NHD_FLOWLINES_PATH).to_crs(PROJECT_CRS).geometry


def min_distance_m(patches: gpd.GeoDataFrame, lines: gpd.GeoSeries) -> list[float]:
    """Shortest distance (metres) from each patch's edge to any of the lines; 0 if a line touches the patch."""
    if lines.empty:
        return [float("nan")] * len(patches)
    union = lines.union_all()
    return [float(geom.distance(union) * US_SURVEY_FOOT_M) for geom in patches.geometry]
