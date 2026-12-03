"""Sanity tests for the simulation loop and Monte Carlo, on a made-up three-patch preserve.

All numbers are arbitrary test inputs, not model parameters.
"""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString, box

from lullwater.db import PROJECT_CRS, SQ_FT_TO_M2, US_SURVEY_FOOT_M
from lullwater.interventions import BASELINE, Action, Scenario, validate_scenario
from lullwater.simulate import (M2_PER_ACRE, Landscape, MissingParameters, check_parameters, discount_factor,
                                monte_carlo, run_scenario, sample_parameters, summarize, summarize_costs)

TEST_PARAMS = {
    "INV_GROWTH_RATE": 0.3, "INV_SPREAD_RATE": 0.3, "INV_SPREAD_RATE_UPLAND": 0.3, "INV_MAX_COVER": 60.0, "INV_INIT_COVER_DEFAULT": 20.0,
    "CANOPY_BASE_CHANGE_FOREST": 0.0, "CANOPY_BASE_CHANGE_OPEN": 0.0, "CANOPY_LOSS_PER_10PCT_INVASIVE": 0.0,
    "TRAIL_CORRIDOR_WIDTH": 2.0, "RUSLE_C_BARE_TRAIL": 0.4,
    "DISCOUNT_RATE_3": 0.03, "DISCOUNT_RATE_7": 0.07,
    "RUSLE_C_OAK_HARDWOOD": 0.001, "RUSLE_C_TURF": 0.003,
    "REMOVAL_EFFICACY": 0.9, "RUSLE_C_AFTER_REMOVAL": 0.01,
    "COST_REMOVAL_INITIAL": 1000.0, "COST_REMOVAL_FOLLOWUP": 400.0, "LABOR_REMOVAL_INITIAL": 10.0,
    "VOLUNTEER_HOUR_VALUE": 30.0,
    "PLANT_DENSITY": 400.0, "PLANT_SURVIVAL_Y1": 1.0, "PLANT_SURVIVAL_ANNUAL": 1.0, "PLANT_YEARS_TO_CANOPY": 3.0,
    "CANOPY_GROWTH_PLANTED": 2.0, "COST_PLANTING_PER_PLANT": 5.0, "COST_PLANTING_MAINT": 100.0,
    "BANK_EROSION_REDUCTION": 0.8, "COST_BANK_STABILIZATION": 50.0, "COST_TRAIL_CLOSURE": 10.0,
    "CARBON_STORED_PER_M2_CANOPY": 6.0, "CARBON_NET_UPTAKE_PER_M2_CANOPY": 0.2,
}


def make_landscape() -> Landscape:
    """Three 100 x 100 ft patches in a row: oak forest (trail runs through it), turf by the creek, and a pond."""
    geoms = [box(0, 0, 100, 100), box(100, 0, 200, 100), box(200, 0, 300, 100)]
    patches = gpd.GeoDataFrame({
        "patch_id": ["P01", "P02", "P03"],
        "habitat_type": ["oak_hardwood", "turf", "open_water"],
        "area_m2": [g.area * SQ_FT_TO_M2 for g in geoms],
        "invasive_cover_pct": [np.nan, 10.0, np.nan],
        "canopy_cover_pct": [90.0, 50.0, 5.0],
        "k_factor": [0.2, 0.3, 0.2],
        "ls_factor": [2.0, 1.0, 0.3],
    }, geometry=geoms, crs=PROJECT_CRS)
    trail = LineString([(0, 50), (100, 50)])
    trails = gpd.GeoDataFrame({"trail_id": ["way/1"], "length_m": [100 * US_SURVEY_FOOT_M]},
                              geometry=[trail], crs=PROJECT_CRS)
    return Landscape(patches, trails, creek_length_m=np.array([0.0, 30.0, 0.0]))


def acres(landscape, i):
    return landscape.patches["area_m2"].iloc[i] / M2_PER_ACRE


def test_baseline_with_no_change_rates_holds_canopy_steady():
    out = run_scenario(make_landscape(), BASELINE, TEST_PARAMS, horizon=5)
    assert np.allclose(out["metrics"]["canopy_pct"], out["metrics"]["canopy_pct"][0])
    assert out["costs"]["cost_undiscounted"] == 0


