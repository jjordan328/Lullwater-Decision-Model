"""Sanity tests for patch attribute calculations, using simple made-up shapes and surfaces."""

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString, box

from lullwater.db import PROJECT_CRS, US_SURVEY_FOOT_M
from lullwater.patch_attributes import dominant_category, min_distance_m, slope_percent


def test_slope_of_tilted_plane():
    # Rises 1 m for every 10 m east: a 10% slope everywhere.
    x = np.arange(20) * 10.0
    elevation = np.tile(x * 0.1, (20, 1))
    assert slope_percent(elevation, 10.0) == pytest.approx(np.full((20, 20), 10.0))


def test_slope_of_flat_ground_is_zero():
    assert slope_percent(np.full((5, 5), 280.0), 1.0).max() == 0


def test_dominant_category_picks_largest_overlap():
    patch = gpd.GeoDataFrame(geometry=[box(0, 0, 10, 10)], crs=PROJECT_CRS)
    soils = gpd.GeoDataFrame({"muname": ["A", "B"]}, geometry=[box(0, 0, 3, 10), box(3, 0, 10, 10)], crs=PROJECT_CRS)
    assert dominant_category(patch, soils, "muname") == ["B"]


def test_dominant_category_none_without_overlap():
    patch = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)], crs=PROJECT_CRS)
    soils = gpd.GeoDataFrame({"muname": ["A"]}, geometry=[box(5, 5, 6, 6)], crs=PROJECT_CRS)
    assert dominant_category(patch, soils, "muname") == [None]


def test_min_distance_in_metres_and_zero_when_touching():
    patches = gpd.GeoDataFrame(geometry=[box(0, 0, 10, 10), box(100, 0, 110, 10)], crs=PROJECT_CRS)
    line = gpd.GeoSeries([LineString([(5, -5), (5, 20)])], crs=PROJECT_CRS)  # crosses the first patch
    distances = min_distance_m(patches, line)
    assert distances[0] == 0
    assert distances[1] == pytest.approx(95 * US_SURVEY_FOOT_M)  # 95 ft in metres
