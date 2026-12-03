"""Sanity tests for scenario comparison: benefit direction, per-dollar figures, and weighted scores."""

import numpy as np
import pandas as pd
import pytest

from lullwater.compare import (benefit_runs, benefit_table, best_by_metric, overlapping_groups, rank_by_metric,
                              scale_0_1, weighted_scores)


def fake_results() -> dict:
    """Two runs, 3 years. 'A' cuts invasives by 10 and erosion by 0.1 for $10k; 'B' cuts invasives by 20 for $40k."""
    def metrics(inv, eros):
        return {"invasive_pct": np.array([[50, 50, inv], [50, 50, inv]], float),
                "canopy_pct": np.full((2, 3), 80.0), "erosion_index": np.array([[0.5, 0.5, eros]] * 2),
                "creek_canopy_pct": np.full((2, 3), 70.0), "open_trail_m": np.full((2, 3), 100.0),
                "carbon_stored_t": np.full((2, 3), 900.0), "carbon_uptake_t": np.full((2, 3), 25.0)}

    def costs(c):
        return pd.DataFrame({"cost_pv_3pct": [c, c], "cost_pv_7pct": [c * 0.9, c * 0.9]})

    return {"I0": {"metrics": metrics(50, 0.5), "costs": costs(0.0)},
            "A": {"metrics": metrics(40, 0.4), "costs": costs(10_000.0)},
            "B": {"metrics": metrics(30, 0.5), "costs": costs(40_000.0)}}


def test_lower_invasives_and_erosion_count_as_positive_benefit():
    res = fake_results()
    assert benefit_runs(res, "A", "I0", "invasive_pct") == pytest.approx([10, 10])
    assert benefit_runs(res, "A", "I0", "erosion_index") == pytest.approx([0.1, 0.1])


def test_benefit_per_10k_uses_chosen_discount_rate():
    table = benefit_table(fake_results(), "I0", rate="3%")
    a = table[(table.scenario == "A") & (table.metric == "invasive_pct")].iloc[0]
    assert a.per_10k_median == pytest.approx(10.0)
    table7 = benefit_table(fake_results(), "I0", rate="7%")
    a7 = table7[(table7.scenario == "A") & (table7.metric == "invasive_pct")].iloc[0]
    assert a7.per_10k_median == pytest.approx(10.0 / 0.9)


def test_ranking_puts_better_value_first_even_if_total_benefit_is_smaller():
    ranked = rank_by_metric(benefit_table(fake_results(), "I0"), "invasive_pct")
    assert ranked["scenario"].tolist() == ["A", "B"]  # A: 10 per $10k; B: 5 per $10k


def test_scale_0_1_maps_worst_to_zero_and_best_to_one():
    assert scale_0_1(pd.Series([0, 5, 10])).tolist() == [0, 0.5, 1]
    assert scale_0_1(pd.Series([3, 3])).tolist() == [0, 0]


def test_weighted_score_follows_weights():
    table = benefit_table(fake_results(), "I0")
    invasive_only = weighted_scores(table, {"invasive_pct": 1}, "I0").set_index("scenario")["score"]
    assert invasive_only["B"] == 1 and invasive_only["I0"] == 0 and invasive_only["A"] == pytest.approx(0.5)
    erosion_only = weighted_scores(table, {"erosion_index": 1}, "I0").set_index("scenario")["score"]
    assert erosion_only["A"] == 1 and erosion_only["B"] == 0


def test_identical_lines_are_grouped():
    summary = pd.DataFrame({"scenario": ["a", "a", "b", "b", "c", "c"], "metric": "m", "year": [0, 1] * 3,
                            "median": [1, 2, 1, 2, 1, 3]})
    assert overlapping_groups(summary, "m") == [["a", "b"]]


def test_best_by_metric_separates_most_benefit_from_best_value():
    best = best_by_metric(benefit_table(fake_results(), "I0")).set_index("metric")
    assert best.loc["invasive_pct", "most_benefit"] == "B"   # 20 points
    assert best.loc["invasive_pct", "best_value"] == "A"     # 10 per $10k vs 5
    assert pd.isna(best.loc["canopy_pct", "most_benefit"])   # nobody changes canopy


def test_nearly_identical_lines_are_grouped_but_distinct_ones_are_not():
    summary = pd.DataFrame({"scenario": ["a"] * 3 + ["b"] * 3 + ["c"] * 3, "metric": "m", "year": [0, 1, 2] * 3,
                            "median": [0, 50, 100, 0, 50.1, 100, 0, 60, 100]})
    assert overlapping_groups(summary, "m") == [["a", "b"]]   # 0.1 apart on a 0-100 chart; c is 10 apart