def test_patches_without_field_data_start_at_default_invasive_cover():
    out = run_scenario(make_landscape(), BASELINE, TEST_PARAMS, horizon=1)
    assert out["per_patch"]["invasive_pct"][0, 0] == 20.0
    assert out["per_patch"]["invasive_pct"][0, 1] == 10.0


def test_starting_cover_above_ceiling_is_capped_and_gives_no_canopy_credit():
    landscape = make_landscape()
    landscape.patches.loc[1, "invasive_cover_pct"] = 90.0
    params = {**TEST_PARAMS, "CANOPY_LOSS_PER_10PCT_INVASIVE": 1.0}
    out = run_scenario(landscape, BASELINE, params, horizon=3)
    assert out["per_patch"]["invasive_pct"][0, 1] == 60.0
    assert np.allclose(out["per_patch"]["invasive_pct"][:, 1], 60.0)
    assert np.allclose(out["per_patch"]["canopy_pct"][:, 1], 50.0)


def test_water_patch_has_no_invasives_or_erosion():
    out = run_scenario(make_landscape(), BASELINE, TEST_PARAMS, horizon=3)
    assert np.isnan(out["per_patch"]["invasive_pct"][:, 2]).all()
    assert np.isnan(out["per_patch"]["erosion_index"][:, 2]).all()
    assert out["per_patch"]["canopy_pct"][3, 2] == 5.0


def test_worst_baseline_patch_has_erosion_index_one():
    out = run_scenario(make_landscape(), BASELINE, TEST_PARAMS, horizon=1)
    assert np.nanmax(out["per_patch"]["erosion_index"][0]) == pytest.approx(1.0)


def test_removal_lowers_invasives_and_charges_initial_then_followup_cost():
    land = make_landscape()
    scenario = Scenario("remove", [Action("I1", years=(1, 2), patch_ids=("P01",))])
    base = run_scenario(land, BASELINE, TEST_PARAMS, horizon=3)
    out = run_scenario(land, scenario, TEST_PARAMS, horizon=3)
    assert out["per_patch"]["invasive_pct"][1, 0] < base["per_patch"]["invasive_pct"][1, 0]
    a = acres(land, 0)
    assert out["cost_by_year"][1] == pytest.approx(1000 * a)
    assert out["cost_by_year"][2] == pytest.approx(400 * a)
    assert out["costs"]["volunteer_hours"] == pytest.approx(10 * a)


def test_removal_year_has_higher_erosion_from_exposed_soil():
    land = make_landscape()
    out = run_scenario(land, Scenario("remove", [Action("I1", years=(2,), patch_ids=("P01",))]), TEST_PARAMS, 3)
    erosion = out["per_patch"]["erosion_index"][:, 0]
    assert erosion[2] > erosion[1] and erosion[3] == pytest.approx(erosion[1])


def test_costs_are_discounted_from_year_one():
    assert discount_factor(1, 0.07) == 1.0
    land = make_landscape()
    out = run_scenario(land, Scenario("remove", [Action("I1", years=(2,), patch_ids=("P01",))]), TEST_PARAMS, 3)
    assert out["costs"]["cost_pv_7pct"] == pytest.approx(1000 * acres(land, 0) / 1.07)


def test_bank_stabilization_scales_patch_erosion_and_costs_per_metre_of_creek():
    land = make_landscape()
    base = run_scenario(land, BASELINE, TEST_PARAMS, horizon=2)
    out = run_scenario(land, Scenario("bank", [Action("I3", years=(1,), patch_ids=("P02",))]), TEST_PARAMS, 2)
    assert out["per_patch"]["erosion_index"][1, 1] == pytest.approx(0.2 * base["per_patch"]["erosion_index"][1, 1])
    assert out["costs"]["cost_undiscounted"] == pytest.approx(50 * 30)


