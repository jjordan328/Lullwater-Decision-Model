"""Sanity tests for raster reading and summaries, using small fake rasters (not real data)."""

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import box

from lullwater.rasters import summarize_categories, summarize_continuous, values_inside

CRS = "EPSG:5070"


def write_raster(path, array, nodata=None):
    """Write a 1 m pixel test raster with its top-left corner at (0, 4)."""
    with rasterio.open(path, "w", driver="GTiff", height=array.shape[0], width=array.shape[1], count=1,
                       dtype=array.dtype, crs=CRS, transform=from_origin(0, array.shape[0], 1, 1),
                       nodata=nodata) as dst:
        dst.write(array, 1)
    return path


def left_half() -> gpd.GeoDataFrame:
    """A boundary covering the left two columns of a 4x4 raster."""
    return gpd.GeoDataFrame(geometry=[box(0, 0, 2, 4)], crs=CRS)


def test_only_pixels_inside_boundary_are_returned(tmp_path):
    array = np.array([[1, 1, 9, 9]] * 4, dtype="float32")
    values = values_inside(write_raster(tmp_path / "a.tif", array), left_half())
    assert values.size == 8 and set(values.tolist()) == {1.0}


def test_nodata_pixels_are_dropped(tmp_path):
    array = np.array([[1, -1, 5, 5]] * 4, dtype="float32")
    values = values_inside(write_raster(tmp_path / "b.tif", array, nodata=-1), left_half())
    assert values.size == 4


def test_zero_kept_when_zero_is_valid(tmp_path):
    # Like NLCD impervious: the file says 0 is nodata, but 0 means 0%.
    array = np.array([[0, 10, 5, 5]] * 4, dtype="uint8")
    path = write_raster(tmp_path / "c.tif", array, nodata=0)
    assert values_inside(path, left_half()).size == 4
    assert values_inside(path, left_half(), zero_is_valid=True).size == 8


def test_boundary_in_other_crs_is_reprojected(tmp_path):
    array = np.array([[1, 1, 9, 9]] * 4, dtype="float32")
    path = write_raster(tmp_path / "d.tif", array)
    values = values_inside(path, left_half().to_crs("EPSG:4326"))
    assert set(values.tolist()) == {1.0}


def test_summarize_continuous():
    s = summarize_continuous(np.array([1.0, 2.0, 3.0, 10.0]))
    assert s == {"n_pixels": 4, "min": 1.0, "median": 2.5, "max": 10.0}


def test_summarize_categories_shares_sum_to_one_and_sorted():
    shares = summarize_categories(np.array([41, 41, 41, 11]), {41: "Deciduous forest", 11: "Open water"})
    assert list(shares) == ["Deciduous forest", "Open water"]
    assert sum(shares.values()) == pytest.approx(1.0)
    assert shares["Deciduous forest"] == pytest.approx(0.75)
