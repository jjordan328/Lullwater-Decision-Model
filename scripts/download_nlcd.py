"""Download NLCD land cover and impervious surface rasters for the preserve area (MRLC WCS).

The request is made in NLCD's native CRS (CONUS Albers, EPSG:5070) so the server returns
the original 30 m pixels without resampling. Reprojecting categorical land cover is left
to processing so it is done deliberately.

Note: the server labels 0 as "no data" in both files. For land cover that is correct
(0 is not a class), but for impervious surface 0 means 0% impervious, so processing
must not treat 0 as missing there.

Run: python scripts/download_nlcd.py [--year 2021]
"""

import argparse

import rasterio

from lullwater.download import RAW_DIR, aoi_bbox, fetch, record_download

URL = "https://www.mrlc.gov/geoserver/mrlc_download/wcs"
OUT_DIR = RAW_DIR / "nlcd"
NLCD_CRS = "EPSG:5070"
PRODUCTS = ["Land_Cover", "Impervious"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, default=2021, help="NLCD release year (2001-2021)")
    args = parser.parse_args()

    minx, miny, maxx, maxy = aoi_bbox(NLCD_CRS)
    for product in PRODUCTS:
        coverage = f"mrlc_download__NLCD_{args.year}_{product}_L48"
        dest = OUT_DIR / f"nlcd_{args.year}_{product.lower()}.tif"
        params = [
            ("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"),
            ("coverageid", coverage),
            ("subset", f"X({minx:.1f},{maxx:.1f})"), ("subset", f"Y({miny:.1f},{maxy:.1f})"),
            ("subsettingCRS", "http://www.opengis.net/def/crs/EPSG/0/5070"),
            ("format", "image/geotiff"),
        ]
        query = "&".join(f"{k}={v}" for k, v in params)
        fetch(f"{URL}?{query}", dest)
        if dest.read_bytes()[:2] not in (b"II", b"MM"):
            raise SystemExit(f"{dest} is not a TIFF; the service returned an error:\n{dest.read_text()[:500]}")

        with rasterio.open(dest) as raster:
            if raster.crs.to_epsg() != 5070 or raster.res != (30.0, 30.0):
                raise SystemExit(f"{dest}: expected native EPSG:5070 at 30 m, got {raster.crs} at {raster.res}")
            size = f"{raster.width}x{raster.height}"
        record_download(dest, "USGS/MRLC National Land Cover Database (public domain)", f"{URL}?{query}",
                        notes=f"Coverage {coverage}; native EPSG:5070, 30 m, {size} px; no resampling. "
                              "Server marks 0 as nodata (wrong for impervious, where 0 = 0%).")
        print(f"Saved {dest} ({size} px, native 30 m)")


if __name__ == "__main__":
    main()
