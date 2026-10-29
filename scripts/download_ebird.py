"""Download eBird hotspots, all-time species lists, and recent observations near the preserve.

Needs a free eBird API key in the EBIRD_API_KEY environment variable
(request one at https://ebird.org/api/keygen). The eBird API only returns the last
30 days of individual observations; the full history comes from the eBird Basic
Dataset, which has to be requested separately at https://ebird.org/data/download.

Run: EBIRD_API_KEY=yourkey python scripts/download_ebird.py
"""

import json
import os
import time

import geopandas as gpd

from lullwater.db import PROJECT_CRS
from lullwater.download import RAW_DIR, aoi_bbox, buffered_extent, fetch, load_boundary, record_download

BASE_URL = "https://api.ebird.org/v2"
OUT_DIR = RAW_DIR / "ebird"
SOURCE = "eBird API (Cornell Lab of Ornithology; eBird terms of use)"
SEARCH_RADIUS_KM = 3


def main():
    key = os.environ.get("EBIRD_API_KEY")
    if not key:
        raise SystemExit("Set EBIRD_API_KEY first (get a key at https://ebird.org/api/keygen).")
    headers = {"X-eBirdApiToken": key}

    minx, miny, maxx, maxy = aoi_bbox()
    center_lat, center_lng = (miny + maxy) / 2, (minx + maxx) / 2
    hotspots_dest = OUT_DIR / "ebird_hotspots_nearby.json"
    fetch(f"{BASE_URL}/ref/hotspot/geo", hotspots_dest, headers=headers,
          params={"lat": f"{center_lat:.5f}", "lng": f"{center_lng:.5f}", "dist": SEARCH_RADIUS_KM, "fmt": "json"})
    record_download(hotspots_dest, SOURCE, f"{BASE_URL}/ref/hotspot/geo",
                    notes=f"Hotspots within {SEARCH_RADIUS_KM} km of the preserve centre.")

    # Keep only hotspots that fall inside the buffered preserve extent.
    hotspots = json.loads(hotspots_dest.read_text())
    extent = buffered_extent(load_boundary()).iloc[0]
    points = gpd.GeoSeries.from_xy([h["lng"] for h in hotspots], [h["lat"] for h in hotspots],
                                   crs="EPSG:4326").to_crs(PROJECT_CRS)
    inside = [h for h, point in zip(hotspots, points) if extent.contains(point)]
    print(f"{len(hotspots)} hotspots within {SEARCH_RADIUS_KM} km; {len(inside)} inside the preserve extent:")

    for h in inside:
        loc = h["locId"]
        print(f"  {loc}: {h['locName']}")
        downloads = [
            ("species", f"{BASE_URL}/product/spplist/{loc}", None, "all-time species codes"),
            ("recent", f"{BASE_URL}/data/obs/{loc}/recent", {"back": 30, "includeProvisional": "true"},
             "observations from the last 30 days"),
        ]
        for kind, url, params, description in downloads:
            dest = OUT_DIR / f"ebird_{loc}_{kind}.json"
            fetch(url, dest, headers=headers, params=params)
            record_download(dest, SOURCE, url, notes=f"{h['locName']}; {description}")
            time.sleep(1)


if __name__ == "__main__":
    main()
