"""Sanity tests for patch attribute calculations, using simple made-up shapes and surfaces."""

import json

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import LineString, box

from lullwater.db import PROJECT_CRS, US_SURVEY_FOOT_M
from lullwater.patch_attributes import (area_weighted_k, dominant_category, fill_missing_k, line_length_in_patches_m, mapunit_k_factors, min_distance_m,
                                        rusle_l_factor, rusle_s_factor, slope_percent)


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


# RUSLE slope and soil factors


@pytest.mark.parametrize("slope, length_ft, table_ls", [
    (4, 75, 0.46), (10, 75, 1.19), (20, 75, 2.84), (40, 75, 5.84), (10, 150, 1.51), (60, 150, 12.16),
])
def test_ls_matches_nrcs_rusle_table_low_rill_ratio(slope, length_ft, table_ls):
    # NRCS RUSLE chapter 3, Table 1-1 (rangeland and other consolidated soils with cover).
    assert float(rusle_s_factor(slope) * rusle_l_factor(slope, length_ft)) == pytest.approx(table_ls, rel=0.02)


def test_l_factor_is_one_at_unit_plot_length():
    assert float(rusle_l_factor(15, 72.6)) == pytest.approx(1.0)


def test_s_factor_switches_equation_at_9_percent():
    assert float(rusle_s_factor(8.9)) < float(rusle_s_factor(9.0)) + 0.05  # nearly continuous at the switch
    assert float(rusle_s_factor(0)) == pytest.approx(0.03)


def test_mapunit_k_is_component_weighted_and_skips_missing(tmp_path):
    table = {"Table": [["mukey", "comppct_r", "kwfact"],
                       ["A", "80", ".30"], ["A", "20", ".10"],   # (0.30*80 + 0.10*20) / 100 = 0.26
                       ["B", "100", None]]}                       # no K (e.g. Water)
    path = tmp_path / "components.json"
    path.write_text(json.dumps(table))
    k = mapunit_k_factors(path)
    assert k["A"] == pytest.approx(0.26) and "B" not in k


def test_area_weighted_k():
    patch = gpd.GeoDataFrame(geometry=[box(0, 0, 10, 10)], crs=PROJECT_CRS)
    soils = gpd.GeoDataFrame({"mukey": ["A", "B", "W"]},
                             geometry=[box(0, 0, 5, 10), box(5, 0, 10, 10), box(0, 0, 10, 10)], crs=PROJECT_CRS)
    # W (water) has no K and is ignored; A and B split the patch evenly.
    assert area_weighted_k(patch, soils, {"A": 0.2, "B": 0.4}) == [pytest.approx(0.3)]


def test_island_with_no_k_borrows_nearest_soil_k():
    soils = gpd.GeoDataFrame({"mukey": ["water", "shore", "far"]},
                             geometry=[box(0, 0, 100, 100), box(100, 0, 120, 100), box(500, 0, 600, 100)], crs=PROJECT_CRS)
    patches = gpd.GeoDataFrame({"habitat_type": ["oak_hardwood", "open_water"]},
                               geometry=[box(40, 40, 60, 60), box(0, 0, 30, 30)], crs=PROJECT_CRS)
    k, filled = fill_missing_k(patches, [np.nan, np.nan], soils, {"shore": 0.3, "far": 0.1})
    assert k[0] == 0.3 and filled == [True, False] and np.isnan(k[1])


def test_line_length_inside_each_patch():
    patches = gpd.GeoDataFrame(geometry=[box(0, 0, 100, 100), box(100, 0, 200, 100), box(300, 0, 400, 100)],
                               crs=PROJECT_CRS)
    line = gpd.GeoSeries([LineString([(50, 50), (150, 50)])], crs=PROJECT_CRS)
    lengths = line_length_in_patches_m(patches, line)
    assert lengths == pytest.approx([50 * US_SURVEY_FOOT_M, 50 * US_SURVEY_FOOT_M, 0.0])
