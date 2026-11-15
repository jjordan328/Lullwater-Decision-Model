"""Read raster files and summarize their values inside the preserve boundary (for data checks)."""

from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import geometry_mask

# NLCD land cover class codes and names (from the NLCD legend).
NLCD_CLASSES = {
    11: "Open water",
    12: "Perennial ice/snow",
    21: "Developed, open space",
    22: "Developed, low intensity",
    23: "Developed, medium intensity",
    24: "Developed, high intensity",
    31: "Barren land",
    41: "Deciduous forest",
    42: "Evergreen forest",
    43: "Mixed forest",
    52: "Shrub/scrub",
    71: "Grassland/herbaceous",
    81: "Pasture/hay",
    82: "Cultivated crops",
    90: "Woody wetlands",
    95: "Emergent herbaceous wetlands",
}


def values_inside(path: Path, boundary: gpd.GeoDataFrame, zero_is_valid: bool = False) -> np.ndarray:
    """Return the raster's pixel values whose centres fall inside the boundary, dropping no-data pixels.

    Set zero_is_valid=True for rasters where the file wrongly labels 0 as no-data
    (e.g. NLCD impervious, where 0 means 0% impervious).
    """
    with rasterio.open(path) as raster:
        band = raster.read(1)
        shapes = boundary.to_crs(raster.crs).geometry
        inside = geometry_mask(shapes, out_shape=band.shape, transform=raster.transform, invert=True)
        nodata = raster.nodata
    if zero_is_valid and nodata == 0:
        nodata = None
    values = band[inside]
    if nodata is not None:
        values = values[values != nodata]
    if np.issubdtype(values.dtype, np.floating):
        values = values[~np.isnan(values)]
    return values


def summarize_continuous(values: np.ndarray) -> dict:
    """Min, median, max, and pixel count of a continuous raster's values."""
    return {"n_pixels": int(values.size), "min": float(values.min()),
            "median": float(np.median(values)), "max": float(values.max())}


def summarize_categories(values: np.ndarray, names: dict | None = None) -> dict:
    """Share of pixels in each category, largest first."""
    codes, counts = np.unique(values, return_counts=True)
    shares = {int(c): n / counts.sum() for c, n in zip(codes, counts)}
    ordered = sorted(shares.items(), key=lambda item: -item[1])
    return {(names or {}).get(code, str(code)): share for code, share in ordered}
