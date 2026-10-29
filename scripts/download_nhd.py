"""Download streams, lake/pond outlines, and wide-river areas near the preserve (USGS NHDPlus High Resolution).

Run: python scripts/download_nhd.py
"""

from lullwater.download import RAW_DIR, aoi_bbox, fetch, record_download

BASE_URL = "https://hydro.nationalmap.gov/arcgis/rest/services/NHDPlus_HR/MapServer"
OUT_DIR = RAW_DIR / "nhd"
LAYERS = {3: "nhd_flowlines", 9: "nhd_waterbodies", 8: "nhd_areas"}  # layer id -> file name


def main():
    minx, miny, maxx, maxy = aoi_bbox()
    for layer_id, name in LAYERS.items():
        url = f"{BASE_URL}/{layer_id}/query"
        params = {
            "geometry": f"{minx},{miny},{maxx},{maxy}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "returnGeometry": "true",
            "outSR": 4326,
            "f": "geojson",
        }
        dest = OUT_DIR / f"{name}.geojson"
        fetch(url, dest, params=params)
        record_download(dest, "USGS NHDPlus High Resolution (public domain)", url, notes=f"layer {layer_id}")
        print(f"Saved {dest}")


if __name__ == "__main__":
    main()
