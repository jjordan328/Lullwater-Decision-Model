"""Download the Lullwater Preserve boundary polygon from OpenStreetMap (via Nominatim).

The OSM polygon (way 34803794, tagged leisure=park, operator=Emory University) is a
stand-in until Jack confirms an official boundary from Emory. Every other download
script uses this boundary to set its download extent.

Run: python scripts/download_boundary.py
"""

from lullwater.db import PROJECT_CRS, SQ_FT_TO_M2
from lullwater.download import BOUNDARY_PATH, fetch, load_boundary, record_download

OSM_WAY_ID = 34803794
URL = "https://nominatim.openstreetmap.org/lookup"


def main():
    params = {"osm_ids": f"W{OSM_WAY_ID}", "format": "geojson", "polygon_geojson": 1, "extratags": 1}
    fetch(URL, BOUNDARY_PATH, params=params)
    record_download(BOUNDARY_PATH, "OpenStreetMap via Nominatim (ODbL)", f"{URL}?osm_ids=W{OSM_WAY_ID}",
                    notes="Candidate preserve boundary; not an official Emory boundary.")

    boundary = load_boundary()
    if len(boundary) != 1 or boundary.geometry.iloc[0].geom_type not in ("Polygon", "MultiPolygon"):
        raise SystemExit(f"Unexpected boundary result in {BOUNDARY_PATH}; check the file.")
    area_m2 = boundary.to_crs(PROJECT_CRS).area.iloc[0] * SQ_FT_TO_M2
    print(f"Saved {BOUNDARY_PATH}")
    print(f"  name: {boundary['name'].iloc[0]}; area: {area_m2:,.0f} m2 ({area_m2 / 4046.8564:.1f} acres)")


if __name__ == "__main__":
    main()
