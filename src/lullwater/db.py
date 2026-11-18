"""Load, save, and schema-check the patches layer of the Lullwater GeoPackage."""

from pathlib import Path

import geopandas as gpd
import pandas as pd

def find_project_root() -> Path:
    """The folder holding data/: next to the source tree, or else the working directory (for installed copies)."""
    here = Path(__file__).resolve().parents[2]
    return here if (here / "data").is_dir() else Path.cwd()


PROJECT_ROOT = find_project_root()
GPKG_PATH = PROJECT_ROOT / "data" / "processed" / "lullwater.gpkg"
HABITAT_TYPES_PATH = PROJECT_ROOT / "data" / "habitat_types.csv"
PATCHES_LAYER = "patches"

# NAD83 / Georgia West (US survey feet). Chosen by Jack, 2026-10-29 (see docs/decisions.md).
PROJECT_CRS = "EPSG:2240"

# The CRS measures in US survey feet, but patch attributes are stored in metres
# (area_m2, dist_*_m). Use these to convert geometry measurements.
US_SURVEY_FOOT_M = 1200 / 3937  # metres per US survey foot (exact definition)
SQ_FT_TO_M2 = US_SURVEY_FOOT_M**2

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
    "k_factor": "float64",
    "ls_factor": "float64",
    "data_source": "object",
    "verified_in_field": "bool",
    "notes": "object",
}

# Columns that must have a value in every row (the rest may be blank until data arrive).
REQUIRED_NON_NULL = ["patch_id", "habitat_type", "data_source", "verified_in_field"]

PERCENT_COLUMNS = ["invasive_cover_pct", "canopy_cover_pct"]
NON_NEGATIVE_COLUMNS = ["area_m2", "slope_mean", "dist_to_trail_m", "dist_to_stream_m", "k_factor", "ls_factor"]


def load_habitat_types(path: Path = HABITAT_TYPES_PATH) -> set[str]:
    """Return the allowed habitat_type codes from data/habitat_types.csv (edit that file to add or change types)."""
    return set(pd.read_csv(path, dtype="string")["habitat_type"].dropna().str.strip())


def geometry_area_m2(patches: gpd.GeoDataFrame) -> pd.Series:
    """Area of each patch geometry in square metres (converted from the CRS's square feet)."""
    return patches.geometry.area * SQ_FT_TO_M2


def feet_to_m(feet):
    """Convert a length in US survey feet (the CRS unit) to metres."""
    return feet * US_SURVEY_FOOT_M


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


def validate_patches(patches: gpd.GeoDataFrame, habitat_types: set[str] | None = None) -> list[str]:
    """Check a patches layer against the schema; return a list of problems (empty = valid)."""
    if habitat_types is None:
        habitat_types = load_habitat_types()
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

    unknown = sorted(set(patches["habitat_type"].dropna()) - habitat_types)
    if unknown:
        problems.append(f"habitat_type values not in data/habitat_types.csv: {unknown}")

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
