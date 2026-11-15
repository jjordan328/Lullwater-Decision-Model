"""Build management-unit zones from the 2002 Lullwater plan's Map 7 (Vegetation Plan).

Steps: georeference the scanned map by fitting its boundary line to the preserve boundary,
classify pixels by legend colour, clean up lines and specks, add lakes and ponds from
OpenStreetMap, and turn each connected zone into a polygon.
"""

import json

import geopandas as gpd
import numpy as np
import rasterio
from affine import Affine
from rasterio.features import rasterize, shapes
from shapely.geometry import Polygon, shape

from lullwater.db import PROJECT_CRS, PROJECT_ROOT, US_SURVEY_FOOT_M
from lullwater.georef import icp_georeference
from lullwater.trace import UNKNOWN, classify_by_colour, fill_unknown, remove_specks, remove_thin

MAP7_PATH = PROJECT_ROOT / "data" / "raw" / "emory" / "map7_vegetation_plan.jpg"
OSM_PATH = PROJECT_ROOT / "data" / "raw" / "osm" / "osm_trails_water.json"

# Map 7 legend: habitat code -> (label number, RGB colour sampled from the legend swatch).
MAP7_LEGEND = {
    "turf": (2, (221, 238, 224)),
    "turf_mature_hardwood": (3, (109, 188, 111)),
    "oak_hardwood": (4, (124, 193, 61)),
    "oak_beech_hardwood": (5, (155, 201, 73)),
    "mixed_forest": (6, (206, 220, 99)),
    "floodplain_forest": (7, (191, 224, 164)),
    "disturbed": (8, (186, 158, 119)),
    "wetland": (9, (182, 224, 217)),
    "oldfield": (10, (126, 114, 6)),
}
PAPER = (99, (245, 250, 246))  # unshaded paper: Candler Lake and pale lawn
OPEN_WATER = (1, None)

# Tuning settings for tracing (delegated to Claude by Jack, 2026-11-15; see docs/decisions.md).
COLOUR_TOLERANCE = 30      # max RGB distance from a legend colour; further = line/text, filled from neighbours
THIN_RADIUS_PX = 1         # remove drawn lines up to ~3 px (~6 m) wide; 2 also erased the creek-side floodplain band
MIN_ZONE_M2 = 1000         # zones smaller than this (~0.25 acre) merge into a neighbour


def boundary_line_pixels(image: np.ndarray) -> np.ndarray:
    """(col, row) of the map's dark-brown dash-dot preserve boundary line, ignoring the legend area."""
    r, g, b = image[..., 0].astype(int), image[..., 1].astype(int), image[..., 2].astype(int)
    brown = (r - g >= 18) & (g - b >= 15) & (r < 170) & (r > 60)
    brown[:120] = False  # legend
    rows, cols = np.nonzero(brown)
    return np.column_stack([cols, rows]).astype(float)


def osm_water(boundary) -> gpd.GeoDataFrame:
    """Lakes and ponds from OpenStreetMap that lie inside the preserve."""
    elements = json.loads(OSM_PATH.read_text())["elements"]
    polygons, names = [], []
    for e in elements:
        if e["type"] == "way" and e["tags"].get("natural") == "water" and e["tags"].get("water") in ("lake", "pond"):
            polygons.append(Polygon([(p["lon"], p["lat"]) for p in e["geometry"]]))
            names.append(e["tags"].get("name"))
    water = gpd.GeoDataFrame({"name": names}, geometry=polygons, crs="EPSG:4326").to_crs(PROJECT_CRS)
    return water[water.intersects(boundary)]


def build_zones(boundary: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, dict, np.ndarray, Affine]:
    """Return Map 7 zones (column habitat_type) clipped to the boundary, fit diagnostics, and the label raster + transform."""
    with rasterio.open(MAP7_PATH) as src:
        image = src.read().transpose(1, 2, 0)
    preserve = boundary.to_crs(PROJECT_CRS).union_all()

    matrix, residuals = icp_georeference(boundary_line_pixels(image), preserve, spacing=10)
    # matrix maps pixel-centre indices; raster transforms use pixel corners, hence the half-pixel shift.
    transform = Affine(*matrix[0], *matrix[1]) * Affine.translation(-0.5, -0.5)
    pixel_m = np.sqrt(abs(np.linalg.det(matrix[:2, :2]))) * US_SURVEY_FOOT_M
    residuals_m = residuals * US_SURVEY_FOOT_M

    region = rasterize([(preserve, 1)], out_shape=image.shape[:2], transform=transform).astype(bool)
    palette = {num: colour for num, colour in MAP7_LEGEND.values()}
    palette[PAPER[0]] = PAPER[1]
    labels = classify_by_colour(image, palette, COLOUR_TOLERANCE)
    unknown_share = float(((labels == UNKNOWN) & region).sum() / region.sum())

    # Unshaded paper inside the preserve is the lake, buildings, roads, or ground outside Map 7's own
    # drawn boundary. None of it has a habitat class on the map, so it is filled from neighbouring zones.
    # (Contour lines and text are filled too, but those sit inside coloured zones and are low-risk.)
    water = osm_water(preserve)
    water_mask = rasterize([(g, 1) for g in water.geometry], out_shape=image.shape[:2],
                           transform=transform).astype(bool) if len(water) else np.zeros(region.shape, bool)
    paper = region & (labels == PAPER[0]) & ~water_mask  # pixels with no habitat class on Map 7
    labels[labels == PAPER[0]] = UNKNOWN
    labels = remove_thin(labels, THIN_RADIUS_PX)
    labels = fill_unknown(labels, region)

    # Lakes and ponds come from OSM outlines, which match Map 7's lake shape.
    labels[water_mask & region] = OPEN_WATER[0]

    min_pixels = int(np.ceil(MIN_ZONE_M2 / pixel_m ** 2))
    labels = remove_specks(labels, region, min_pixels)

    code_for = {num: code for code, (num, _) in MAP7_LEGEND.items()}
    code_for[OPEN_WATER[0]] = "open_water"
    records = [(code_for[int(value)], shape(geom)) for geom, value in
               shapes(labels, mask=region & (labels != UNKNOWN), transform=transform, connectivity=8)]
    zones = gpd.GeoDataFrame({"habitat_type": [r[0] for r in records]},
                             geometry=[r[1] for r in records], crs=PROJECT_CRS)
    zones["geometry"] = zones.geometry.buffer(0).intersection(preserve)
    zones = zones[~zones.geometry.is_empty].reset_index(drop=True)

    # Share of each zone that was blank paper on Map 7 (class guessed from neighbours, so less certain).
    zone_index = rasterize([(g, i + 1) for i, g in enumerate(zones.geometry)], out_shape=image.shape[:2],
                           transform=transform, dtype="int32")
    zones["unmapped_share"] = [float(paper[zone_index == i + 1].mean()) if (zone_index == i + 1).any() else 0.0
                               for i in range(len(zones))]

    diagnostics = {
        "pixel_size_m": round(float(pixel_m), 2),
        "rotation_deg": round(float(np.degrees(np.arctan2(matrix[1, 0], matrix[0, 0]))), 2),
        "boundary_fit_median_m": round(float(np.median(residuals_m)), 1),
        "boundary_fit_p85_m": round(float(np.quantile(residuals_m, 0.85)), 1),
        "line_or_text_pixels_share": round(unknown_share, 3),
        "unmapped_paper_share": round(float(paper.sum() / region.sum()), 3),
        "zone_count": len(zones),
    }
    return zones, diagnostics, labels, transform