def test_trail_closure_removes_access_and_trail_erosion():
    land = make_landscape()
    base = run_scenario(land, BASELINE, TEST_PARAMS, horizon=2)
    out = run_scenario(land, Scenario("close", [Action("I4", years=(1,), trail_ids=("way/1",))]), TEST_PARAMS, 2)
    assert out["metrics"]["open_trail_m"][1] == 0
    assert out["per_patch"]["erosion_index"][1, 0] < base["per_patch"]["erosion_index"][1, 0]
    assert out["costs"]["cost_undiscounted"] == pytest.approx(10 * 100 * US_SURVEY_FOOT_M)


def test_planting_after_clearing_uses_open_ground_and_adds_canopy_after_establishment():
    land = make_landscape()   # P02 (turf): 10% invasive, 50% canopy; clearing removes 90% -> 1% invasive
    plan = Scenario("plant", [Action("I1", years=(1,), patch_ids=("P02",)), Action("I2", years=(1,), patch_ids=("P02",))])
    params = {**TEST_PARAMS, "CANOPY_GROWTH_PLANTED": 50.0}
    out = run_scenario(land, plan, params, 12)
    canopy = out["per_patch"]["canopy_pct"][:, 1]
    assert canopy[3] == 50.0                  # years 1-3 since planting: establishing
    assert canopy[4] > canopy[3]
    share = 0.5 * 0.99                        # open ground with no canopy and no thicket
    assert canopy[12] == pytest.approx(50 + 100 * share)
    a = acres(land, 1)
    assert out["cost_by_year"][1] == pytest.approx(1000 * a + (400 * 5 + 100) * a * share)


def test_planting_without_clearing_uses_open_ground_without_the_thicket():
    plan = Scenario("plant", [Action("I2", (1,), patch_ids=("P02",))])
    assert validate_scenario(plan, {"P01", "P02", "P03"}, {"P02"}, {"way/1"}, horizon=20) == []
    land = make_landscape()
    out = run_scenario(land, plan, TEST_PARAMS, 2)
    assert out["cost_by_year"][1] == pytest.approx((400 * 5 + 100) * acres(land, 1) * 0.5 * 0.9)


def test_baseline_canopy_follows_base_rate_while_invasives_stay_at_start():
    params = {**TEST_PARAMS, "INV_GROWTH_RATE": 0.0, "INV_SPREAD_RATE": 0.0, "INV_SPREAD_RATE_UPLAND": 0.0,
              "CANOPY_BASE_CHANGE_FOREST": -0.5,
              "CANOPY_LOSS_PER_10PCT_INVASIVE": 1.0}
    out = run_scenario(make_landscape(), BASELINE, params, horizon=4)
    assert out["per_patch"]["canopy_pct"][4, 0] == pytest.approx(90.0 - 4 * 0.5)


def test_forest_and_open_patches_use_their_own_canopy_rates():
    params = {**TEST_PARAMS, "CANOPY_BASE_CHANGE_FOREST": -1.0, "CANOPY_BASE_CHANGE_OPEN": 2.0}
    out = run_scenario(make_landscape(), BASELINE, params, horizon=1)
    assert out["per_patch"]["canopy_pct"][1, 0] == pytest.approx(89.0)  # oak forest
    assert out["per_patch"]["canopy_pct"][1, 1] == pytest.approx(52.0)  # turf (open)


def test_creek_canopy_is_canopy_of_creek_side_patches():
    out = run_scenario(make_landscape(), BASELINE, TEST_PARAMS, horizon=1)
    assert out["metrics"]["creek_canopy_pct"][0] == 50.0  # the only creek patch (turf) has 50% canopy


def make_table(values: dict, blank=(), placeholders=()) -> pd.DataFrame:
    rows = []
    for pid, v in values.items():
        lo, mid, hi = (np.nan,) * 3 if pid in blank else (v * 0.5, v, v * 1.5) if pid.startswith(("INV_G", "INV_S")) else (v,) * 3
        rows.append({"param_id": pid, "low": lo, "mid": mid, "high": hi,
                     "source_type": "placeholder" if pid in placeholders else "literature"})
    return pd.DataFrame(rows)


