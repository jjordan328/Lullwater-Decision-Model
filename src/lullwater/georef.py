"""Georeference a scanned map by fitting its drawn boundary line to a known boundary polygon.

The fit is a similarity transform (uniform scale, rotation, shift) from image pixels to
map coordinates, found by iterative closest point (ICP): match each boundary pixel to the
nearest point on the known boundary, fit the transform, repeat. The worst-matching pixels
are dropped each round so stray marks of the same colour don't pull the fit off.
"""

import numpy as np
from shapely.geometry import Polygon


def fit_similarity(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Least-squares similarity transform mapping src points onto dst points (Umeyama method); returns a 3x3 matrix."""
    src_mean, dst_mean = src.mean(axis=0), dst.mean(axis=0)
    src_c, dst_c = src - src_mean, dst - dst_mean
    u, s, vt = np.linalg.svd(dst_c.T @ src_c / len(src))
    d = np.diag([1.0, np.sign(np.linalg.det(u @ vt))])  # prevents a mirror-image fit
    rotation = u @ d @ vt
    scale = np.trace(np.diag(s) @ d) / src_c.var(axis=0).sum()
    matrix = np.eye(3)
    matrix[:2, :2] = scale * rotation
    matrix[:2, 2] = dst_mean - scale * rotation @ src_mean
    return matrix


def apply_transform(matrix: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Apply a 3x3 transform matrix to an (n, 2) array of points."""
    return points @ matrix[:2, :2].T + matrix[:2, 2]


def boundary_points(polygon: Polygon, spacing: float) -> np.ndarray:
    """Points every `spacing` units along a polygon's outer boundary."""
    ring = polygon.exterior
    distances = np.arange(0, ring.length, spacing)
    return np.array([ring.interpolate(d).coords[0] for d in distances])


def nearest(points: np.ndarray, targets: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each point, the nearest target point and the distance to it."""
    d2 = ((points[:, None, :] - targets[None, :, :]) ** 2).sum(axis=2)
    index = d2.argmin(axis=1)
    return targets[index], np.sqrt(d2[np.arange(len(points)), index])


def initial_transform(pixels: np.ndarray, polygon: Polygon) -> np.ndarray:
    """Starting guess: north-up map (image rows increase southward), boxes of pixels and polygon matched."""
    px_min, px_max = pixels.min(axis=0), pixels.max(axis=0)
    minx, miny, maxx, maxy = polygon.bounds
    scale = np.mean([(maxx - minx) / (px_max[0] - px_min[0]), (maxy - miny) / (px_max[1] - px_min[1])])
    matrix = np.eye(3)
    matrix[0, 0], matrix[1, 1] = scale, -scale
    matrix[0, 2] = minx - scale * px_min[0]
    matrix[1, 2] = maxy + scale * px_min[1]
    return matrix


def icp_georeference(pixels: np.ndarray, polygon: Polygon, spacing: float,
                     iterations: int = 50, keep_fraction: float = 0.85) -> tuple[np.ndarray, np.ndarray]:
    """Fit pixel (col, row) boundary points to the polygon's boundary; returns (matrix, residual distances)."""
    # Rows grow downward in images; flip so pixel space is right-handed like map space.
    flipped = pixels * np.array([1.0, -1.0])
    targets = boundary_points(polygon, spacing)
    start = initial_transform(pixels, polygon)
    start[:2, 1] *= -1  # account for the flip in the starting guess
    matrix = start
    for _ in range(iterations):
        matched, dist = nearest(apply_transform(matrix, flipped), targets)
        keep = dist <= np.quantile(dist, keep_fraction)
        matrix = fit_similarity(flipped[keep], matched[keep])
    _, residuals = nearest(apply_transform(matrix, flipped), targets)
    # Fold the flip into the returned matrix so it takes raw (col, row) pixels.
    flip = np.diag([1.0, -1.0, 1.0])
    return matrix @ flip, residuals
