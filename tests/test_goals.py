"""Sanity tests for the Emory goals helpers."""

import pandas as pd
import pytest

from lullwater.goals import canopy_change, forest_cleared, load_goals, turf_acres
from lullwater.interventions import Action, Scenario
from test_simulate import make_landscape


def test_goal_table_has_ids_sources_and_links():
    goals = load_goals()
    assert goals["goal_id"].is_unique and goals["source_url"].str.startswith("http").all()


def test_forest_cleared_counts_only_forest_patches():
    land = make_landscape()   # P01 oak forest, P02 turf
    acres, share = forest_cleared(land.patches, Scenario("c", [Action("I1", (1,), patch_ids=("P01", "P02"))]))
    assert share == pytest.approx(1.0) and acres > 0


def test_turf_reduction_is_15_percent_of_turf():
    total, target = turf_acres(make_landscape().patches)
    assert target == pytest.approx(0.15 * total)


def test_canopy_change_is_final_minus_start():
    summary = pd.DataFrame({"scenario": "a", "metric": "canopy_pct", "year": [0, 1, 2], "median": [80, 79, 77]})
    assert canopy_change(summary, 2)["a"] == -3
