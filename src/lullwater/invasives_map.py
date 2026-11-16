"""Invasive-plant zones traced from Map 8 (Invasive Plants Plan) of the 2002 Lullwater plan.

Jack chose to set each patch's starting invasive cover from Map 8 (2026-11-16): the percent of the
patch's area inside a mapped invasive zone. Map 8 shows where invasives grew in 2002, not how dense
they were, so this is an area-extent proxy for cover.

Map 8 shares Map 7's base map, so it is georeferenced the same way (boundary line fitted to OSM).
Invasive fills are pale yellow/tan tints; they are found by their tint, (R + G) / 2 - B.
"""

import geopandas as gpd
import numpy as np
import rasterio
from affine import Affine
from rasterio.features import geometry_mask

from lullwater.db import PROJECT_CRS, PROJECT_ROOT, US_SURVEY_FOOT_M
from lullwater.georef import icp_georeference
from lullwater.zones import boundary_line_pixels

MAP8_PATH = PROJECT_ROOT / "data" / "raw" / "emory" / "map8_invasive_plants.jpg"

# Mean tint of each Map 8 legend swatch, measured from the image (Claude, 2026-11-16). Unshaded paper: -1 to 6.
LEGEND_TINT = {"privet": 47.6, "english_ivy": 34.5, "japanese_honeysuckle": 85.1, "mimosa": 39.2,
               "eleagnus": 47.2, "kudzu": 10.3, "multiple_invasive": 12.7}

# Tint at or above which a pixel counts as an invasive zone: halfway between paper with contour lines (~6)
# and the palest solid fill (ivy, 34.5). Kudzu and "multiple invasive" (10-13, pale hatching) fall below it
# and are mostly missed. (Claude's choice, 2026-11-16.)
TINT_THRESHOLD = 20.0
LINE_BRIGHTNESS = 170   # darker pixels are drawn lines/text; their tint is filled in from surrounding paper
SMOOTH_PX = 7           # averaging window (~15 m) that evens out fill hatching
BOUNDARY_HALO_PX = 2    # pixels either side of the brown boundary line treated as line


def tint(image: np.ndarray) -> np.ndarray:
    """Yellow/tan tint of each pixel: mean of red and green minus blue."""
    rgb = image.astype(float)
    return (rgb[..., 0] + rgb[..., 1]) / 2 - rgb[..., 2]


def box_sum(values: np.ndarray, size: int) -> np.ndarray:
    """Sum over a size x size window centred on each cell (zero padding at the edges)."""
    half = size // 2
    padded = np.pad(values, ((half + 1, half), (half + 1, half)))
    c = padded.cumsum(axis=0).cumsum(axis=1)
    return c[size:, size:] - c[:-size, size:] - c[size:, :-size] + c[:-size, :-size]


def line_pixels(image: np.ndarray, line_brightness: float = LINE_BRIGHTNESS) -> np.ndarray:
    """Drawn lines: dark pixels, plus the brown preserve boundary and the pixels next to it (its pale halo is tinted)."""
    lines = image.astype(float).mean(axis=2) < line_brightness
    boundary = np.zeros(lines.shape)
    cols, rows = boundary_line_pixels(image).astype(int).T
    boundary[rows, cols] = 1
    return lines | (box_sum(boundary, 2 * BOUNDARY_HALO_PX + 1) > 0)


def smoothed_tint(image: np.ndarray, size: int = SMOOTH_PX, line_brightness: float = LINE_BRIGHTNESS) -> np.ndarray:
    """Tint averaged over a size x size window, ignoring drawn-line pixels (normalized averaging)."""
    valid = (~line_pixels(image, line_brightness)).astype(float)
    total = box_sum(tint(image) * valid, size)
    weight = box_sum(valid, size)
    return np.where(weight > 0, total / np.maximum(weight, 1e-9), 0.0)


def invasive_mask(image: np.ndarray, threshold: float = TINT_THRESHOLD) -> np.ndarray:
    """True where the map shows an invasive-plant zone."""
    return smoothed_tint(image) >= threshold


def trace_map8(boundary: gpd.GeoDataFrame) -> tuple[np.ndarray, Affine, dict]:
    """Invasive-zone mask of Map 8, its georeferencing transform (project CRS), and fit diagnostics."""
    with rasterio.open(MAP8_PATH) as src:
        image = src.read().transpose(1, 2, 0)
    preserve = boundary.to_crs(PROJECT_CRS).union_all()
    matrix, residuals = icp_georeference(boundary_line_pixels(image), preserve, spacing=10)
    transform = Affine(*matrix[0], *matrix[1]) * Affine.translation(-0.5, -0.5)
    residuals_m = residuals * US_SURVEY_FOOT_M
    mask = invasive_mask(image)
    mask[:120] = False  # legend
    diagnostics = {
        "pixel_size_m": round(float(np.sqrt(abs(np.linalg.det(matrix[:2, :2]))) * US_SURVEY_FOOT_M), 2),
        "boundary_fit_median_m": round(float(np.median(residuals_m)), 1),
        "boundary_fit_p85_m": round(float(np.percentile(residuals_m, 85)), 1),
        "tint_threshold": TINT_THRESHOLD,
    }
    return mask, transform, diagnostics


def share_in_zones(patches: gpd.GeoDataFrame, mask: np.ndarray, transform: Affine) -> list[float]:
    """Percent of each patch's map pixels (by pixel centre) that fall in an invasive zone."""
    result = []
    for geom in patches.to_crs(PROJECT_CRS).geometry:
        inside = geometry_mask([geom], out_shape=mask.shape, transform=transform, invert=True)
        result.append(float(100 * mask[inside].mean()) if inside.any() else float("nan"))
    return result
