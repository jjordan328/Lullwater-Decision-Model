"""Load, save, and schema-check the patches layer of the Lullwater GeoPackage."""

from pathlib import Path

import geopandas as gpd
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
GPKG_PATH = PROJECT_ROOT / "data" / "processed" / "lullwater.gpkg"
PATCHES_LAYER = "patches"

# Projected CRS so areas and distances are in metres.
# NAD83 / UTM zone 16N covers Atlanta. (Open decision for Jack: confirm or change.)
PROJECT_CRS = "EPSG:26916"

# Patch attribute schema from PROJECT_SPEC.md, Phase 1: column name -> pandas dtype.
PATCH_SCHEMA = {
    "patch_id": "object",
    "habitat_type": "object",
    "area_m2": "float64",
    "slope_mean": "float64",
    "soil_type": "object",
    "invasive_cover_pct": "float64",
    "canopy_cover_pct": "float64",
    "dist_to_trail_m": "float64",
    "dist_to_stream_m": "float64",
    "data_source": "object",
    "verified_in_field": "bool",
    "notes": "object",
}

# Columns that must have a value in every row (the rest may be blank until data arrive).
REQUIRED_NON_NULL = ["patch_id", "habitat_type", "data_source", "verified_in_field"]

PERCENT_COLUMNS = ["invasive_cover_pct", "canopy_cover_pct"]
NON_NEGATIVE_COLUMNS = ["area_m2", "slope_mean", "dist_to_trail_m", "dist_to_stream_m"]


def empty_patches() -> gpd.GeoDataFrame:
    """Return an empty patches GeoDataFrame with the correct columns, dtypes, and CRS."""
    columns = {name: pd.Series(dtype=dtype) for name, dtype in PATCH_SCHEMA.items()}
    return gpd.GeoDataFrame(columns, geometry=gpd.GeoSeries([], crs=PROJECT_CRS), crs=PROJECT_CRS)


def save_patches(patches: gpd.GeoDataFrame, path: Path = GPKG_PATH) -> None:
    """Write the patches layer to the GeoPackage (replacing that layer only)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    patches.to_file(path, layer=PATCHES_LAYER, driver="GPKG", geometry_type="MultiPolygon")


def load_patches(path: Path = GPKG_PATH) -> gpd.GeoDataFrame:
    """Read the patches layer from the GeoPackage."""
    return gpd.read_file(path, layer=PATCHES_LAYER)


def validate_patches(patches: gpd.GeoDataFrame) -> list[str]:
    """Check a patches layer against the schema; return a list of problems (empty = valid)."""
    problems = []

    missing = [c for c in PATCH_SCHEMA if c not in patches.columns]
    extra = [c for c in patches.columns if c not in PATCH_SCHEMA and c != patches.geometry.name]
    if missing:
        problems.append(f"missing columns: {missing}")
    if extra:
        problems.append(f"unexpected columns: {extra}")

    if patches.crs is None:
        problems.append("layer has no CRS")
    elif patches.crs != gpd.GeoSeries([], crs=PROJECT_CRS).crs:
        problems.append(f"CRS is {patches.crs.to_string()}, expected {PROJECT_CRS}")

    if missing:
        return problems  # remaining checks need the columns to exist

    if patches.empty:
        return problems

    for col in REQUIRED_NON_NULL:
        n_null = int(patches[col].isna().sum())
        if n_null:
            problems.append(f"{col}: {n_null} blank value(s)")

    duplicates = patches["patch_id"][patches["patch_id"].duplicated()].unique().tolist()
    if duplicates:
        problems.append(f"duplicate patch_id values: {duplicates}")

    for col in PERCENT_COLUMNS:
        bad = patches[col].notna() & ~patches[col].between(0, 100)
        if bad.any():
            problems.append(f"{col}: {int(bad.sum())} value(s) outside 0-100")

    for col in NON_NEGATIVE_COLUMNS:
        bad = patches[col].notna() & (patches[col] < 0)
        if bad.any():
            problems.append(f"{col}: {int(bad.sum())} negative value(s)")

    if (patches["area_m2"] == 0).any():
        problems.append("area_m2: zero-area patch(es)")

    if not patches["verified_in_field"].isin([True, False]).all():
        problems.append("verified_in_field: values must be True or False")

    geom = patches.geometry
    if geom.isna().any() or geom.is_empty.any():
        problems.append("some patches have no geometry")
    elif not geom.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        problems.append("all geometries must be Polygon or MultiPolygon")
    elif not geom.is_valid.all():
        problems.append(f"{int((~geom.is_valid).sum())} invalid geometry(ies)")

    return problems
