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
    i_key, i_name, i_wkt = header.index("mukey"), header.index("muname"), header.index("wkt")
    return gpd.GeoDataFrame({"mukey": [r[i_key] for r in rows], "muname": [r[i_name] for r in rows]},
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


def load_trail_ways(preserve) -> gpd.GeoDataFrame:
    """OSM trail ways clipped to the preserve, with trail_id ('way/<OSM id>'), highway type, and length_m."""
    elements = json.loads(OSM_PATH.read_text())["elements"]
    ways = [e for e in elements if e["type"] == "way" and e["tags"].get("highway") in TRAIL_HIGHWAY_TYPES]
    trails = gpd.GeoDataFrame(
        {"trail_id": [f"way/{e['id']}" for e in ways],
         "highway": [e["tags"]["highway"] for e in ways],
         "name": [e["tags"].get("name") for e in ways]},
        geometry=[LineString([(p["lon"], p["lat"]) for p in e["geometry"]]) for e in ways], crs="EPSG:4326",
    ).to_crs(PROJECT_CRS)
    trails["geometry"] = trails.geometry.intersection(preserve)
    trails = trails[~trails.geometry.is_empty].reset_index(drop=True)
    trails["length_m"] = trails.geometry.length * US_SURVEY_FOOT_M
    return trails


def load_trails(preserve) -> gpd.GeoSeries:
    """OSM paths, footways, tracks, and steps, clipped to the preserve."""
    return load_trail_ways(preserve).geometry


def load_streams() -> gpd.GeoSeries:
    """NHD flowlines (streams, and paths through lakes) near the preserve."""
    return gpd.read_file(NHD_FLOWLINES_PATH).to_crs(PROJECT_CRS).geometry


# NHD codes most of this creek as "artificial path" (the centreline of a mapped stream area), so all named
# reaches are kept; the stretch through Candler Lake is dropped later by leaving out open-water patches.
CREEK_NAME = "South Fork Peachtree Creek"


def load_creek() -> gpd.GeoSeries:
    """South Fork Peachtree Creek flowlines from NHD."""
    lines = gpd.read_file(NHD_FLOWLINES_PATH).to_crs(PROJECT_CRS)
    return lines[lines["gnis_name"] == CREEK_NAME].geometry


def line_length_in_patches_m(patches: gpd.GeoDataFrame, lines: gpd.GeoSeries) -> list[float]:
    """Length (m) of the given lines inside each patch."""
    if lines.empty:
        return [0.0] * len(patches)
    union = lines.union_all()
    return [float(geom.intersection(union).length * US_SURVEY_FOOT_M) for geom in patches.geometry]


def min_distance_m(patches: gpd.GeoDataFrame, lines: gpd.GeoSeries) -> list[float]:
    """Shortest distance (metres) from each patch's edge to any of the lines; 0 if a line touches the patch."""
    if lines.empty:
        return [float("nan")] * len(patches)
    union = lines.union_all()
    return [float(geom.distance(union) * US_SURVEY_FOOT_M) for geom in patches.geometry]


# RUSLE slope and soil factors (Renard et al. 1997, USDA Agriculture Handbook 703; NRCS RUSLE ch. 3)

UNIT_PLOT_LENGTH_FT = 72.6  # RUSLE unit plot length; L = 1 at this length

# Fixed slope length for every patch (Jack chose "slope + fixed length", 2026-11-15). The unit plot
# length makes L = 1, so LS = S. (Claude's choice of length; see docs/decisions.md.)
SLOPE_LENGTH_FT = UNIT_PLOT_LENGTH_FT


def rusle_s_factor(slope_pct):
    """RUSLE slope-steepness factor S: 10.8 sin(angle) + 0.03 below 9% slope, 16.8 sin(angle) - 0.50 at or above."""
    sin_angle = np.sin(np.arctan(np.asarray(slope_pct, float) / 100))
    return np.where(np.asarray(slope_pct) < 9, 10.8 * sin_angle + 0.03, 16.8 * sin_angle - 0.50)


def rusle_l_factor(slope_pct, length_ft: float, rill_ratio: float = 0.5):
    """RUSLE slope-length factor L = (length / 72.6 ft)^m; rill_ratio 0.5 = low rill:interrill (soil with cover)."""
    sin_angle = np.sin(np.arctan(np.asarray(slope_pct, float) / 100))
    beta = rill_ratio * (sin_angle / 0.0896) / (3.0 * sin_angle ** 0.8 + 0.56)
    m = beta / (1 + beta)
    return (length_ft / UNIT_PLOT_LENGTH_FT) ** m


def mean_ls_factor(patches: gpd.GeoDataFrame, dem_path=DEM_PATH, length_ft: float = SLOPE_LENGTH_FT) -> list[float]:
    """Mean RUSLE LS (slope steepness x fixed slope length) of the DEM pixels inside each patch."""
    with rasterio.open(dem_path) as dem:
        pixel_m = dem.res[0] * CRS.from_user_input(dem.crs).axis_info[0].unit_conversion_factor
        slope = slope_percent(dem.read(1).astype(float), pixel_m)
        ls = rusle_s_factor(slope) * rusle_l_factor(slope, length_ft)
        means = []
        for geom in patches.to_crs(dem.crs).geometry:
            inside = geometry_mask([geom], out_shape=ls.shape, transform=dem.transform, invert=True)
            means.append(float(ls[inside].mean()) if inside.any() else float("nan"))
    return means


SOIL_COMPONENTS_PATH = RAW_DIR / "soils" / "soils_components.json"


def mapunit_k_factors(path=SOIL_COMPONENTS_PATH) -> dict[str, float]:
    """Surface-layer K factor (kwfact) per SSURGO map unit, weighted by each component's percent of the unit.

    Components without a K value (Urban land, Water) are left out; map units with none get no K.
    """
    table = json.loads(path.read_text())["Table"]
    header, rows = table[0], table[1:]
    i_key, i_pct, i_k = header.index("mukey"), header.index("comppct_r"), header.index("kwfact")
    sums: dict[str, list[float]] = {}
    for row in rows:
        if row[i_k] in (None, "") or row[i_pct] in (None, ""):
            continue
        weighted = sums.setdefault(row[i_key], [0.0, 0.0])
        weighted[0] += float(row[i_k]) * float(row[i_pct])
        weighted[1] += float(row[i_pct])
    return {key: total / weight for key, (total, weight) in sums.items() if weight > 0}


def area_weighted_k(patches: gpd.GeoDataFrame, soils: gpd.GeoDataFrame, k_by_mukey: dict[str, float]) -> list[float]:
    """Area-weighted K factor of the soil map units in each patch (ignoring areas with no K, e.g. water)."""
    soils = soils.assign(k=soils["mukey"].map(k_by_mukey)).dropna(subset=["k"])
    result = []
    for geom in patches.geometry:
        area = soils.intersection(geom).area
        result.append(float((area * soils["k"]).sum() / area.sum()) if area.sum() > 0 else float("nan"))
    return result


def fill_missing_k(patches: gpd.GeoDataFrame, k_values: list[float], soils: gpd.GeoDataFrame,
                   k_by_mukey: dict[str, float], skip_habitats=("open_water",)) -> tuple[list[float], list[bool]]:
    """Give land patches with no K (e.g. an island mapped as Water) the K of the nearest soil unit that has one.

    Jack chose to borrow the shoreline K for Candler Lake Island (2026-11-16). Returns (K values, filled flags).
    """
    with_k = soils.assign(k=soils["mukey"].map(k_by_mukey)).dropna(subset=["k"])
    filled_k, filled = [], []
    for geom, habitat, k in zip(patches.geometry, patches["habitat_type"], k_values):
        if np.isnan(k) and habitat not in skip_habitats and not with_k.empty:
            filled_k.append(float(with_k["k"].iloc[int(np.argmin(with_k.distance(geom).to_numpy()))]))
            filled.append(True)
        else:
            filled_k.append(k)
            filled.append(False)
    return filled_k, filled
