"""Sanity tests for the interventions added 2026-12-01: prescribed burn, larger trees, turf conversion, mulch,
goats and tree shelters."""

import pytest

from lullwater import transitions as tr
from lullwater.interventions import Action, Scenario, validate_scenario
from lullwater.simulate import run_scenario
from test_simulate import TEST_PARAMS, acres, make_landscape

BURN = {f"BURN_INV_KILL_{s}_{lv}": k for s in ("WINTER", "SPRING", "SUMMER")
        for lv, k in zip(("LOW", "MEDLOW", "MEDHIGH", "HIGH"), (0.1, 0.3, 0.5, 0.7))}
BURN.update({"BURN_CANOPY_LOSS_LOW": 0.0, "BURN_CANOPY_LOSS_MEDLOW_DORMANT": 0.05, "BURN_CANOPY_LOSS_MEDLOW_GROWING": 0.09,
             "BURN_CANOPY_LOSS_MEDHIGH": 0.05, "BURN_CANOPY_LOSS_HIGH": 0.2, "BURN_GROUND_COVER_LOW": 60,
             "BURN_GROUND_COVER_MEDLOW": 20, "BURN_GROUND_COVER_MEDHIGH": 20, "BURN_GROUND_COVER_HIGH": 0,
             "BURN_LITTER_RECOVERY_YEARS": 4, "BURN_FLOODPLAIN_SHARE": 0.63, "COST_BURN_PER_ACRE": 60.0,
             "COST_FIREBREAK_PER_FT": 1.0})
EXTRA = {**BURN, "LARGE_TREE_COST": 500.0, "LARGE_TREE_YEARS_TO_CANOPY": 4.0, "LARGE_TREE_MORTALITY_EARLY": 0.0,
         "LARGE_TREE_MORTALITY_LATE": 0.0, "LARGE_TREE_CROWN_AREA_M2": 50.0, "TURF_SITE_PREP_COST": 300.0,
         "COST_PLANTING_NO_SHELTER": 1.0, "NO_SHELTER_SURVIVAL_FACTOR": 0.5, "MULCH_FACTOR": 0.05, "COST_MULCH": 200.0,
         "GOAT_EFFICACY": 0.2, "COST_GOATS": 700.0, "INV_GROWTH_RATE": 0.0, "INV_SPREAD_RATE": 0.0,
         "INV_SPREAD_RATE_UPLAND": 0.0}
P = {**TEST_PARAMS, **EXTRA}


def land_with(invasive_oak=40.0, habitat_oak="oak_hardwood"):
    land = make_landscape()
    land.patches.loc[0, "invasive_cover_pct"] = invasive_oak
    land.patches.loc[0, "habitat_type"] = habitat_oak
    return land


def test_burn_kills_invasives_and_canopy_by_level_and_season():
    out = run_scenario(land_with(), Scenario("b", [Action("I5", (1,), ("P01",), option="HIGH|SUMMER")]), P, 2)
    assert out["per_patch"]["invasive_pct"][1, 0] == pytest.approx(40 * 0.3)
    assert out["per_patch"]["canopy_pct"][1, 0] == pytest.approx(90)        # canopy untouched by default
    opening = run_scenario(land_with(), Scenario("b", [Action("I5", (1,), ("P01",), option="HIGH|SUMMER|OPEN")]), P, 2)
    assert opening["per_patch"]["canopy_pct"][1, 0] == pytest.approx(90 * 0.8)
    low = run_scenario(land_with(), Scenario("b", [Action("I5", (1,), ("P01",), option="LOW|WINTER")]), P, 2)
    assert low["per_patch"]["invasive_pct"][1, 0] == pytest.approx(40 * 0.9)
    assert low["per_patch"]["canopy_pct"][1, 0] == pytest.approx(90)


def test_floodplain_burn_has_reduced_effect():
    out = run_scenario(land_with(habitat_oak="floodplain_forest"),
                       Scenario("b", [Action("I5", (1,), ("P01",), option="HIGH|SUMMER")]),
                       {**P, "RUSLE_C_FLOODPLAIN_FOREST": 0.001}, 2)
    assert out["per_patch"]["invasive_pct"][1, 0] == pytest.approx(40 * (1 - 0.63 * 0.7))


def test_burn_raises_erosion_until_litter_recovers_and_costs_area_plus_firebreak():
    land = land_with()
    params = {**P, "TRAIL_CORRIDOR_WIDTH": 0.0}
    out = run_scenario(land, Scenario("b", [Action("I5", (1,), ("P01",), option="MEDLOW|WINTER")]), params, 6)
    e = out["per_patch"]["erosion_index"][:, 0]
    assert e[1] > e[0] * 50 and e[2] < e[1] and e[5] == pytest.approx(e[0])
    perimeter_ft = 400.0   # 100 x 100 ft square
    assert out["cost_by_year"][1] == pytest.approx(60 * acres(land, 0) + perimeter_ft)


def test_larger_trees_need_no_clearing_and_add_canopy_after_reaching_10m():
    land = make_landscape()
    plan = Scenario("t", [Action("I6", (1,), ("P02",), amount=3)])
    assert validate_scenario(plan, {"P01", "P02", "P03"}, {"P02"}, {"way/1"}, 20) == []
    out = run_scenario(land, plan, P, 21)
    canopy = out["per_patch"]["canopy_pct"][:, 1]
    assert canopy[4] == pytest.approx(50)          # 3 years after planting: not yet 10 m tall
    area = land.patches["area_m2"].iloc[1]
    assert canopy[21] == pytest.approx(50 + 100 * 3 * 50 / area)   # 20 years after planting: full crowns
    assert out["cost_by_year"][1] == pytest.approx(1500)
    assert out["costs"]["trees_planted"] == 3


