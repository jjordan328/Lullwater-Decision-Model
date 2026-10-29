"""Load and validate the parameter table (data/parameters.csv)."""

from pathlib import Path

import pandas as pd

from lullwater.db import PROJECT_ROOT, load_habitat_types

PARAMS_PATH = PROJECT_ROOT / "data" / "parameters.csv"
INTERVENTIONS_PATH = PROJECT_ROOT / "data" / "interventions.csv"

# Column order from PROJECT_SPEC.md, Phase 2.
PARAM_COLUMNS = [
    "param_id",
    "description",
    "intervention_id",
    "habitat_type",
    "unit",
    "low",
    "mid",
    "high",
    "source",
    "source_type",
    "verified_by",
    "date_added",
    "notes",
]

SOURCE_TYPES = {"literature", "staff", "faculty", "expert_guess", "placeholder"}

REQUIRED_NON_BLANK = ["param_id", "description", "unit", "source", "source_type", "date_added"]


def load_intervention_ids(path: Path = INTERVENTIONS_PATH) -> set[str]:
    """Return the allowed intervention_id codes from data/interventions.csv (edit that file to add or change interventions)."""
    return set(pd.read_csv(path, dtype="string")["intervention_id"].dropna().str.strip())


def load_parameters(path: Path = PARAMS_PATH) -> pd.DataFrame:
    """Read the parameter table, keeping text columns as text and blanks as NaN."""
    text_cols = [c for c in PARAM_COLUMNS if c not in ("low", "mid", "high")]
    return pd.read_csv(path, dtype={c: "string" for c in text_cols})


def placeholder_ids(params: pd.DataFrame) -> list[str]:
    """Return the param_ids whose source_type is 'placeholder' (the model must warn about these)."""
    return params.loc[params["source_type"] == "placeholder", "param_id"].tolist()


def blank_value_ids(params: pd.DataFrame) -> list[str]:
    """Return the param_ids with no low/mid/high yet (the model must refuse to run if it needs one)."""
    blank = params[["low", "mid", "high"]].isna().all(axis=1)
    return params.loc[blank, "param_id"].tolist()


def validate_parameters(
    params: pd.DataFrame,
    intervention_ids: set[str] | None = None,
    habitat_types: set[str] | None = None,
) -> list[str]:
    """Check the parameter table against the project rules; return a list of problems (empty = valid)."""
    if intervention_ids is None:
        intervention_ids = load_intervention_ids()
    if habitat_types is None:
        habitat_types = load_habitat_types()
    problems = []

    if list(params.columns) != PARAM_COLUMNS:
        problems.append(f"columns must be exactly {PARAM_COLUMNS}, got {list(params.columns)}")
        return problems

    for i, row in params.iterrows():
        label = f"row {i + 2} ({row['param_id'] if pd.notna(row['param_id']) else 'no id'})"

        for col in REQUIRED_NON_BLANK:
            if pd.isna(row[col]) or str(row[col]).strip() == "":
                problems.append(f"{label}: {col} is blank")

        if pd.notna(row["source_type"]) and row["source_type"] not in SOURCE_TYPES:
            problems.append(f"{label}: source_type '{row['source_type']}' not in {sorted(SOURCE_TYPES)}")

        # Blank intervention_id or habitat_type means the parameter applies to all.
        if pd.notna(row["intervention_id"]) and row["intervention_id"] not in intervention_ids:
            problems.append(f"{label}: intervention_id '{row['intervention_id']}' not in data/interventions.csv")

        if pd.notna(row["habitat_type"]) and row["habitat_type"] not in habitat_types:
            problems.append(f"{label}: habitat_type '{row['habitat_type']}' not in data/habitat_types.csv")

        if pd.notna(row["date_added"]) and pd.isna(pd.to_datetime(row["date_added"], format="%Y-%m-%d", errors="coerce")):
            problems.append(f"{label}: date_added must be YYYY-MM-DD")

        values = [row["low"], row["mid"], row["high"]]
        is_placeholder = row["source_type"] == "placeholder"
        if all(pd.isna(v) for v in values):
            # Placeholders may leave values blank so nobody has to invent a number.
            if not is_placeholder:
                problems.append(f"{label}: low/mid/high are blank (only placeholder rows may be blank)")
            continue
        if any(pd.isna(v) for v in values):
            problems.append(f"{label}: low, mid, and high must all be filled in (or all blank for a placeholder)")
            continue
        try:
            low, mid, high = (float(v) for v in values)
        except (TypeError, ValueError):
            problems.append(f"{label}: low/mid/high must be numbers")
            continue
        if not low <= mid <= high:
            problems.append(f"{label}: need low <= mid <= high, got {low}, {mid}, {high}")

    duplicates = params["param_id"][params["param_id"].duplicated()].dropna().unique().tolist()
    if duplicates:
        problems.append(f"duplicate param_id values: {duplicates}")

    return problems
