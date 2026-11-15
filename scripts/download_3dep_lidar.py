"""List (and optionally download) USGS 3DEP lidar point-cloud tiles covering the preserve.

By default this only writes a tile list, because the tiles total several hundred MB.
Point clouds are needed for canopy height; processing them needs extra tools (to be decided).

Run: python scripts/download_3dep_lidar.py                      # list tiles by project
     python scripts/download_3dep_lidar.py --download PROJECT    # download one project's tiles
"""

import argparse
import csv
import time
from collections import defaultdict

from lullwater.download import RAW_DIR, aoi_bbox, fetch, fetch_json, record_download

URL = "https://tnmaccess.nationalmap.gov/api/v1/products"
OUT_DIR = RAW_DIR / "3dep_lidar"
TILE_LIST = OUT_DIR / "lidar_tiles.csv"
PAUSE_S = 10  # seconds between tile downloads


def project_name(title: str) -> str:
    """Extract the project name, e.g. 'GA_Statewide_2018_B18_DRRA', from a TNM product title."""
    return title.split("Lidar Point Cloud ")[1].rsplit(" ", 1)[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", metavar="PROJECT", help="download all tiles for this project")
    args = parser.parse_args()

    minx, miny, maxx, maxy = aoi_bbox()
    params = {"datasets": "Lidar Point Cloud (LPC)", "bbox": f"{minx},{miny},{maxx},{maxy}",
              "max": 200, "outputFormat": "JSON"}
    items = fetch_json(URL, params=params)["items"]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(TILE_LIST, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["project", "title", "publication_date", "size_bytes", "download_url"])
        for item in items:
            writer.writerow([project_name(item["title"]), item["title"], item.get("publicationDate"),
                             item.get("sizeInBytes"), item["downloadURL"]])
    record_download(TILE_LIST, "USGS The National Map API", URL, notes="Tile index only; no point data.")

    by_project = defaultdict(list)
    for item in items:
        by_project[project_name(item["title"])].append(item)
    print(f"Saved {TILE_LIST}. Projects covering the preserve:")
    for name, tiles in sorted(by_project.items()):
        size_mb = sum(t.get("sizeInBytes") or 0 for t in tiles) / 1e6
        print(f"  {name}: {len(tiles)} tiles, {size_mb:,.0f} MB")

    if args.download:
        tiles = by_project.get(args.download)
        if not tiles:
            raise SystemExit(f"No project named {args.download}")
        project_dir = OUT_DIR / args.download
        for i, tile in enumerate(tiles, 1):
            dest = project_dir / tile["downloadURL"].rsplit("/", 1)[1]
            if dest.exists():
                print(f"  [{i}/{len(tiles)}] {dest.name} already downloaded")
                continue
            print(f"  [{i}/{len(tiles)}] downloading {dest.name}")
            fetch(tile["downloadURL"], dest, timeout=600, retries=5)
            record_download(dest, "USGS 3D Elevation Program lidar (public domain)", tile["downloadURL"])
            time.sleep(PAUSE_S)  # be polite: USGS rate-limits rapid downloads (HTTP 429)


if __name__ == "__main__":
    main()
