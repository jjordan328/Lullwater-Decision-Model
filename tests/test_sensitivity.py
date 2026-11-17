"""Sanity tests for the one-at-a-time sensitivity analysis."""

import pandas as pd
import pytest

from lullwater.interventions import BASELINE, Action, Scenario
from lullwater.sensitivity import one_at_a_time, ranking_changes, tornado, varying_parameters
from test_simulate import TEST_PARAMS, make_landscape


def make_table(overrides: dict[str, tuple[float, float, float]]) -> pd.DataFrame:
    """Parameter table with every TEST_PARAMS value fixed, except the given (low, mid, high) ranges."""
    rows = []
    for pid, value in TEST_PARAMS.items():
        low, mid, high = overrides.get(pid, (value, value, value))
        rows.append({"param_id": pid, "low": low, "mid": mid, "high": high, "source_type": "literature"})
    return pd.DataFrame(rows)


SCENARIOS = [BASELINE,
             Scenario("cheap removal", [Action("I1", (1,), patch_ids=("P01",))]),
             Scenario("bank work", [Action("I3", (1,), patch_ids=("P02",))])]
WEIGHTS = {"invasive_pct": 1, "erosion_index": 1}


def test_only_parameters_with_a_range_are_varied():
    table = make_table({"INV_GROWTH_RATE": (0.1, 0.3, 0.5)})
    assert varying_parameters(table, ["INV_GROWTH_RATE", "INV_MAX_COVER"]) == ["INV_GROWTH_RATE"]


def test_unused_parameter_does_not_move_scores():
    table = make_table({"COST_PLANTING_PER_PLANT": (1.0, 5.0, 9.0), "COST_REMOVAL_INITIAL": (500, 1000, 4000)})
    oat = one_at_a_time(make_landscape(), SCENARIOS, WEIGHTS, table=table, horizon=3)
    assert "COST_PLANTING_PER_PLANT" not in set(oat["param_id"])  # no scenario plants, so it is not needed
    t = tornado(oat, "cheap removal").set_index("param_id")
    assert t.loc["COST_REMOVAL_INITIAL", "at_low"] > t.loc["COST_REMOVAL_INITIAL", "base"] > \
        t.loc["COST_REMOVAL_INITIAL", "at_high"]


def test_expensive_bank_work_can_flip_the_top_scenario():
    # Bank work is cheap at low cost and very expensive at high cost; removal cost is fixed.
    table = make_table({"COST_BANK_STABILIZATION": (0.01, 50.0, 1e6)})
    oat = one_at_a_time(make_landscape(), SCENARIOS, WEIGHTS, table=table, horizon=3)
    changes = ranking_changes(oat).set_index("param_id")
    assert changes.loc["COST_BANK_STABILIZATION", "top_at_low"] == "bank work"
    assert changes.loc["COST_BANK_STABILIZATION", "top_at_high"] == "cheap removal"
    assert bool(changes.loc["COST_BANK_STABILIZATION", "top_changes"])


def test_base_case_has_every_scenario_except_no_action():
    oat = one_at_a_time(make_landscape(), SCENARIOS, WEIGHTS, table=make_table({}), horizon=3)
    base = oat[oat["param_id"] == "(all at mid)"]
    assert sorted(base["scenario"]) == ["bank work", "cheap removal"]
    assert base["score"].between(0, 1).all()
    assert ranking_changes(oat).empty
    with pytest.raises(KeyError):
        tornado(oat, "no such scenario")