def test_sampling_stays_in_range_and_keeps_fixed_values():
    table = make_table(TEST_PARAMS)
    draws = [sample_parameters(table, np.random.default_rng(i)) for i in range(50)]
    growth = [d["INV_GROWTH_RATE"] for d in draws]
    assert min(growth) >= 0.15 and max(growth) <= 0.45 and len(set(growth)) > 1
    assert all(d["DISCOUNT_RATE_7"] == 0.07 for d in draws)


def test_run_stops_when_a_needed_parameter_is_blank():
    table = make_table(TEST_PARAMS, blank={"CANOPY_BASE_CHANGE_FOREST"})
    with pytest.raises(MissingParameters, match="CANOPY_BASE_CHANGE_FOREST"):
        check_parameters(table, ["CANOPY_BASE_CHANGE_FOREST", "INV_GROWTH_RATE"])


def test_monte_carlo_warns_about_placeholders_and_summarizes():
    land = make_landscape()
    table = make_table(TEST_PARAMS, placeholders={"RUSLE_C_BARE_TRAIL"})
    scenarios = [BASELINE, Scenario("remove", [Action("I1", years=(1,), patch_ids=("P01", "P02"))])]
    with pytest.warns(UserWarning, match="RUSLE_C_BARE_TRAIL"):
        results = monte_carlo(land, scenarios, table, n_runs=20, horizon=4)
    runs = results[BASELINE.name]["metrics"]["invasive_pct"]
    assert runs.shape == (20, 5) and runs[:, 4].std() > 0  # growth rate varies between runs
    summary = summarize(results)
    assert (summary["p5"] <= summary["median"]).all() and (summary["median"] <= summary["p95"]).all()
    costs = summarize_costs(results)
    assert costs.query("scenario == 'remove' and cost == 'cost_undiscounted'")["median"].iloc[0] > 0


def test_scenarios_compare_on_the_same_draws():
    land = make_landscape()
    table = make_table(TEST_PARAMS)
    results = monte_carlo(land, [BASELINE, Scenario("copy")], table, n_runs=10, horizon=3)
    assert np.array_equal(results[BASELINE.name]["metrics"]["invasive_pct"],
                          results["copy"]["metrics"]["invasive_pct"])


def test_invalid_scenarios_are_reported():
    bad = Scenario("bad", [Action("I3", years=(0, 25), patch_ids=("P01", "P99")), Action("I4", years=(1,))])
    problems = validate_scenario(bad, {"P01", "P02"}, {"P02"}, {"way/1"}, horizon=20)
    text = " ".join(problems)
    assert "outside 1-20" in text and "P99" in text and "does not cross" in text and "no trails" in text


def test_starter_scenarios_are_valid_and_pick_patches_by_rule():
    from lullwater.interventions import starter_scenarios
    land = make_landscape()
    land.patches.loc[0, "invasive_cover_pct"] = 40.0  # oak patch heavily infested
    land.patches.loc[1, "habitat_type"] = "floodplain_forest"
    scenarios = starter_scenarios(land.patches, {"P02"})
    for s in scenarios:
        assert validate_scenario(s, {"P01", "P02", "P03"}, {"P02"}, {"way/1"}, horizon=20) == []
    by_name = {s.name: s for s in scenarios}
    assert by_name["Clear floodplain invasives once"].actions[0].patch_ids == ("P02",)
    assert by_name["Clear all heavily invaded areas + upkeep"].actions[0].patch_ids == ("P01",)
    assert by_name["Stabilize creek banks"].actions[0].patch_ids == ("P02",)


def test_patch_groups_leave_out_water_and_follow_rules():
    from lullwater.interventions import patch_groups
    land = make_landscape()
    land.patches.loc[0, "invasive_cover_pct"] = 40.0
    groups = patch_groups(land.patches, {"P02"})
    assert groups["Every land area"] == ("P01", "P02")
    assert groups["Areas the creek runs through"] == ("P02",)
    assert [v for k, v in groups.items() if k.startswith("Heavily")][0] == ("P01",)


def test_every_starter_scenario_has_a_description():
    from lullwater.interventions import starter_scenarios
    assert all(s.description for s in starter_scenarios(make_landscape().patches, {"P02"}))


