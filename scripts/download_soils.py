"""Download SSURGO soil map units and attributes for the preserve area (USDA NRCS Soil Data Access).

SSURGO is the same survey data that gSSURGO packages statewide; Soil Data Access lets us
query just our area instead of downloading the whole Georgia database.

Saves the raw JSON responses:
  soils_mapunits.json    map-unit polygons clipped to the download extent (WKT, WGS84)
  soils_muaggatt.json    map-unit aggregate attributes (drainage, hydrologic group, etc.)
  soils_components.json  components and their surface-horizon erodibility (K factor)

Run: python scripts/download_soils.py
"""

import json

from lullwater.download import RAW_DIR, aoi_wkt_wgs84, fetch, record_download

URL = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
OUT_DIR = RAW_DIR / "soils"


def run_query(sql: str, dest, notes: str) -> list:
    """Send one SQL query to Soil Data Access, save the raw response, and return its rows (header first)."""
    body = json.dumps({"format": "JSON+COLUMNNAME", "query": sql}).encode()
    fetch(URL, dest, data=body, headers={"Content-Type": "application/json"})
    response = json.loads(dest.read_text() or "{}")
    if "Table" not in response:
        raise SystemExit(f"Soil Data Access returned no table for {dest.name}: {dest.read_text()[:500]}")
    record_download(dest, "USDA NRCS SSURGO via Soil Data Access (public domain)", URL,
                    notes=f"{notes} SQL: {sql}")
    return response["Table"]


def main():
    wkt = aoi_wkt_wgs84()
    mapunits = run_query(
        f"~DeclareGeometry(@aoi)~ select @aoi = geometry::STPolyFromText('{wkt}', 4326) "
        "~DeclareIdGeomTable(@g)~ ~GetClippedMapunits(@aoi,polygon,geo,@g)~ "
        "select g.id as mukey, mu.musym, mu.muname, g.geom.STAsText() as wkt "
        "from @g g inner join mapunit mu on mu.mukey = g.id",
        OUT_DIR / "soils_mapunits.json", "Map-unit polygons clipped to the download extent.")
    mukeys = sorted({row[0] for row in mapunits[1:]})
    print(f"Saved soils_mapunits.json ({len(mapunits) - 1} polygons, {len(mukeys)} map units)")

    key_list = ",".join(f"'{k}'" for k in mukeys)
    run_query(f"select * from muaggatt where mukey in ({key_list})",
              OUT_DIR / "soils_muaggatt.json", "Map-unit aggregate attributes.")
    print("Saved soils_muaggatt.json")

    run_query(
        "select c.mukey, c.cokey, c.compname, c.comppct_r, c.majcompflag, c.slope_r, c.hydgrp, c.drainagecl, "
        "h.hzname, h.hzdept_r, h.hzdepb_r, h.kwfact, h.kffact, h.om_r "
        f"from component c left join chorizon h on h.cokey = c.cokey and h.hzdept_r = 0 "
        f"where c.mukey in ({key_list})",
        OUT_DIR / "soils_components.json", "Components with surface-horizon (top depth 0) K factor.")
    print("Saved soils_components.json")


if __name__ == "__main__":
    main()
