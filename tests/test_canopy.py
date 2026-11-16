"""Sanity tests for canopy height and cover, using a tiny made-up point cloud and ground surface."""

import geopandas as gpd
import laspy
import numpy as np
import pytest
import rasterio
from pyproj import CRS
from rasterio.transform import from_origin
from shapely.geometry import box

from lullwater.canopy import canopy_cover_pct, linear_trend, max_height_grid, mean_inside

GRID_CRS = "EPSG:5070"  # metres, so ground and point heights share units


def write_dem(path, ground_m=100.0, size=4):
    """Flat ground at ground_m on a size x size grid of 1 m cells, top-left corner at (0, size)."""
    with rasterio.open(path, "w", driver="GTiff", height=size, width=size, count=1, dtype="float32",
                       crs=GRID_CRS, transform=from_origin(0, size, 1, 1)) as dst:
        dst.write(np.full((size, size), ground_m, dtype="float32"), 1)
    return path


def write_points(path, xyz, classes):
    """Write a LAS file with the given points (metres, EPSG:5070) and classifications."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.add_crs(CRS.from_user_input(GRID_CRS))
    header.scales = np.array([0.01, 0.01, 0.01])
    header.offsets = np.array([0.0, 0.0, 0.0])
    las = laspy.LasData(header)
    xyz = np.asarray(xyz, float)
    las.x, las.y, las.z = xyz[:, 0], xyz[:, 1], xyz[:, 2]
    las.classification = np.asarray(classes, np.uint8)
    las.write(path)
    return path


def test_tallest_return_above_ground_per_cell(tmp_path):
    dem = write_dem(tmp_path / "dem.tif")
    # Two points in the top-left cell (keep the taller), one in the cell to its right.
    pts = write_points(tmp_path / "a.las", [(0.5, 3.5, 103.0), (0.5, 3.4, 112.0), (1.5, 3.5, 101.0)], [1, 5, 2])
    heights = max_height_grid([pts], dem)
    assert heights[0, 0] == pytest.approx(12.0, abs=0.01)
    assert heights[0, 1] == pytest.approx(1.0, abs=0.01)
    assert np.isnan(heights[3, 3])  # no points there


def test_noise_points_are_ignored(tmp_path):
    dem = write_dem(tmp_path / "dem.tif")
    pts = write_points(tmp_path / "b.las", [(0.5, 3.5, 104.0), (0.5, 3.5, 160.0)], [5, 18])  # 18 = high noise
    assert max_height_grid([pts], dem)[0, 0] == pytest.approx(4.0, abs=0.01)


def test_canopy_cover_counts_cells_at_or_above_threshold():
    heights = np.array([[10.0, 2.0], [6.0, np.nan]])
    patch = gpd.GeoDataFrame(geometry=[box(0, 0, 2, 2)], crs=GRID_CRS)
    # 4 cells; 2 are >= 5 m; the cell with no lidar (e.g. open water) counts as no canopy.
    cover = canopy_cover_pct(patch, heights, from_origin(0, 2, 1, 1), GRID_CRS, threshold_m=5.0)
    assert cover[0] == pytest.approx(50.0)


def test_buildings_are_not_canopy(tmp_path):
    dem = write_dem(tmp_path / "dem.tif")
    pts = write_points(tmp_path / "c.las", [(0.5, 3.5, 112.0), (1.5, 3.5, 112.0)], [5, 6])  # 6 = building
    heights = max_height_grid([pts], dem)
    assert heights[0, 0] == pytest.approx(12.0, abs=0.01) and np.isnan(heights[0, 1])


def test_linear_trend_recovers_slope_with_zero_interval_for_perfect_line():
    slope, half = linear_trend([2011, 2012, 2013, 2014], [80.0, 79.5, 79.0, 78.5])
    assert slope == pytest.approx(-0.5) and half == pytest.approx(0.0, abs=1e-9)


def test_mean_inside_ignores_nan_cells():
    grid = np.array([[10.0, np.nan], [30.0, 50.0]])
    shapes = gpd.GeoSeries([box(0, 0, 1, 2)], crs=GRID_CRS)  # left column only
    assert mean_inside(grid, from_origin(0, 2, 1, 1), shapes) == pytest.approx(20.0)
