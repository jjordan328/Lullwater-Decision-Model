"""Sanity tests for named assumption sets."""

import pandas as pd
import pytest

from lullwater.assumption_sets import (BASELINE_NAME, apply_set, check_overrides, delete_set, list_sets, load_set,
                                       save_set)


def table() -> pd.DataFrame:
    return pd.DataFrame({"param_id": ["A", "B"], "description": ["a", "b"], "unit": ["u", "u"],
                         "low": [1.0, 10.0], "mid": [2.0, 20.0], "high": [3.0, 30.0],
                         "source": ["paper", "paper"], "source_type": ["literature", "literature"]})


def test_save_load_list_delete_round_trip(tmp_path):
    save_set("Faculty estimate", {"A": (0.5, 1.0, 1.5)}, table(), note="from Dr X", directory=tmp_path)
    assert list_sets(tmp_path) == ["Faculty estimate"]
    data = load_set("Faculty estimate", tmp_path)
    assert data["overrides"] == {"A": [0.5, 1.0, 1.5]} and data["note"] == "from Dr X"
    delete_set("Faculty estimate", tmp_path)
    assert list_sets(tmp_path) == []


def test_invalid_values_are_rejected(tmp_path):
    assert check_overrides(table(), {"A": (3, 2, 1)})
    assert check_overrides(table(), {"Z": (1, 2, 3)})
    with pytest.raises(ValueError):
        save_set("bad", {"A": (3, 2, 1)}, table(), directory=tmp_path)
    with pytest.raises(ValueError):
        save_set(BASELINE_NAME, {"A": (1, 2, 3)}, table(), directory=tmp_path)


def test_apply_changes_only_the_listed_inputs_and_names_the_set():
    out = apply_set(table(), {"B": [5.0, 6.0, 7.0]}, "Test set")
    assert out.loc[1, ["low", "mid", "high"]].tolist() == [5.0, 6.0, 7.0]
    assert "Test set" in out.loc[1, "source"]
    assert out.loc[0, "mid"] == 2.0 and table().loc[1, "mid"] == 20.0   # original untouched
