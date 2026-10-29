"""Download NLCD land cover and impervious surface rasters for the preserve area (MRLC WCS).

Kept in NLCD's native Albers projection (30 m pixels): reprojecting categorical land
cover is left to processing so it is done deliberately.

Run: python scripts/download_nlcd.py [--year 2021]
"""

import argparse

from lullwater.download import RAW_DIR, aoi_bbox, fetch, record_download

URL = "https://www.mrlc.gov/geoserver/mrlc_download/wcs"
OUT_DIR = RAW_DIR / "nlcd"
PRODUCTS = ["Land_Cover", "Impervious"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2021, help="NLCD release year (2001-2021)")
    args = parser.parse_args()

    minx, miny, maxx, maxy = aoi_bbox()
    for product in PRODUCTS:
        coverage = f"mrlc_download__NLCD_{args.year}_{product}_L48"
        dest = OUT_DIR / f"nlcd_{args.year}_{product.lower()}.tif"
        params = [
            ("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"),
            ("coverageid", coverage),
            ("subset", f"Lat({miny:.6f},{maxy:.6f})"), ("subset", f"Long({minx:.6f},{maxx:.6f})"),
            ("subsettingCRS", "http://www.opengis.net/def/crs/EPSG/0/4326"),
            ("format", "image/geotiff"),
        ]
        query = "&".join(f"{k}={v}" for k, v in params)
        fetch(f"{URL}?{query}", dest)
        if dest.read_bytes()[:2] not in (b"II", b"MM"):
            raise SystemExit(f"{dest} is not a TIFF; the service returned an error:\n{dest.read_text()[:500]}")
        record_download(dest, "USGS/MRLC National Land Cover Database (public domain)", f"{URL}?{query}",
                        notes=f"Coverage {coverage}; native CRS (Albers, 30 m).")
        print(f"Saved {dest}")


if __name__ == "__main__":
    main()
