"""Sanity tests for each transition rule. Numbers here are arbitrary test inputs, not parameters."""

import pytest

from lullwater.transitions import (bank_multiplier, bare_trail_erosion_mult, canopy_background_change, clamp_percent, corridor_canopy, erosion_index,
                                   erosion_raw, invasive_removal, invasive_spread, open_trail_length,
                                   planted_canopy_gain, planted_surviving_share, trail_multiplier)


# M1 Invasive cover

def test_no_invasives_stay_at_zero():
    assert invasive_spread(0.0, growth_rate=0.3, max_cover=60) == 0.0


def test_invasive_cover_grows_when_below_max():
    assert invasive_spread(10.0, growth_rate=0.3, max_cover=60) == pytest.approx(10 + 0.3 * 10 * (1 - 10 / 60))


def test_invasive_cover_stays_at_max():
    assert invasive_spread(60.0, growth_rate=0.3, max_cover=60) == pytest.approx(60.0)


def test_invasive_cover_above_max_declines_toward_it():
    assert 60 < invasive_spread(70.0, growth_rate=0.3, max_cover=60) < 70


def test_invasive_cover_levels_off_over_many_years():
    cover = 1.0
    for _ in range(100):
        cover = invasive_spread(cover, growth_rate=0.3, max_cover=60)
    assert cover == pytest.approx(60, abs=0.01)


def test_removal_takes_away_efficacy_fraction():
    assert invasive_removal(40.0, efficacy=0.9) == pytest.approx(4.0)


def test_complete_removal_leaves_none():
    assert invasive_removal(40.0, efficacy=1.0) == 0.0


# M2 Native canopy cover

def test_canopy_changes_by_base_amount_without_invasives():
    assert canopy_background_change(70.0, invasive=0, base_change=0.5, loss_per_10pct_invasive=0.2) == pytest.approx(70.5)


def test_invasives_reduce_canopy_change():
    # 30% invasive cover = 3 x the per-10% penalty.
    assert canopy_background_change(70.0, invasive=30, base_change=0.5, loss_per_10pct_invasive=0.2) == pytest.approx(69.9)


def test_starting_invasives_are_not_penalized_again():
    # The base rate already includes the starting invasives: no extra loss while cover stays at the start.
    assert canopy_background_change(70.0, invasive=40, base_change=-0.2, loss_per_10pct_invasive=0.2,
                                     invasive_start=40) == pytest.approx(69.8)


def test_removal_below_starting_cover_adds_canopy():
    assert canopy_background_change(70.0, invasive=10, base_change=0.0, loss_per_10pct_invasive=0.2,
                                     invasive_start=40) == pytest.approx(70.6)


def test_canopy_stays_within_0_and_100():
    assert canopy_background_change(99.9, invasive=0, base_change=5, loss_per_10pct_invasive=0) == 100.0
    assert canopy_background_change(0.1, invasive=60, base_change=0, loss_per_10pct_invasive=1) == 0.0
    assert clamp_percent(-3) == 0.0 and clamp_percent(130) == 100.0


def test_all_planted_trees_alive_before_first_year():
    assert planted_surviving_share(0, survival_y1=0.9, survival_annual=0.95) == 1.0


def test_surviving_share_compounds_after_year_one():
    assert planted_surviving_share(1, 0.9, 0.95) == pytest.approx(0.9)
    assert planted_surviving_share(3, 0.9, 0.95) == pytest.approx(0.9 * 0.95 ** 2)


def test_no_canopy_from_plantings_before_establishment():
    assert planted_canopy_gain(4, years_to_canopy=5, growth_planted=2.0, surviving_share=0.8) == 0.0


def test_canopy_gain_scales_with_survival_after_establishment():
    assert planted_canopy_gain(6, years_to_canopy=5, growth_planted=2.0, surviving_share=0.8) == pytest.approx(1.6)


# M3 Erosion


def test_no_trail_means_no_extra_erosion():
    assert trail_multiplier(0.0, trail_erosion_mult=5) == 1.0


def test_trail_multiplier_scales_with_share_in_corridor():
    assert trail_multiplier(0.25, trail_erosion_mult=5) == pytest.approx(2.0)


