"""Download a ~1 m bare-earth elevation model (USGS 3DEP) for the preserve area as a GeoTIFF.

Uses the 3DEP dynamic elevation service, which serves the best available 3DEP DEM for
the area, reprojected to the project CRS (Georgia West, US survey feet). Elevation
values are in metres.

Run: python scripts/download_3dep_dem.py [--resolution-m 1]
"""

import argparse

from lullwater.db import PROJECT_CRS, US_SURVEY_FOOT_M
from lullwater.download import RAW_DIR, aoi_bbox, fetch, record_download

URL = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
DEST = RAW_DIR / "3dep" / "dem_3dep.tif"
MAX_PIXELS = 8000  # service limit per side


def image_size(bbox_ft: tuple, resolution_m: float) -> tuple[int, int]:
    """Number of pixels (width, height) needed to cover bbox_ft (in feet) at resolution_m metres per pixel."""
    minx, miny, maxx, maxy = bbox_ft
    pixel_ft = resolution_m / US_SURVEY_FOOT_M
    width, height = round((maxx - minx) / pixel_ft), round((maxy - miny) / pixel_ft)
    if max(width, height) > MAX_PIXELS:
        raise ValueError(f"{width}x{height} pixels exceeds the service limit of {MAX_PIXELS}; use a coarser resolution")
    return width, height


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resolution-m", type=float, default=1.0)
    args = parser.parse_args()

    bbox = aoi_bbox(PROJECT_CRS)
    width, height = image_size(bbox, args.resolution_m)
    epsg = PROJECT_CRS.split(":")[1]
    params = {
        "bbox": ",".join(f"{v:.2f}" for v in bbox),
        "bboxSR": epsg,
        "imageSR": epsg,
        "size": f"{width},{height}",
        "format": "tiff",
        "pixelType": "F32",
        "noDataInterpretation": "esriNoDataMatchAny",
        "interpolation": "RSP_BilinearInterpolation",
        "f": "image",
    }
    fetch(URL, DEST, params=params)
    if DEST.read_bytes()[:2] not in (b"II", b"MM"):
        raise SystemExit(f"{DEST} is not a TIFF; the service returned an error:\n{DEST.read_text()[:500]}")
    record_download(DEST, "USGS 3D Elevation Program (public domain)", URL,
                    notes=f"{width}x{height} px at {args.resolution_m} m; CRS {PROJECT_CRS}; elevation in metres; "
                          f"bilinear resampling by the service.")
    print(f"Saved {DEST} ({width}x{height} px, {args.resolution_m} m pixels)")


if __name__ == "__main__":
    main()
