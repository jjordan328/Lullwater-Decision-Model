"""Build a 1 m canopy height raster from the 2019 lidar (leaf-on, April 2019) on the DEM grid.

Writes data/processed/canopy_height_2019.tif: tallest return above ground (m) per cell.
scripts/build_patches.py uses it to fill canopy_cover_pct.

The 2010 DeKalb lidar is not used: it was flown leaf-off (January 2010) at much lower point density,
so comparing it with 2019 would mostly measure season and sensor differences, not canopy change.

Run: python scripts/build_canopy_height.py
"""

import numpy as np
import rasterio

from lullwater.canopy import max_height_grid
from lullwater.db import PROJECT_ROOT
from lullwater.download import RAW_DIR
from lullwater.patch_attributes import DEM_PATH

LIDAR_DIR = RAW_DIR / "3dep_lidar" / "GA_Statewide_2018_B18_DRRA"
OUT_PATH = PROJECT_ROOT / "data" / "processed" / "canopy_height_2019.tif"


def main():
    tiles = sorted(LIDAR_DIR.glob("*.laz"))
    if not tiles:
        raise SystemExit("No 2019 lidar tiles. Run: python scripts/download_3dep_lidar.py --download GA_Statewide_2018_B18_DRRA")
    print(f"Reading {len(tiles)} tiles...")
    heights = max_height_grid(tiles, DEM_PATH)

    with rasterio.open(DEM_PATH) as dem:
        profile = dem.profile
    profile.update(dtype="float32", nodata=np.nan, compress="deflate")
    with rasterio.open(OUT_PATH, "w", **profile) as dst:
        dst.write(heights.astype("float32"), 1)

    valid = heights[~np.isnan(heights)]
    print(f"Saved {OUT_PATH}")
    print(f"  cells with lidar: {valid.size / heights.size:.1%}; "
          f"height m: median {np.median(valid):.1f}, 95th pct {np.quantile(valid, 0.95):.1f}, max {valid.max():.1f}")


if __name__ == "__main__":
    main()
