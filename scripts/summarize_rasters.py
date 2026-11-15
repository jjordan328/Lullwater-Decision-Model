"""Print a quick summary of each downloaded raster inside the preserve boundary (a data sanity check).

Run: python scripts/summarize_rasters.py
"""

from lullwater.download import RAW_DIR, load_boundary
from lullwater.rasters import NLCD_CLASSES, summarize_categories, summarize_continuous, values_inside

RASTERS = [
    # (file, kind, zero_is_valid, unit)
    ("3dep/dem_3dep.tif", "continuous", False, "m elevation"),
    ("nlcd/nlcd_2021_land_cover.tif", "categorical", False, None),
    ("nlcd/nlcd_2021_impervious.tif", "continuous", True, "% impervious"),
]


def main():
    boundary = load_boundary()
    for name, kind, zero_is_valid, unit in RASTERS:
        path = RAW_DIR / name
        if not path.exists():
            print(f"\n{name}: not downloaded")
            continue
        values = values_inside(path, boundary, zero_is_valid=zero_is_valid)
        print(f"\n{name} ({values.size:,} pixels inside the preserve)")
        if kind == "categorical":
            for label, share in summarize_categories(values, NLCD_CLASSES).items():
                print(f"  {share:6.1%}  {label}")
        else:
            s = summarize_continuous(values)
            print(f"  {unit}: min {s['min']:.1f}, median {s['median']:.1f}, max {s['max']:.1f}")


if __name__ == "__main__":
    main()
