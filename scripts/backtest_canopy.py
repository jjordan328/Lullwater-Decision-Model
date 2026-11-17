"""Back-test the canopy inputs against the USFS Tree Canopy Cover (TCC) series and the 2019 lidar.

Checks: (1) do the lidar starting canopy values (10 m threshold) agree with TCC 2019 patch by patch?
(2) hold-out: rates fitted on 2011-2016 predict the 2016-2021 change? (3) within forest, do patches with more
mapped invasive cover lose canopy faster, and by roughly CANOPY_LOSS_PER_10PCT_INVASIVE?

Run: python scripts/backtest_canopy.py
"""

import warnings

import numpy as np
import pandas as pd
import rasterio

from lullwater.canopy import FOREST_HABITATS, canopy_cover_pct, linear_trend, mean_inside
from lullwater.db import PROJECT_ROOT, load_patches
from lullwater.download import RAW_DIR
from lullwater.params import load_parameters

YEARS = list(range(2011, 2022))
HEIGHTS = PROJECT_ROOT / "data" / "processed" / "canopy_height_2019.tif"


def tcc_by_patch(patches) -> pd.DataFrame:
    """Mean TCC canopy (%) of the 30 m cells centred in each patch, per year, plus the cell count."""
    out, cells = {}, None
    for year in YEARS:
        with rasterio.open(RAW_DIR / "tree_canopy" / f"tcc_{year}.tif") as src:
            canopy = src.read(1).astype(float)
            canopy[canopy > 100] = np.nan
            shapes = patches.to_crs(src.crs).geometry
            out[year] = [mean_inside(canopy, src.transform, [g]) for g in shapes]
            if cells is None:
                from rasterio.features import geometry_mask
                cells = [int(geometry_mask([g], canopy.shape, src.transform, invert=True).sum()) for g in shapes]
    df = pd.DataFrame(out, index=patches["patch_id"])
    df["cells"] = cells
    return df


def weighted_slope(x, y, w) -> tuple[float, float]:
    """Weighted least-squares slope of y on x and its standard error."""
    x, y, w = map(np.asarray, (x, y, w))
    xm, ym = np.average(x, weights=w), np.average(y, weights=w)
    sxx = np.sum(w * (x - xm) ** 2)
    b = np.sum(w * (x - xm) * (y - ym)) / sxx
    resid = y - (ym + b * (x - xm))
    wn = w / w.mean()                      # weights scaled to mean 1, so n - 2 degrees of freedom apply
    s2 = np.sum(wn * resid ** 2) / (len(x) - 2)
    return b, float(np.sqrt(s2 / np.sum(wn * (x - xm) ** 2)))


def main():
    """Print the canopy back-test."""
    warnings.simplefilter("ignore")
    patches = load_patches()
    land = patches["habitat_type"] != "open_water"
    forest = land & patches["habitat_type"].isin(FOREST_HABITATS)
    tcc = tcc_by_patch(patches)
    with rasterio.open(HEIGHTS) as src:
        h = src.read(1)
        lidar5 = canopy_cover_pct(patches, h, src.transform, src.crs, threshold_m=5.0)
    df = patches.set_index("patch_id")[["habitat_type", "area_m2", "invasive_cover_pct", "canopy_cover_pct"]].copy()
    df["lidar5"] = lidar5
    df = df.join(tcc)
    df["land"], df["forest"] = land.to_numpy(), forest.to_numpy()

    print("1. Starting canopy: lidar 2019 vs TCC 2019 (patches with >= 5 TCC cells)")
    ok = df[df.land & (df.cells >= 5)]
    for col, label in (("canopy_cover_pct", "lidar >= 10 m"), ("lidar5", "lidar >= 5 m")):
        r = np.corrcoef(ok[col], ok[2019])[0, 1]
        bias = np.average(ok[col] - ok[2019], weights=ok.area_m2)
        print(f"   {label}: correlation {r:.2f}, area-weighted mean difference (lidar - TCC) {bias:+.1f} points")
    print(ok[["habitat_type", "canopy_cover_pct", "lidar5", 2019]].round(1).sort_values(2019).to_string())

    print("\n2. Hold-out: fit on 2011-2016, predict 2016 -> 2021 (area-weighted group means)")
    for name, sel in (("forest", df.forest), ("open", df.land & ~df.forest)):
        g = df[sel & (df.cells >= 1)]
        series = [np.average(g[y], weights=g.cells) for y in YEARS]
        fit_slope, _ = linear_trend(YEARS[:6], series[:6])
        fitted_2016 = np.polyval(np.polyfit(YEARS[:6], series[:6], 1), 2016)
        pred, actual = fitted_2016 + 5 * fit_slope, series[-1]
        full, half = linear_trend(YEARS, series)
        print(f"   {name}: 2011-16 slope {fit_slope:+.2f}/yr -> predicted 2021 {pred:.1f}, actual {actual:.1f} "
              f"(error {pred - actual:+.1f}); full-series slope {full:+.2f} +/- {half:.2f}; "
              f"series {[round(v, 1) for v in series]}")

    print("\n3. Forest patches: canopy trend 2011-2021 vs Map 8 invasive cover (weighted by TCC cells, >= 5 cells)")
    f = df[df.forest & (df.cells >= 5)].copy()
    f["slope"] = [linear_trend(YEARS, list(row[YEARS]))[0] for _, row in f.iterrows()]
    b, se = weighted_slope(f.invasive_cover_pct / 10, f.slope, f.cells)
    loss = load_parameters().set_index("param_id").loc["CANOPY_LOSS_PER_10PCT_INVASIVE", ["low", "mid", "high"]]
    print(f"   slope change per 10% invasive cover: {b:+.3f} pp/yr (SE {se:.3f}); model assumes "
          f"-{float(loss['mid']):.3f} (range -{float(loss['low']):.3f} to -{float(loss['high']):.3f})")
    bu, seu = weighted_slope(f.invasive_cover_pct / 10, f.slope, np.ones(len(f)))
    rho = f.invasive_cover_pct.rank().corr(f.slope.rank())
    print(f"   unweighted: {bu:+.3f} (SE {seu:.3f}); Spearman rank correlation {rho:+.2f} (n = {len(f)})")
    print(f[["habitat_type", "invasive_cover_pct", "cells", "slope"]].round(2).sort_values("invasive_cover_pct").to_string())


if __name__ == "__main__":
    main()
