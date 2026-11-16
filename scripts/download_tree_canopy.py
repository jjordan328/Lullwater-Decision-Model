"""Download the USFS/NLCD Tree Canopy Cover time series (2011-2021, v2021-4) for the preserve area (MRLC WCS).

Annual 30 m rasters of percent tree canopy cover, produced with one consistent method across years,
in native CONUS Albers (EPSG:5070). Values 0-100 are percent canopy; 254 and 255 mean background/no data.

Run: python scripts/download_tree_canopy.py [--first 2011] [--last 2021]
"""

import argparse

import rasterio

from lullwater.download import RAW_DIR, aoi_bbox, fetch, record_download

URL = "https://www.mrlc.gov/geoserver/mrlc_download/wcs"
OUT_DIR = RAW_DIR / "tree_canopy"
TCC_CRS = "EPSG:5070"
VERSION = "v2021-4"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--first", type=int, default=2011)
    parser.add_argument("--last", type=int, default=2021)
    args = parser.parse_args()

    minx, miny, maxx, maxy = aoi_bbox(TCC_CRS)
    for year in range(args.first, args.last + 1):
        coverage = f"mrlc_download__nlcd_tcc_conus_{year}_{VERSION}"
        dest = OUT_DIR / f"tcc_{year}.tif"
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
        record_download(dest, "USDA Forest Service / MRLC NLCD Tree Canopy Cover (public domain)", f"{URL}?{query}",
                        notes=f"Coverage {coverage}; native EPSG:5070, 30 m, {size} px. 254/255 = background/no data.")
        print(f"Saved {dest} ({size} px)")


if __name__ == "__main__":
    main()
