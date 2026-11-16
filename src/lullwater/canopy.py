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

# Height (m) a cell's tallest return must reach to count as tree canopy. Chosen above the height
# of Chinese privet (up to ~3 m; Hanula et al. 2009 rating scale) so dense privet is not counted as
# canopy. (Claude's choice, 2026-11-15; see docs/decisions.md.)
CANOPY_HEIGHT_M = 5.0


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
