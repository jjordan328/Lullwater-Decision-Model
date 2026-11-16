"""Sanity tests for tracing invasive zones from Map 8, on small made-up images."""

import geopandas as gpd
import numpy as np
import pytest
from rasterio.transform import from_origin
from shapely.geometry import box

from lullwater.db import PROJECT_CRS
from lullwater.invasives_map import box_sum, invasive_mask, share_in_zones, tint

PAPER = (245, 250, 246)
PRIVET = (236, 240, 190)  # Map 8 legend swatch colour


def test_tint_is_high_for_privet_fill_and_near_zero_for_paper():
    image = np.array([[PAPER, PRIVET]], dtype=np.uint8)
    t = tint(image)
    assert t[0, 0] < 6 and t[0, 1] > 40


def test_box_sum_matches_direct_window_sum():
    a = np.arange(30.0).reshape(5, 6)
    direct = np.array([[a[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2].sum() for j in range(6)] for i in range(5)])
    assert np.allclose(box_sum(a, 3), direct)


def test_mask_finds_tinted_block_and_ignores_dark_lines():
    image = np.full((40, 40, 3), PAPER, dtype=np.uint8)
    image[10:30, 10:30] = PRIVET
    image[:, 35] = (60, 90, 60)  # a dark green drawn line on paper
    mask = invasive_mask(image)
    assert mask[20, 20] and not mask[2, 2] and not mask[20, 35]


def test_share_in_zones_is_percent_of_patch_pixels():
    mask = np.zeros((4, 4), bool)
    mask[:, :1] = True  # left column of a 4 x 4 grid of 1 ft cells
    patch = gpd.GeoDataFrame(geometry=[box(0, 0, 2, 4)], crs=PROJECT_CRS)  # left two columns
    assert share_in_zones(patch, mask, from_origin(0, 4, 1, 1)) == [pytest.approx(50.0)]
