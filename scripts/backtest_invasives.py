"""Back-test the Map 8 invasive starting data against iNaturalist sightings (2008-2026).

Questions: (1) Do invasive-plant sightings fall inside Map 8 invasive zones more often than other plant
sightings do (which control for where observers walk)? (2) Are invasives seen in patches Map 8 shows as
uninvaded (the model keeps those at 0% forever)? (3) Are sightings in patches with more mapped cover?

Run: python scripts/backtest_invasives.py
"""

import json
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from lullwater.db import PROJECT_CRS, PROJECT_ROOT
from lullwater.invasives_map import trace_map8
from lullwater.simulate import load_landscape

INAT = PROJECT_ROOT / "data" / "raw" / "inaturalist" / "inat_observations.jsonl"
# Genera / species shown on Map 8's legend (privet, English ivy, Japanese honeysuckle, mimosa, eleagnus, kudzu).
MAP8_TAXA = ("Ligustrum", "Hedera", "Lonicera japonica", "Albizia", "Elaeagnus", "Pueraria")
MAX_ACCURACY_M = 50


def load_sightings() -> gpd.GeoDataFrame:
    """iNaturalist plant records with usable, unobscured locations, in the project CRS."""
    rows = []
    for line in INAT.open():
        r = json.loads(line)
        taxon = r.get("taxon") or {}
        if taxon.get("iconic_taxon_name") != "Plantae" or r.get("obscured") or not r.get("location"):
            continue
        acc = r.get("positional_accuracy")
        if acc is not None and acc > MAX_ACCURACY_M:
            continue
        lat, lon = map(float, r["location"].split(","))
        name = taxon.get("name") or ""
        rows.append({"name": name, "date": r.get("observed_on"), "quality": r.get("quality_grade"),
                     "map8_taxon": name.startswith(MAP8_TAXA), "geometry": Point(lon, lat)})
    return gpd.GeoDataFrame(rows, crs="EPSG:4326").to_crs(PROJECT_CRS)


def main():
    """Print the back-test tables."""
    warnings.simplefilter("ignore")
    land = load_landscape()
    patches = land.patches.to_crs(PROJECT_CRS)
    boundary = gpd.GeoDataFrame(geometry=[patches.union_all()], crs=PROJECT_CRS)
    mask, transform, _ = trace_map8(gpd.read_file(PROJECT_ROOT / "data/raw/osm/lullwater_boundary.geojson"))
    pts = load_sightings()
    pts = pts[pts.within(boundary.geometry.iloc[0])].copy()
    inv = ~transform
    cols, rows = zip(*[inv * (p.x, p.y) for p in pts.geometry])
    r, c = np.floor(rows).astype(int), np.floor(cols).astype(int)
    ok = (r >= 0) & (r < mask.shape[0]) & (c >= 0) & (c < mask.shape[1])
    pts["in_zone"] = False
    pts.loc[ok, "in_zone"] = mask[r[ok], c[ok]]
    pts = gpd.sjoin(pts, patches[["patch_id", "habitat_type", "invasive_cover_pct", "geometry"]], how="left",
                    predicate="within")
    pts["year"] = pd.to_datetime(pts["date"], errors="coerce").dt.year

    zone_area = (patches.area * patches["invasive_cover_pct"] / 100)[land.land].sum() / patches.area[land.land].sum()
    print(f"Plant sightings inside the preserve (accuracy <= {MAX_ACCURACY_M} m): {len(pts)}; "
          f"Map 8 taxa: {pts.map8_taxon.sum()}; years {int(pts.year.min())}-{int(pts.year.max())}")
    print(f"Map 8 zones cover {100 * zone_area:.1f}% of land area")
    share = pts.groupby("map8_taxon")["in_zone"].agg(["mean", "sum", "count"])
    print("\nShare of sightings inside Map 8 zones:")
    print(share.rename(index={True: "Map 8 invasive taxa", False: "all other plants"}).round(3).to_string())
    a, b = share.loc[True, "sum"], share.loc[True, "count"] - share.loc[True, "sum"]
    c2, d = share.loc[False, "sum"], share.loc[False, "count"] - share.loc[False, "sum"]
    odds = (a / b) / (c2 / d)
    se = np.sqrt(1 / a + 1 / b + 1 / c2 + 1 / d)
    print(f"Odds ratio (invasive vs other plants, inside vs outside zones): {odds:.2f} "
          f"(95% CI {np.exp(np.log(odds) - 1.96 * se):.2f}-{np.exp(np.log(odds) + 1.96 * se):.2f})")
    for label, sub in (("2008-2016", pts[pts.year <= 2016]), ("2017-2026", pts[pts.year >= 2017])):
        s = sub.groupby("map8_taxon")["in_zone"].mean()
        print(f"  {label}: invasive {s.get(True, np.nan):.2f} vs other {s.get(False, np.nan):.2f} inside zones "
              f"(n invasive = {int(sub.map8_taxon.sum())})")

    per = pts.groupby("patch_id").agg(invasive=("map8_taxon", "sum"), all_plants=("map8_taxon", "size"))
    per = patches.set_index("patch_id")[["habitat_type", "invasive_cover_pct"]].join(per).fillna(
        {"invasive": 0, "all_plants": 0})
    per["invasive_share"] = per["invasive"] / per["all_plants"].replace(0, np.nan)
    print("\nPer patch (sorted by mapped cover):")
    print(per.sort_values("invasive_cover_pct").round(2).to_string())
    zero = per[(per.invasive_cover_pct == 0) & (per.habitat_type != "open_water")]
    print(f"\nPatches mapped at 0%: {len(zero)}; invasive sightings in them: {int(zero.invasive.sum())} "
          f"of {int(zero.all_plants.sum())} plant sightings")
    used = per[per.all_plants >= 10]
    rho = used["invasive_cover_pct"].rank().corr(used["invasive_share"].rank())
    print(f"Spearman correlation, mapped cover vs share of sightings that are invasive "
          f"(patches with >= 10 sightings, n = {len(used)}): {rho:.2f}")
    by_taxon = pts[pts.map8_taxon].groupby(pts.name.str.split().str[0])["in_zone"].agg(["mean", "count"])
    print("\nBy genus:"); print(by_taxon.round(2).to_string())


if __name__ == "__main__":
    main()