def test_invasives_only_spread_where_mapped_and_not_on_turf():
    land = make_landscape()
    land.patches.loc[0, "invasive_cover_pct"] = 0.0     # oak patch: nothing mapped -> stays 0
    land.patches.loc[1, "invasive_cover_pct"] = 10.0    # turf: mowed -> stays at mapped value
    out = run_scenario(land, BASELINE, TEST_PARAMS, horizon=5)
    assert (out["per_patch"]["invasive_pct"][:, 0] == 0).all()
    assert (out["per_patch"]["invasive_pct"][:, 1] == 10).all()


def test_cleared_patch_regrows_at_regrowth_rate_and_untreated_upland_at_upland_rate():
    land = make_landscape()
    land.patches.loc[0, "invasive_cover_pct"] = 20.0    # oak = upland forest
    params = {**TEST_PARAMS, "INV_SPREAD_RATE_UPLAND": 0.1, "INV_GROWTH_RATE": 0.5, "REMOVAL_EFFICACY": 0.5}
    untreated = run_scenario(land, BASELINE, params, horizon=1)["per_patch"]["invasive_pct"][1, 0]
    assert untreated == pytest.approx(20 + 0.1 * 20 * (1 - 20 / 60))
    cleared = run_scenario(land, Scenario("c", [Action("I1", (1,), patch_ids=("P01",))]), params, horizon=2)
    after = cleared["per_patch"]["invasive_pct"][1, 0]   # 10 after removal, then one year of regrowth
    assert after == pytest.approx(10 + 0.5 * 10 * (1 - 10 / 60))


def test_follow_up_on_almost_clear_patch_barely_raises_erosion():
    land = make_landscape()
    land.patches.loc[0, "invasive_cover_pct"] = 50.0
    params = {**TEST_PARAMS, "INV_GROWTH_RATE": 0.0, "INV_SPREAD_RATE": 0.0, "INV_SPREAD_RATE_UPLAND": 0.0,
              "REMOVAL_EFFICACY": 0.99, "TRAIL_CORRIDOR_WIDTH": 0.0}
    out = run_scenario(land, Scenario("c", [Action("I1", (1, 3), patch_ids=("P01",))]), params, horizon=3)
    e = out["per_patch"]["erosion_index"][:, 0]
    assert e[1] > e[0] * 2                       # first clearing exposes about half the patch
    assert e[3] < e[0] * 1.05                    # follow-up removes ~0.5% cover: almost no exposure


def test_clearing_adds_canopy_only_after_years_to_canopy():
    land = make_landscape()
    land.patches.loc[0, "invasive_cover_pct"] = 50.0
    params = {**TEST_PARAMS, "INV_GROWTH_RATE": 0.0, "CANOPY_LOSS_PER_10PCT_INVASIVE": 1.0,
              "PLANT_YEARS_TO_CANOPY": 3.0, "REMOVAL_EFFICACY": 1.0}
    out = run_scenario(land, Scenario("c", [Action("I1", (1,), patch_ids=("P01",))]), params, horizon=5)
    canopy = out["per_patch"]["canopy_pct"][:, 0]
    assert canopy[1] == canopy[0] and canopy[3] == canopy[0]   # years 1-3 (0-2 years since clearing): no gain
    assert canopy[4] == pytest.approx(min(canopy[0] + 5.0, 100))  # 3 years after clearing: +1 point per 10% removed


def test_carbon_scales_with_canopy_area_on_land_only():
    """Carbon = canopy area of land patches x rate x 44/12; the pond's canopy is not counted."""
    land = make_landscape()
    out = run_scenario(land, Scenario("none", []), TEST_PARAMS, horizon=1)
    area = land.patches["area_m2"].iloc[0]  # all three patches are the same size
    canopy_m2 = (0.90 + 0.50) * area        # oak forest + turf; pond excluded
    assert out["metrics"]["carbon_stored_t"][0] == pytest.approx(canopy_m2 * 6.0 / 1000 * 44 / 12)
    assert out["metrics"]["carbon_uptake_t"][0] == pytest.approx(canopy_m2 * 0.2 / 1000 * 44 / 12)
