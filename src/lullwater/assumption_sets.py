"""Named assumption sets: saved changes to model inputs, kept apart from the sourced table in data/parameters.csv.

Jack's choices (2026-11-17): edits made in the dashboard are saved as named sets in data/assumption_sets/
(one JSON file per set); data/parameters.csv stays the sourced baseline and is never changed by the dashboard.
No reason is required for an edit. Results record which set was used, and the changed inputs are listed.
"""

import json
import re
from datetime import date
from pathlib import Path

import pandas as pd

from lullwater.db import PROJECT_ROOT

SETS_DIR = PROJECT_ROOT / "data" / "assumption_sets"
BASELINE_NAME = "Sourced baseline (parameters.csv)"


def slug(name: str) -> str:
    """File-safe version of a set name."""
    text = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not text:
        raise ValueError("Give the assumption set a name.")
    return text


def check_overrides(table: pd.DataFrame, overrides: dict[str, tuple[float, float, float]]) -> list[str]:
    """Problems with a set of changed values (empty = fine): unknown inputs, non-numbers, or low > mid > high."""
    problems = []
    known = set(table["param_id"])
    for pid, values in overrides.items():
        if pid not in known:
            problems.append(f"{pid}: not an input in parameters.csv")
            continue
        try:
            low, mid, high = (float(v) for v in values)
        except (TypeError, ValueError):
            problems.append(f"{pid}: low, best guess and high must all be numbers")
            continue
        if not low <= mid <= high:
            problems.append(f"{pid}: need low ≤ best guess ≤ high, got {low}, {mid}, {high}")
    return problems


def save_set(name: str, overrides: dict[str, tuple[float, float, float]], table: pd.DataFrame,
             note: str = "", directory: Path = SETS_DIR) -> Path:
    """Save (or replace) a named set of changed values; raises ValueError if any value is invalid."""
    if name.strip() == BASELINE_NAME:
        raise ValueError("That name is reserved for the sourced baseline.")
    problems = check_overrides(table, overrides)
    if problems:
        raise ValueError("; ".join(problems))
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{slug(name)}.json"
    data = {"name": name.strip(), "saved": date.today().isoformat(), "note": note,
            "overrides": {pid: [float(v) for v in values] for pid, values in sorted(overrides.items())}}
    path.write_text(json.dumps(data, indent=2) + "\n")
    return path


def list_sets(directory: Path = SETS_DIR) -> list[str]:
    """Names of the saved sets, alphabetically."""
    if not directory.exists():
        return []
    return sorted(json.loads(p.read_text())["name"] for p in directory.glob("*.json"))


def load_set(name: str, directory: Path = SETS_DIR) -> dict:
    """A saved set: {'name', 'saved', 'note', 'overrides': {param_id: [low, mid, high]}}."""
    return json.loads((directory / f"{slug(name)}.json").read_text())


def delete_set(name: str, directory: Path = SETS_DIR) -> None:
    """Remove a saved set."""
    (directory / f"{slug(name)}.json").unlink()


def apply_set(table: pd.DataFrame, overrides: dict[str, list[float]], name: str) -> pd.DataFrame:
    """Copy of the parameter table with a set's values swapped in; changed rows name the set in their source."""
    out = table.copy()
    for pid, (low, mid, high) in overrides.items():
        i = out.index[out["param_id"] == pid][0]
        old = out.loc[i, ["low", "mid", "high"]].tolist()
        out.loc[i, ["low", "mid", "high"]] = [low, mid, high]
        out.loc[i, "source"] = f"Changed in assumption set '{name}' (sourced values {old})"
    return out


def changed_inputs(table: pd.DataFrame, overrides: dict[str, list[float]]) -> pd.DataFrame:
    """Side-by-side table of sourced and changed values for the inputs a set changes."""
    base = table.set_index("param_id")
    rows = [{"param_id": pid, "description": base.loc[pid, "description"], "unit": base.loc[pid, "unit"],
             "sourced": [base.loc[pid, c] for c in ("low", "mid", "high")], "changed": list(values)}
            for pid, values in overrides.items()]
    return pd.DataFrame(rows)