def test_larger_trees_need_a_number():
    plan = Scenario("t", [Action("I6", (1,), ("P02",))])
    assert any("number of trees" in p for p in validate_scenario(plan, {"P02"}, set(), set(), 20))


def test_turf_conversion_only_on_turf_and_stops_mowing():
    plan = Scenario("c", [Action("I7", (1,), ("P01",))])
    assert any("turf" in p for p in validate_scenario(plan, {"P01", "P02"}, set(), set(), 20, turf_patch_ids={"P02"}))
    land = make_landscape()          # P02 turf, 10% invasive
    params = {**P, "INV_SPREAD_RATE": 0.3}
    out = run_scenario(land, Scenario("c", [Action("I7", (1,), ("P02",))]), params, 3)
    assert out["per_patch"]["invasive_pct"][3, 1] > 10    # no longer mown, so mapped invasives spread
    a = acres(land, 1)
    assert out["cost_by_year"][1] == pytest.approx((400 * 5 + 300 + 100) * a * 0.5 * 0.9)


def test_mulch_cuts_clearing_erosion_and_needs_clearing_same_year():
    land = land_with(50)
    params = {**P, "TRAIL_CORRIDOR_WIDTH": 0.0, "REMOVAL_EFFICACY": 0.99}
    bare = run_scenario(land, Scenario("c", [Action("I1", (1,), ("P01",))]), params, 1)
    mulch = run_scenario(land, Scenario("m", [Action("I1", (1,), ("P01",)), Action("I8", (1,), ("P01",))]), params, 1)
    e0 = bare["per_patch"]["erosion_index"][0, 0]
    assert (mulch["per_patch"]["erosion_index"][1, 0] - e0) == pytest.approx(0.05 * (bare["per_patch"]["erosion_index"][1, 0] - e0))
    lone = Scenario("m", [Action("I8", (2,), ("P01",))])
    assert any("mulch" in p for p in validate_scenario(lone, {"P01"}, set(), set(), 20))


def test_goats_cut_cover_each_grazed_year():
    out = run_scenario(land_with(), Scenario("g", [Action("I9", (1, 2), ("P01",))]), P, 2)
    assert out["per_patch"]["invasive_pct"][2, 0] == pytest.approx(40 * 0.8 * 0.8)


def test_planting_without_shelters_is_cheaper_and_survives_less():
    land = make_landscape()
    params = {**P, "CANOPY_GROWTH_PLANTED": 10.0, "PLANT_SURVIVAL_Y1": 0.9}
    with_s = run_scenario(land, Scenario("s", [Action("I2", (1,), ("P02",))]), params, 6)
    without = run_scenario(land, Scenario("n", [Action("I2", (1,), ("P02",), option="no-shelters")]), params, 6)
    assert without["cost_by_year"][1] < with_s["cost_by_year"][1]
    assert without["per_patch"]["canopy_pct"][6, 1] < with_s["per_patch"]["canopy_pct"][6, 1]


def test_burned_cover_factor_follows_handbook_table():
    assert tr.burned_cover_factor(0) == pytest.approx(0.7 * 0.36) and tr.burned_cover_factor(95) == pytest.approx(0.7 * 0.003)
    assert tr.burned_cover_factor(30) == pytest.approx(0.7 * (0.17 + 0.09) / 2)
    assert tr.litter_cover_after_burn(20, 4, 4) == 75


def test_plantable_share_excludes_canopy_thicket_and_planted_ground():
    assert tr.plantable_share(50, 10) == pytest.approx(0.45)
    assert tr.plantable_share(50, 10, already_planted_share=0.45) == 0


def test_burn_regrowth_is_fast_only_back_to_pre_burn_cover():
    params = {**P, "INV_GROWTH_RATE": 0.5, "INV_SPREAD_RATE_UPLAND": 0.02}
    out = run_scenario(land_with(30), Scenario("b", [Action("I5", (1,), ("P01",), option="LOW|WINTER")]), params, 15)
    inv = out["per_patch"]["invasive_pct"][:, 0]
    assert inv[1] == pytest.approx(30)               # resprouts back to the pre-burn 30% within the year, no further
    no_burn = run_scenario(land_with(30), Scenario("n", []), params, 15)["per_patch"]["invasive_pct"][15, 0]
    assert inv[15] <= no_burn + 1.0                  # never ends far above the unburned path


def test_firebreak_only_on_outer_edge_of_areas_burned_together():
    land = land_with()
    land.patches.loc[1, "habitat_type"] = "oak_hardwood"
    params = {**P, "RUSLE_C_OAK_HARDWOOD": 0.001}
    together = run_scenario(land, Scenario("b", [Action("I5", (1,), ("P01", "P02"))]), params, 1)
    burn_cost = 60 * (acres(land, 0) + acres(land, 1))
    assert together["cost_by_year"][1] == pytest.approx(burn_cost + 600)   # 200 x 100 ft rectangle, not 2 x 400 ft
