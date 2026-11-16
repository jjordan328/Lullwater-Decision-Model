"""Measure Lullwater's canopy trend from the USFS Tree Canopy Cover series (2011-2021) for forest and open patches.

For each year, the mean percent canopy of the 30 m cells whose centres fall inside forest patches, and
inside open land patches (turf, turf with hardwoods, disturbed, wetland, oldfield). The slope of each
series (percentage points per year) and its 95% confidence interval give CANOPY_BASE_CHANGE_FOREST and
CANOPY_BASE_CHANGE_OPEN. Writes data/processed/canopy_trend_tcc.json.

Run first: python scripts/download_tree_canopy.py
Run: python scripts/canopy_trend.py
"""

import json

import numpy as np
import rasterio

from lullwater.canopy import FOREST_HABITATS, linear_trend, mean_inside
from lullwater.db import PROJECT_ROOT, load_patches
from lullwater.download import RAW_DIR

YEARS = range(2011, 2022)
OUT = PROJECT_ROOT / "data" / "processed" / "canopy_trend_tcc.json"


def main():
    patches = load_patches()
    land = patches["habitat_type"] != "open_water"
    groups = {"forest": land & patches["habitat_type"].isin(FOREST_HABITATS),
              "open": land & ~patches["habitat_type"].isin(FOREST_HABITATS), "all_land": land}
    series = {name: [] for name in groups}
    for year in YEARS:
        with rasterio.open(RAW_DIR / "tree_canopy" / f"tcc_{year}.tif") as src:
            canopy = src.read(1).astype(float)
            canopy[canopy > 100] = np.nan  # 254/255 = background / no data
            shapes = patches.to_crs(src.crs).geometry
            for name, selected in groups.items():
                series[name].append(mean_inside(canopy, src.transform, shapes[selected]))
    result = {"years": list(YEARS), "source": "USFS/NLCD Tree Canopy Cover v2021-4 (MRLC), 30 m"}
    for name, values in series.items():
        slope, half = linear_trend(list(YEARS), values)
        result[name] = {"mean_canopy_pct": [round(v, 2) for v in values], "slope_pp_per_year": round(slope, 3),
                        "ci95_low": round(slope - half, 3), "ci95_high": round(slope + half, 3)}
        print(f"{name:9s} slope {slope:+.3f} pp/yr, 95% CI {slope - half:+.3f} to {slope + half:+.3f}; "
              f"series {[round(v, 1) for v in values]}")
    OUT.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Saved {OUT}")


if __name__ == "__main__":
    main()
