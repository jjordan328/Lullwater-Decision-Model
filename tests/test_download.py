"""Sanity tests for the download helpers. No network access: these use a fake boundary."""

import json
import sys
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import box

from lullwater.db import PROJECT_CRS, US_SURVEY_FOOT_M
from lullwater.download import aoi_bbox, aoi_wkt_wgs84, buffered_extent, record_download, sha256

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from download_3dep_dem import image_size  # noqa: E402
from download_3dep_lidar import project_name  # noqa: E402


def fake_boundary() -> gpd.GeoDataFrame:
    """A 1000 ft x 1000 ft square in the project CRS (not the real preserve)."""
    return gpd.GeoDataFrame(geometry=[box(2250000, 1380000, 2251000, 1381000)], crs=PROJECT_CRS)


def test_buffer_grows_extent_by_buffer_distance():
    buffer_m = 100
    minx, miny, maxx, maxy = aoi_bbox(PROJECT_CRS, buffer_m=buffer_m, boundary=fake_boundary())
    buffer_ft = buffer_m / US_SURVEY_FOOT_M
    assert minx == pytest.approx(2250000 - buffer_ft)
    assert maxy == pytest.approx(1381000 + buffer_ft)


def test_zero_buffer_matches_boundary():
    assert aoi_bbox(PROJECT_CRS, buffer_m=0, boundary=fake_boundary()) == pytest.approx(
        (2250000, 1380000, 2251000, 1381000))


def test_buffered_extent_contains_boundary():
    boundary = fake_boundary()
    assert buffered_extent(boundary, 50).iloc[0].contains(boundary.geometry.iloc[0])


def test_wgs84_bbox_is_in_atlanta():
    minx, miny, maxx, maxy = aoi_bbox("EPSG:4326", boundary=fake_boundary())
    assert -85 < minx < maxx < -84
    assert 33 < miny < maxy < 34


def test_wkt_is_closed_polygon():
    wkt = aoi_wkt_wgs84(boundary=fake_boundary())
    coords = wkt.removeprefix("POLYGON((").removesuffix("))").split(",")
    assert len(coords) == 5 and coords[0] == coords[-1]


def test_dem_image_size_at_1m():
    # 1000 ft = 304.8 m, so about 305 one-metre pixels per side.
    assert image_size((0, 0, 1000, 1000), 1.0) == (305, 305)


def test_dem_image_size_rejects_too_large():
    with pytest.raises(ValueError):
        image_size((0, 0, 100000, 100000), 1.0)


def test_lidar_project_name():
    title = "USGS Lidar Point Cloud GA_Statewide_2018_B18_DRRA 1234"
    assert project_name(title) == "GA_Statewide_2018_B18_DRRA"


def test_record_download_writes_and_replaces_entry(tmp_path):
    f = tmp_path / "data.txt"
    f.write_text("hello")
    record_download(f, "test source", "https://example.org/a")
    f.write_text("hello again")
    record_download(f, "test source", "https://example.org/b")
    manifest = json.loads((tmp_path / "MANIFEST.json").read_text())
    assert len(manifest) == 1
    assert manifest[0]["url"] == "https://example.org/b"
    assert manifest[0]["sha256"] == sha256(f)
    assert manifest[0]["bytes"] == len("hello again")
