"""Sanity tests for the patches schema and GeoPackage round trip.

The test patches below are made-up shapes for checking code only, not data about Lullwater.
"""

import geopandas as gpd
import pytest
from shapely.geometry import Polygon

from lullwater.db import (
    PATCH_SCHEMA,
    PROJECT_CRS,
    empty_patches,
    feet_to_m,
    geometry_area_m2,
    load_habitat_types,
    load_patches,
    save_patches,
    validate_patches,
)


def make_test_patches() -> gpd.GeoDataFrame:
    """Two valid fake patches (10 ft squares) for exercising the validator."""
    square = lambda x: Polygon([(x, 0), (x + 10, 0), (x + 10, 10), (x, 10)])
    return gpd.GeoDataFrame(
        {
            "patch_id": ["T1", "T2"],
            "habitat_type": ["mixed_forest", "wetland"],
            "area_m2": [9.29, 9.29],
            "slope_mean": [1.0, 2.0],
            "soil_type": ["test_soil", None],
            "invasive_cover_pct": [10.0, None],
            "canopy_cover_pct": [50.0, 80.0],
            "dist_to_trail_m": [5.0, 15.0],
            "dist_to_stream_m": [20.0, 0.0],
            "k_factor": [0.28, None],
            "ls_factor": [1.2, 0.8],
            "data_source": ["unit_test", "unit_test"],
            "verified_in_field": [False, True],
            "notes": [None, None],
        },
        geometry=[square(0), square(20)],
        crs=PROJECT_CRS,
    )


def test_crs_is_georgia_west_feet():
    crs = gpd.GeoSeries([], crs=PROJECT_CRS).crs
    assert "Georgia West" in crs.name
    assert crs.axis_info[0].unit_name == "US survey foot"


def test_unit_conversions():
    # 1 US survey foot = 1200/3937 m by definition (about 0.3048006 m).
    assert feet_to_m(3937) == pytest.approx(1200)
    # A 10 ft x 10 ft square is about 9.290 m2.
    assert geometry_area_m2(make_test_patches()).iloc[0] == pytest.approx(9.2903, rel=1e-4)


def test_habitat_types_file_has_map7_classes():
    # Map 7 (2002 Vegetation Plan) classes plus open water.
    assert load_habitat_types() == {
        "turf",
        "turf_mature_hardwood",
        "oak_hardwood",
        "oak_beech_hardwood",
        "mixed_forest",
        "floodplain_forest",
        "disturbed",
        "wetland",
        "oldfield",
        "open_water",
    }


def test_empty_patches_has_schema_and_passes():
    patches = empty_patches()
    assert list(patches.columns[:-1]) == list(PATCH_SCHEMA)
    assert validate_patches(patches) == []


def test_valid_patches_pass():
    assert validate_patches(make_test_patches()) == []


def test_round_trip_through_gpkg(tmp_path):
    path = tmp_path / "test.gpkg"
    save_patches(make_test_patches(), path)
    loaded = load_patches(path)
    assert validate_patches(loaded) == []
    assert loaded["patch_id"].tolist() == ["T1", "T2"]
    assert loaded["verified_in_field"].tolist() == [False, True]


def test_empty_round_trip_through_gpkg(tmp_path):
    path = tmp_path / "empty.gpkg"
    save_patches(empty_patches(), path)
    assert validate_patches(load_patches(path)) == []


def test_missing_column_is_caught():
    patches = make_test_patches().drop(columns=["soil_type"])
    assert any("missing columns" in p for p in validate_patches(patches))


def test_wrong_crs_is_caught():
    patches = make_test_patches().set_crs("EPSG:4326", allow_override=True)
    assert any("CRS" in p for p in validate_patches(patches))


def test_duplicate_patch_id_is_caught():
    patches = make_test_patches()
    patches.loc[1, "patch_id"] = "T1"
    assert any("duplicate patch_id" in p for p in validate_patches(patches))


def test_unknown_habitat_type_is_caught():
    patches = make_test_patches()
    patches.loc[0, "habitat_type"] = "prairie"
    assert any("habitat_type" in p for p in validate_patches(patches))


def test_added_habitat_type_is_accepted():
    # Adding a row to habitat_types.csv (simulated here) makes the new type valid.
    patches = make_test_patches()
    patches.loc[0, "habitat_type"] = "pine_stand"
    assert validate_patches(patches, habitat_types=load_habitat_types() | {"pine_stand"}) == []


def test_percent_out_of_range_is_caught():
    patches = make_test_patches()
    patches.loc[0, "invasive_cover_pct"] = 120.0
    assert any("invasive_cover_pct" in p for p in validate_patches(patches))


def test_negative_distance_is_caught():
    patches = make_test_patches()
    patches.loc[0, "dist_to_trail_m"] = -1.0
    assert any("dist_to_trail_m" in p for p in validate_patches(patches))


def test_blank_required_field_is_caught():
    patches = make_test_patches()
    patches.loc[0, "data_source"] = None
    assert any("data_source" in p for p in validate_patches(patches))


def test_invalid_geometry_is_caught():
    patches = make_test_patches()
    bowtie = Polygon([(0, 0), (10, 10), (10, 0), (0, 10)])  # self-intersecting
    patches.loc[0, "geometry"] = bowtie
    assert any("invalid geometry" in p for p in validate_patches(patches))
