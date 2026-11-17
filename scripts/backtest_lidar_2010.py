"""Limited canopy back-test: tall-tree presence in 2010 (leaf-off) vs 2019 (leaf-on) lidar, by patch.

The 2010 DeKalb County lidar was flown leaf-off at low point density, so canopy *cover* cannot be compared
directly with the leaf-on 2019 survey. Bare branches still return pulses at height, so this compares a coarse,
more robust measure: the share of 5 m cells containing any return >= 10 m above ground. It can reveal large
losses (blowdowns, clearing) but small declines are hidden by the season and sensor differences.

The 2010 tiles carry no CRS; their coordinates and elevations match Georgia State Plane West (EPSG:2240,
US survey feet), the project CRS.

Run: python scripts/backtest_lidar_2010.py
"""

import warnings

import laspy
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.features import geometry_mask

from lullwater.canopy import CANOPY_HEIGHT_M, EXCLUDED_CLASSES
from lullwater.db import PROJECT_CRS, US_SURVEY_FOOT_M, load_patches
from lullwater.download import RAW_DIR
from lullwater.patch_attributes import DEM_PATH

CELL = 5  # DEM cells (1 m) per coarse cell side
DIRS = {2010: RAW_DIR / "3dep_lidar" / "GA_DEKALBCO_2010", 2019: RAW_DIR / "3dep_lidar" / "GA_Statewide_2018_B18_DRRA"}


def tallest(paths, ground, transform, dem_crs, assume_crs=None) -> np.ndarray:
    """Tallest return above ground per DEM cell (NaN where no points)."""
    inv = ~transform
    out = np.full(ground.shape, -np.inf)
    for path in paths:
        las = laspy.read(path)
        crs = las.header.parse_crs()
        if crs is None:
            src_crs, z_to_m = assume_crs, US_SURVEY_FOOT_M
        else:
            z_to_m = crs.axis_info[-1].unit_conversion_factor if len(crs.axis_info) == 3 else 1.0
            src_crs = crs.sub_crs_list[0] if crs.is_compound else crs
        keep = ~np.isin(np.asarray(las.classification), EXCLUDED_CLASSES)
        x, y = Transformer.from_crs(src_crs, dem_crs, always_xy=True).transform(np.asarray(las.x)[keep],
                                                                                 np.asarray(las.y)[keep])
        z = np.asarray(las.z)[keep] * z_to_m
        cols, rows = inv * (x, y)
        rows, cols = np.floor(rows).astype(int), np.floor(cols).astype(int)
        ok = (rows >= 0) & (rows < ground.shape[0]) & (cols >= 0) & (cols < ground.shape[1])
        np.maximum.at(out, (rows[ok], cols[ok]), z[ok] - ground[rows[ok], cols[ok]])
    out[np.isneginf(out)] = np.nan
    return out


def coarse_tall(h: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per coarse cell: any return >= threshold (bool) and whether the cell had any return."""
    r, c = (h.shape[0] // CELL) * CELL, (h.shape[1] // CELL) * CELL
    blocks = h[:r, :c].reshape(r // CELL, CELL, c // CELL, CELL)
    has = ~np.all(np.isnan(blocks), axis=(1, 3))
    tall = np.nanmax(np.where(np.isnan(blocks), -1, blocks), axis=(1, 3)) >= CANOPY_HEIGHT_M
    return tall, has


def main():
    """Print tall-tree presence by patch for both years."""
    warnings.simplefilter("ignore")
    with rasterio.open(DEM_PATH) as dem:
        ground, transform, dem_crs = dem.read(1).astype(float), dem.transform, dem.crs
    patches = load_patches()
    coarse_transform = transform * transform.scale(CELL, CELL)
    res = {}
    for year, d in DIRS.items():
        h = tallest(sorted(d.glob("*.laz")), ground, transform, dem_crs, assume_crs=PROJECT_CRS)
        tall, has = coarse_tall(h)
        density = np.isfinite(h).mean()
        print(f"{year}: share of 1 m cells with any return {density:.2f}")
        res[year] = (tall, has)
    rows = []
    shapes = patches.to_crs(dem_crs).geometry
    for pid, hab, geom in zip(patches.patch_id, patches.habitat_type, shapes):
        m = geometry_mask([geom], res[2019][0].shape, coarse_transform, invert=True)
        both = m & res[2010][1] & res[2019][1]
        if both.sum() < 20:
            continue
        rows.append({"patch": pid, "habitat": hab, "cells": int(both.sum()),
                     "tall_2010": 100 * res[2010][0][both].mean(), "tall_2019": 100 * res[2019][0][both].mean()})
    df = pd.DataFrame(rows)
    df["change"] = df.tall_2019 - df.tall_2010
    covered = patches.set_index("patch_id").area_m2
    print(f"Patches with >= 20 coarse cells covered by both surveys: {len(df)} of {len(patches)}")
    print(df.round(1).sort_values("change").to_string(index=False))
    land = df[df.habitat != "open_water"]
    w = land.cells
    print(f"Land, cell-weighted: 2010 {np.average(land.tall_2010, weights=w):.1f}%, "
          f"2019 {np.average(land.tall_2019, weights=w):.1f}% of 5 m cells with a return >= {CANOPY_HEIGHT_M:.0f} m")


if __name__ == "__main__":
    main()
