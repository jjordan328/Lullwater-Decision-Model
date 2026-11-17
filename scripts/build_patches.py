"""Build the patches layer from Map 7 of the 2002 Lullwater plan and write it to the GeoPackage.

Each patch is one connected zone of a single Map 7 habitat class (plus lakes/ponds from OSM).
Attributes come from the downloaded data: slope from the 3DEP DEM, dominant soil from SSURGO,
distances to OSM trails and NHD streams, RUSLE soil erodibility (K, SSURGO) and slope
(LS, DEM, fixed unit-plot length), and canopy cover from the 2019 lidar (if
scripts/build_canopy_height.py has been run). Invasive cover = percent of area inside the invasive
zones of Map 8 (2002), an extent proxy (Jack, 2026-11-16); 0 for open water.

Also writes check files to data/processed/: map7_zones_check.png (original map beside the
traced zones) and map7_trace_diagnostics.json.

Run: python scripts/build_patches.py [--force]
"""

import json
import sys

import geopandas as gpd
import numpy as np
import rasterio

from lullwater.canopy import canopy_cover_pct
from lullwater.db import GPKG_PATH, PROJECT_CRS, PROJECT_ROOT, empty_patches, geometry_area_m2, save_patches, validate_patches
from lullwater.download import load_boundary
from lullwater.invasives_map import share_in_zones, trace_map8
from lullwater.patch_attributes import (area_weighted_k, dominant_category, fill_missing_k, load_soil_polygons,
                                        load_streams,
                                        load_trails, mapunit_k_factors, mean_ls_factor, mean_slope_percent,
                                        min_distance_m)
from lullwater.zones import MAP7_LEGEND, MAP7_PATH, OPEN_WATER, build_zones

PROCESSED = PROJECT_ROOT / "data" / "processed"
DATA_SOURCE = ("Zones: Lullwater Comprehensive Management Plan (2002) Map 7, traced automatically; lakes from OSM. "
               "Canopy cover: USGS 3DEP lidar, April 2019 (leaf-on), share of 1 m cells with returns >= 10 m. "
               "Invasive cover: share of area inside invasive zones on Map 8 (2002), an extent proxy.")
CANOPY_HEIGHT_PATH = PROJECT_ROOT / "data" / "processed" / "canopy_height_2019.tif"


def check_image(labels: np.ndarray, path) -> None:
    """Save the original Map 7 beside the traced zones (zone edges in black) for visual checking."""
    colours = {OPEN_WATER[0]: (30, 90, 220)}
    vivid = {"turf": (235, 235, 200), "turf_mature_hardwood": (0, 120, 60), "oak_hardwood": (60, 180, 0),
             "oak_beech_hardwood": (170, 220, 60), "mixed_forest": (240, 220, 0),
             "floodplain_forest": (120, 200, 255), "disturbed": (160, 90, 40), "wetland": (0, 200, 200),
             "oldfield": (90, 60, 0)}
    for code, (num, _) in MAP7_LEGEND.items():
        colours[num] = vivid[code]
    with rasterio.open(MAP7_PATH) as src:
        image = src.read().transpose(1, 2, 0)
    traced = (image * 0.35 + 165).astype(np.uint8)
    for num, colour in colours.items():
        traced[labels == num] = colour
    edge = np.zeros(labels.shape, bool)
    edge[:-1] |= labels[:-1] != labels[1:]
    edge[:, :-1] |= labels[:, :-1] != labels[:, 1:]
    traced[edge & (labels > 0)] = (0, 0, 0)
    both = np.concatenate([image, traced], axis=1)
    with rasterio.open(path, "w", driver="PNG", width=both.shape[1], height=both.shape[0],
                       count=3, dtype="uint8") as dst:
        dst.write(both.transpose(2, 0, 1))


def map8_check_image(mask: np.ndarray, path) -> None:
    """Save Map 8 with the detected invasive zones shaded red, for visual checking."""
    from lullwater.invasives_map import MAP8_PATH
    with rasterio.open(MAP8_PATH) as src:
        image = src.read().transpose(1, 2, 0)
    shaded = image.copy()
    shaded[mask] = (image[mask] * 0.35 + np.array([230, 40, 40]) * 0.65).astype(np.uint8)
    both = np.concatenate([image, shaded], axis=1)
    with rasterio.open(path, "w", driver="PNG", width=both.shape[1], height=both.shape[0],
                       count=3, dtype="uint8") as dst:
        dst.write(both.transpose(2, 0, 1))


