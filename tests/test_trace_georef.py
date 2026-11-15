"""Sanity tests for map tracing and georeferencing, using small synthetic images (not the real map)."""

import numpy as np
import pytest
from shapely.affinity import affine_transform
from shapely.geometry import Polygon, box

from lullwater.georef import apply_transform, boundary_points, fit_similarity, icp_georeference
from lullwater.trace import UNKNOWN, classify_by_colour, fill_unknown, remove_specks, remove_thin

RED, GREEN = (200, 30, 30), (30, 200, 30)


def test_classify_nearest_colour_and_unknown():
    image = np.array([[RED, GREEN, (0, 0, 0)]], dtype=np.uint8)
    labels = classify_by_colour(image, {1: RED, 2: GREEN}, max_distance=30)
    assert labels.tolist() == [[1, 2, UNKNOWN]]


def test_fill_unknown_takes_neighbour_label():
    labels = np.full((5, 5), 2)
    labels[2, 2] = UNKNOWN
    filled = fill_unknown(labels, np.ones((5, 5), bool))
    assert filled[2, 2] == 2


def test_fill_unknown_respects_region():
    labels = np.full((3, 3), UNKNOWN)
    labels[0, 0] = 1
    region = np.zeros((3, 3), bool)
    region[0, :2] = True
    filled = fill_unknown(labels, region)
    assert filled[0, 1] == 1 and filled[2, 2] == UNKNOWN


def test_remove_thin_drops_lines_keeps_blocks():
    labels = np.zeros((20, 20), int)
    labels[2:12, 2:12] = 1   # 10 px block: kept
    labels[15, :] = 2        # 1 px line: removed
    out = remove_thin(labels, radius=1)
    assert (out[3:11, 3:11] == 1).all()
    assert not (out == 2).any()


def test_remove_specks_merges_small_groups():
    labels = np.ones((10, 10), np.int32)
    labels[5, 5] = 2
    out = remove_specks(labels, np.ones((10, 10), bool), min_pixels=4)
    assert (out == 1).all()


def test_fit_similarity_recovers_known_transform():
    src = np.array([[0, 0], [10, 0], [10, 5], [0, 5], [3, 7]], float)
    angle, scale, shift = np.radians(20), 3.0, np.array([100.0, -50.0])
    rot = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    dst = src @ (scale * rot).T + shift
    matrix = fit_similarity(src, dst)
    assert apply_transform(matrix, src) == pytest.approx(dst)


def test_icp_georeference_recovers_scanned_boundary():
    # A known "real" polygon, and the pixels a north-up scan of it would show.
    real = Polygon([(1000, 1000), (1600, 1000), (1600, 1300), (1300, 1500), (1000, 1400)])
    # Pixel -> map: 2 units per pixel, rows grow southward, origin at (900, 1600).
    to_pixels = [0.5, 0, 0, -0.5, -450, 800]
    scanned = affine_transform(real, to_pixels)
    pixels = boundary_points(scanned, spacing=2)
    matrix, residuals = icp_georeference(pixels, real, spacing=5)
    assert np.median(residuals) < 3
    assert apply_transform(matrix, np.array([[50.0, 300.0]]))[0] == pytest.approx([1000, 1000], abs=5)
