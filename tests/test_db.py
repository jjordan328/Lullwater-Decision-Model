"""Sanity tests for the patches schema and GeoPackage round trip.

The test patches below are made-up shapes for checking code only, not data about Lullwater.
"""

import geopandas as gpd
from shapely.geometry import Polygon

from lullwater.db import PATCH_SCHEMA, PROJECT_CRS, empty_patches, load_patches, save_patches, validate_patches


def make_test_patches() -> gpd.GeoDataFrame:
    """Two valid fake patches (10 m squares) for exercising the validator."""
    square = lambda x: Polygon([(x, 0), (x + 10, 0), (x + 10, 10), (x, 10)])
    return gpd.GeoDataFrame(
        {
            "patch_id": ["T1", "T2"],
            "habitat_type": ["test_habitat", "test_habitat"],
            "area_m2": [100.0, 100.0],
            "slope_mean": [1.0, 2.0],
            "soil_type": ["test_soil", None],
            "invasive_cover_pct": [10.0, None],
            "canopy_cover_pct": [50.0, 80.0],
            "dist_to_trail_m": [5.0, 15.0],
            "dist_to_stream_m": [20.0, 0.0],
            "data_source": ["unit_test", "unit_test"],
            "verified_in_field": [False, True],
            "notes": [None, None],
        },
        geometry=[square(0), square(20)],
        crs=PROJECT_CRS,
    )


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
