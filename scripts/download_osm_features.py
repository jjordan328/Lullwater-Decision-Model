"""Download trails, footpaths, streams, and water bodies near the preserve from OpenStreetMap (Overpass API).

Saves the raw Overpass JSON. Converting it to GeoPackage layers is a processing step.

Run: python scripts/download_osm_features.py
"""

from lullwater.download import RAW_DIR, aoi_bbox, fetch, record_download

URL = "https://overpass-api.de/api/interpreter"
DEST = RAW_DIR / "osm" / "osm_trails_water.json"


def main():
    minx, miny, maxx, maxy = aoi_bbox()
    bbox = f"{miny:.6f},{minx:.6f},{maxy:.6f},{maxx:.6f}"  # Overpass order: south,west,north,east
    query = f"""[out:json][timeout:120];
(
  way["highway"~"^(path|footway|track|bridleway|steps|cycleway)$"]({bbox});
  way["waterway"]({bbox});
  way["natural"="water"]({bbox});
  relation["natural"="water"]({bbox});
);
out geom tags;"""
    fetch(URL, DEST, data=f"data={query}".encode())
    record_download(DEST, "OpenStreetMap via Overpass API (ODbL)", URL, notes=f"bbox={bbox}; query: {query!r}")
    print(f"Saved {DEST}")


if __name__ == "__main__":
    main()