def canopy_from_lidar(zones: gpd.GeoDataFrame) -> list[float]:
    """Canopy cover (%) from the 2019 lidar canopy height raster, or blank if it hasn't been built."""
    if not CANOPY_HEIGHT_PATH.exists():
        print("  canopy_height_2019.tif not found; canopy_cover_pct left blank "
              "(run scripts/build_canopy_height.py first)")
        return [np.nan] * len(zones)
    with rasterio.open(CANOPY_HEIGHT_PATH) as src:
        return canopy_cover_pct(zones, src.read(1), src.transform, src.crs)


def main():
    if "--force" not in sys.argv and len(gpd.read_file(GPKG_PATH, layer="patches")) > 0:
        sys.exit(f"{GPKG_PATH} already has patches. Re-run with --force to rebuild them.")

    boundary = load_boundary()
    preserve = boundary.to_crs(PROJECT_CRS).union_all()
    zones, diagnostics, labels, _ = build_zones(boundary)

    # Number patches north to south, then west to east.
    centroids = zones.geometry.centroid
    zones = zones.iloc[np.lexsort((centroids.x.round(-2), -centroids.y.round(-2)))].reset_index(drop=True)

    soils = load_soil_polygons()
    k_by_mukey = mapunit_k_factors()
    k_values, k_filled = fill_missing_k(zones, area_weighted_k(zones, soils, k_by_mukey), soils, k_by_mukey)
    map8_mask, map8_transform, map8_diag = trace_map8(boundary)
    invasive = share_in_zones(zones, map8_mask, map8_transform)
    water = (zones["habitat_type"] == "open_water").to_numpy()
    invasive = [0.0 if w else v for v, w in zip(invasive, water)]
    diagnostics["map8"] = map8_diag
    notes = []
    for share, filled in zip(zones["unmapped_share"], k_filled):
        parts = []
        if share >= 0.01:
            parts.append(f"{share:.0%} of area unshaded on Map 7; class filled from neighbouring zones.")
        if filled:
            parts.append("No SSURGO K (mapped as Water); K borrowed from the nearest soil unit with a K value.")
        notes.append(" ".join(parts) or None)
    patches = empty_patches()
    patches = gpd.GeoDataFrame({
        "patch_id": [f"P{i + 1:02d}" for i in range(len(zones))],
        "habitat_type": zones["habitat_type"],
        "area_m2": geometry_area_m2(zones),
        "slope_mean": mean_slope_percent(zones),
        "soil_type": dominant_category(zones, soils, "muname"),
        "invasive_cover_pct": invasive,
        "canopy_cover_pct": canopy_from_lidar(zones),
        "dist_to_trail_m": min_distance_m(zones, load_trails(preserve)),
        "dist_to_stream_m": min_distance_m(zones, load_streams()),
        "k_factor": k_values,
        "ls_factor": mean_ls_factor(zones),
        "data_source": DATA_SOURCE,
        "verified_in_field": False,
        "notes": notes,
    }, geometry=zones.geometry.values, crs=PROJECT_CRS)[list(patches.columns)]

    problems = validate_patches(patches)
    if problems:
        sys.exit("Patches failed validation:\n  - " + "\n  - ".join(problems))
    save_patches(patches)

    PROCESSED.mkdir(parents=True, exist_ok=True)
    check_image(labels, PROCESSED / "map7_zones_check.png")
    map8_check_image(map8_mask, PROCESSED / "map8_invasives_check.png")
    (PROCESSED / "map7_trace_diagnostics.json").write_text(json.dumps(diagnostics, indent=2) + "\n")

    print(f"Saved {len(patches)} patches to {GPKG_PATH}")
    print(f"  boundary fit: median {diagnostics['boundary_fit_median_m']} m, "
          f"85th percentile {diagnostics['boundary_fit_p85_m']} m; pixel {diagnostics['pixel_size_m']} m")
    print(f"  total area {patches.area_m2.sum() / 4046.8564:.1f} acres")
    print(f"  check image: {PROCESSED / 'map7_zones_check.png'}")
    print(f"  Map 8 fit: median {map8_diag['boundary_fit_median_m']} m; invasive_cover_pct = share of area in Map 8 zones "
          "(2002 extent proxy; pale kudzu / multiple-invasive hatching mostly not detected)")


if __name__ == "__main__":
    main()