def test_erosion_raw_is_product_of_factors():
    assert erosion_raw(0.3, 2.0, 0.01, trail_mult=2.0) == pytest.approx(0.012)


def test_erosion_index_is_one_for_worst_baseline_patch():
    assert erosion_index(0.012, baseline_max_raw=0.012) == 1.0
    assert erosion_index(0.006, baseline_max_raw=0.012) == 0.5


def test_unstabilized_bank_leaves_erosion_unchanged():
    assert bank_multiplier(False, bank_erosion_reduction=0.87) == 1.0


def test_stabilized_bank_scales_whole_patch_erosion():
    mult = bank_multiplier(True, bank_erosion_reduction=0.87)
    assert mult == pytest.approx(0.13)
    assert erosion_raw(0.3, 2.0, 0.01, bank_mult=mult) == pytest.approx(0.13 * erosion_raw(0.3, 2.0, 0.01))


def test_lower_cover_factor_lowers_erosion():
    assert erosion_raw(0.3, 2.0, 0.001) < erosion_raw(0.3, 2.0, 0.01)


# M4 Connectivity

def test_creek_canopy_weights_by_creek_length():
    assert corridor_canopy([100, 300], canopies=[80, 40]) == pytest.approx(50.0)


def test_creek_canopy_without_creek_is_missing():
    assert corridor_canopy([], []) != corridor_canopy([], [])  # NaN


# M5 Access

def test_closing_a_trail_removes_its_length():
    assert open_trail_length([200, 150, 50], [True, False, True]) == 250


def test_bare_trail_multiplier_is_ratio_of_cover_factors():
    assert bare_trail_erosion_mult(0.4, 0.001) == pytest.approx(400)


def test_bare_trail_multiplier_never_below_one():
    assert bare_trail_erosion_mult(0.4, 0.6) == 1.0


def test_trail_corridor_gives_bare_soil_c_on_its_share():
    c_patch, c_bare, share = 0.001, 0.4, 0.1
    effective = c_patch * trail_multiplier(share, bare_trail_erosion_mult(c_bare, c_patch))
    assert effective == pytest.approx(0.9 * c_patch + 0.1 * c_bare)


def test_invasive_rate_by_habitat_and_history():
    from lullwater.transitions import invasive_rate
    args = dict(spread_rate=0.03, upland_spread_rate=0.024, regrowth_rate=0.32)
    assert invasive_rate("floodplain_forest", True, False, **args) == 0.03
    assert invasive_rate("oak_hardwood", True, False, **args) == 0.024
    assert invasive_rate("oak_hardwood", True, True, **args) == 0.32
    assert invasive_rate("turf", True, True, **args) == 0.0
    assert invasive_rate("floodplain_forest", False, False, **args) == 0.0


def test_removal_year_cover_factor_blends_by_share_exposed():
    from lullwater.transitions import removal_year_cover_factor
    assert removal_year_cover_factor(0.001, 0.01, 0.0) == 0.001
    assert removal_year_cover_factor(0.001, 0.01, 1.0) == 0.01
    assert removal_year_cover_factor(0.001, 0.01, 0.5) == pytest.approx(0.0055)


def test_canopy_only_gains_from_clearing_after_regrowth_delay():
    from lullwater.transitions import invasive_seen_by_canopy
    assert invasive_seen_by_canopy(70, 60, None, 6) == 70        # spread above start counts at once
    assert invasive_seen_by_canopy(1, 60, 3, 6) == 60            # cleared 3 years ago: no gain yet
    assert invasive_seen_by_canopy(1, 60, 6, 6) == 1             # delay over: full gain
    assert invasive_seen_by_canopy(70, 60, 2, 6) == 70           # regrowth above start still counts


def test_planted_gain_is_scaled_and_capped_by_cleared_share():
    from lullwater.transitions import limit_planted_gain
    assert limit_planted_gain(20, cleared_share=0.5, already_added=0) == 10
    assert limit_planted_gain(20, cleared_share=0.5, already_added=45) == 5
    assert limit_planted_gain(20, cleared_share=0.0, already_added=0) == 0
