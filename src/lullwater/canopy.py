"""Canopy height and canopy cover from lidar point clouds."""

from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import geometry_mask

# LAS classes left out of canopy height: 6 = building, 7 = low noise, 17 = bridge deck, 18 = high noise.
EXCLUDED_CLASSES = (6, 7, 17, 18)

# Height (m) a cell's tallest return must reach to count as tree canopy. Set above the height floodplain
# Chinese privet reaches (a midstory "up to about 10 m", Ulyshen, Horn & Hanula 2022), so privet is not
# counted as tree canopy. Jack, 2026-11-17 (was 5 m, which counted floodplain privet thickets as canopy).
CANOPY_HEIGHT_M = 10.0


def max_height_grid(laz_paths: list[Path], dem_path: Path) -> np.ndarray:
    """Tallest return above ground (m) in each cell of the DEM grid; NaN where no lidar points fell.

    Ground elevation comes from the DEM (metres). Points are reprojected from the lidar's CRS to the
    DEM's CRS, and their heights converted to metres using the lidar's vertical unit.
    """
    with rasterio.open(dem_path) as dem:
        ground = dem.read(1).astype(float)
        inverse = ~dem.transform
        dem_crs = dem.crs
    tallest = np.full(ground.shape, -np.inf)
    for path in laz_paths:
        las = laspy.read(path)
        crs = las.header.parse_crs()
        if crs is None:
            raise ValueError(f"{path.name} has no CRS in its header")
        z_to_m = crs.axis_info[-1].unit_conversion_factor if len(crs.axis_info) == 3 else 1.0
        keep = ~np.isin(np.asarray(las.classification), EXCLUDED_CLASSES)
        to_dem = Transformer.from_crs(crs.sub_crs_list[0] if crs.is_compound else crs, dem_crs, always_xy=True)
        x, y = to_dem.transform(np.asarray(las.x)[keep], np.asarray(las.y)[keep])
        z = np.asarray(las.z)[keep] * z_to_m
        cols, rows = inverse * (x, y)
        rows, cols = np.floor(rows).astype(int), np.floor(cols).astype(int)
        inside = (rows >= 0) & (rows < ground.shape[0]) & (cols >= 0) & (cols < ground.shape[1])
        rows, cols, z = rows[inside], cols[inside], z[inside]
        np.maximum.at(tallest, (rows, cols), z - ground[rows, cols])
    tallest[np.isneginf(tallest)] = np.nan
    return tallest


def canopy_cover_pct(patches: gpd.GeoDataFrame, heights: np.ndarray, transform, crs,
                     threshold_m: float = CANOPY_HEIGHT_M) -> list[float]:
    """Percent of each patch's cells whose tallest return is at least threshold_m.

    Cells with no lidar returns count as no canopy: they are almost all open water, which reflects
    few pulses, and leaving them out would make lakes look tree-covered (only overhanging trees remain).
    """
    result = []
    for geom in patches.to_crs(crs).geometry:
        inside = geometry_mask([geom], out_shape=heights.shape, transform=transform, invert=True)
        cells = heights[inside]
        result.append(float(100 * np.nan_to_num(cells >= threshold_m).mean()) if cells.size else float("nan"))
    return result


# Habitats counted as forest for the canopy trend (Jack chose separate forest / open rates, 2026-11-16).
# All other land habitats (turf, turf_mature_hardwood, disturbed, wetland, oldfield) are "open".
FOREST_HABITATS = {"oak_hardwood", "oak_beech_hardwood", "mixed_forest", "floodplain_forest"}

# Two-sided 95% Student t critical values by degrees of freedom (standard table).
T_975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
         11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093,
         20: 2.086, 25: 2.060, 30: 2.042}


def linear_trend(years, values) -> tuple[float, float]:
    """Least-squares slope of values over years, and the half-width of its 95% confidence interval."""
    x, y = np.asarray(years, float), np.asarray(values, float)
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (intercept + slope * x)
    df = len(x) - 2
    se = np.sqrt((resid ** 2).sum() / df / ((x - x.mean()) ** 2).sum())
    t = T_975[min(T_975, key=lambda k: abs(k - df))]
    return float(slope), float(t * se)


def mean_inside(raster: np.ndarray, transform, shapes) -> float:
    """Mean of the raster cells whose centres fall inside any of the shapes (NaN cells ignored)."""
    inside = geometry_mask(list(shapes), out_shape=raster.shape, transform=transform, invert=True)
    return float(np.nanmean(raster[inside])) if inside.any() else float("nan")
