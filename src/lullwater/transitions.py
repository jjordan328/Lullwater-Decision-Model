"""Transition rules: how one patch's condition changes from one year to the next.

Each function is one rule from docs/model_structure.md (approved by Jack, 2026-11-15).
Arguments named after parameters take values from data/parameters.csv.
Cover values are percent of patch area (0-100).
"""


def clamp_percent(value: float) -> float:
    """Keep a cover value between 0% and 100%."""
    return min(max(value, 0.0), 100.0)


# M1 Invasive cover

def invasive_spread(cover: float, growth_rate: float, max_cover: float) -> float:
    """Invasive cover grows fastest at middle values and levels off at max_cover (logistic growth)."""
    return clamp_percent(cover + growth_rate * cover * (1 - cover / max_cover))


def invasive_removal(cover: float, efficacy: float) -> float:
    """A removal treatment takes away a fixed fraction (efficacy) of the invasive cover present."""
    return clamp_percent(cover * (1 - efficacy))


# Which growth rate applies where (Jack, 2026-11-17).
MOWED_HABITATS = {"turf"}                                                # mowing stops invasives spreading
UPLAND_FOREST_HABITATS = {"oak_hardwood", "oak_beech_hardwood", "mixed_forest"}


def invasive_rate(habitat: str, mapped_at_start: bool, cleared: bool, spread_rate: float,
                  upland_spread_rate: float, regrowth_rate: float) -> float:
    """Growth rate for one patch: 0 where invasives were not mapped at the start or on mowed turf;
    the regrowth rate once a patch has been cleared; otherwise the upland or general spread rate."""
    if not mapped_at_start or habitat in MOWED_HABITATS:
        return 0.0
    if cleared:
        return regrowth_rate
    return upland_spread_rate if habitat in UPLAND_FOREST_HABITATS else spread_rate


def removal_year_cover_factor(c_cover: float, c_after_removal: float, share_exposed: float) -> float:
    """RUSLE C in a removal year: the share of the patch cleared of invasives (cover removed / 100) has
    exposed-soil C; the rest keeps its normal C (Jack, 2026-11-17)."""
    return c_cover * (1 - share_exposed) + c_after_removal * share_exposed


# M2 Native canopy cover

def invasive_seen_by_canopy(invasive: float, invasive_start: float, years_since_clearing: float | None,
                            years_to_canopy: float) -> float:
    """Invasive cover the canopy rule responds to. Spread above the starting cover lowers canopy at once; cover
    removed below the start only adds canopy once regenerating trees have had years_to_canopy years to reach
    canopy height (Jack, 2026-11-17). Until then the canopy rule sees the starting cover (no gain, no loss)."""
    if invasive >= invasive_start or years_since_clearing is None or years_since_clearing >= years_to_canopy:
        return invasive
    return invasive_start


def canopy_background_change(canopy: float, invasive: float, base_change: float,
                             loss_per_10pct_invasive: float, invasive_start: float = 0.0) -> float:
    """Canopy changes by the measured base rate, minus a penalty for every 10% of invasive cover above the start.

    The base rate was measured with the starting invasives present, so only the change in invasive cover since
    year 0 is penalized (Jack, 2026-11-16); cover below the start (after removal) gives a canopy gain.
    """
    return clamp_percent(canopy + base_change - loss_per_10pct_invasive * ((invasive - invasive_start) / 10))


def planted_surviving_share(years_since_planting: int, survival_y1: float, survival_annual: float) -> float:
    """Share of planted trees still alive: first-year survival, then a constant annual survival rate."""
    if years_since_planting < 1:
        return 1.0
    return survival_y1 * survival_annual ** (years_since_planting - 1)


def planted_canopy_gain(years_since_planting: int, years_to_canopy: float, growth_planted: float,
                        surviving_share: float) -> float:
    """Extra canopy (percentage points this year) from plantings, starting once they are established."""
    if years_since_planting < years_to_canopy:
        return 0.0
    return growth_planted * surviving_share


def limit_planted_gain(gain_full_patch: float, cleared_share: float, already_added: float) -> float:
    """Planting only covers ground cleared of invasives (Jack, 2026-11-17): scale a whole-patch canopy gain by
    the cleared share of the patch, and stop once plantings have added cleared_share x 100 points in total."""
    room = max(cleared_share * 100 - already_added, 0.0)
    return min(gain_full_patch * cleared_share, room)


# M3 Erosion risk (relative index)

def bare_trail_erosion_mult(c_bare_trail: float, c_cover: float) -> float:
    """How many times more erodible bare trail tread is than the patch's own cover: C_bare / C_cover (at least 1).

    Jack chose to base trail erosion on RUSLE bare-soil C (2026-11-16).
    """
    return max(c_bare_trail / c_cover, 1.0) if c_cover > 0 else 1.0


def trail_multiplier(share_in_trail_corridor: float, trail_erosion_mult: float) -> float:
    """Patch-wide erosion multiplier when part of the patch lies in an open trail's trampled corridor."""
    return 1 + share_in_trail_corridor * (trail_erosion_mult - 1)


def bank_multiplier(stabilized: bool, bank_erosion_reduction: float) -> float:
    """Whole-patch erosion multiplier for streambank work: (1 - reduction) if the patch's bank is stabilized, else 1.

    Jack chose to scale the whole patch index rather than report bank erosion separately (2026-11-16).
    """
    return 1.0 - bank_erosion_reduction if stabilized else 1.0


def erosion_raw(k_factor: float, ls_factor: float, c_factor: float, trail_mult: float = 1.0,
                bank_mult: float = 1.0) -> float:
    """RUSLE-style erosion score: soil erodibility x slope x cover x trail x bank effects (rainfall cancels out)."""
    return k_factor * ls_factor * c_factor * trail_mult * bank_mult


def erosion_index(raw: float, baseline_max_raw: float) -> float:
    """Erosion score rescaled so the most erosion-prone patch in the no-action year 0 scores 1."""
    return raw / baseline_max_raw if baseline_max_raw > 0 else 0.0


# M4 Connectivity

def corridor_canopy(corridor_lengths_m: list[float], canopies: list[float]) -> float:
    """Average tree canopy along the creek: canopy of each creek-side patch weighted by the creek length inside it
    (Jack, 2026-11-17; replaces the 60%-threshold connectivity share)."""
    total = sum(corridor_lengths_m)
    if total == 0:
        return float("nan")
    return sum(length * canopy for length, canopy in zip(corridor_lengths_m, canopies)) / total


# Carbon (Jack, 2026-12-02; Nowak et al. 2013)

CO2_PER_C = 44 / 12  # tonnes CO2 per tonne of carbon (molecular-weight ratio)


def canopy_carbon_t_co2(canopy_pcts: list[float], areas_m2: list[float], kg_c_per_m2: float) -> float:
    """Tonnes of CO2 for the tree canopy of a set of patches at a per-square-metre carbon rate.

    Canopy area = sum of canopy share x patch area. Used both for carbon stored (kg C per m2 of canopy) and for
    net carbon uptake per year (kg C per m2 of canopy per year).
    """
    canopy_m2 = sum(c / 100 * a for c, a in zip(canopy_pcts, areas_m2))
    return canopy_m2 * kg_c_per_m2 / 1000 * CO2_PER_C


# M5 Visitor access

def open_trail_length(trail_lengths_m: list[float], is_open: list[bool]) -> float:
    """Total length (m) of trails that are open."""
    return sum(length for length, open_ in zip(trail_lengths_m, is_open) if open_)


# New interventions (Jack, 2026-12-01)

# AH537 Table 10 (Wischmeier & Smith 1978): factor C for "trees, but no appreciable low brush", 75% canopy,
# ground cover type G (litter/duff), by percent ground cover. Used for burned woodland, as AH537 Table 11
# footnote 1 directs ("use table 10 ... where woodlands are being grazed, harvested, or burned").
BURNED_GROUND_COVER_PCT = (0, 20, 40, 60, 80, 95)
BURNED_FACTOR_C = (0.36, 0.17, 0.09, 0.039, 0.012, 0.003)
RECOVERED_LITTER_COVER_PCT = 75.0   # Dey & Schweitzer 2018: litter back to 75% of pre-burn levels
# AH537 text after Table 11: for burned woodland, reduce the Table 10 value to credit organic matter built up
# under permanent woodland; "An earlier publication (57) recommended a factor of 0.7 for this purpose."
WOODLAND_RESIDUAL_FACTOR = 0.7


def burned_cover_factor(ground_cover_pct: float) -> float:
    """RUSLE C for burned woodland at a given litter (ground) cover: AH537 Table 10, interpolated, x 0.7."""
    covers, factors = BURNED_GROUND_COVER_PCT, BURNED_FACTOR_C
    g = min(max(ground_cover_pct, covers[0]), covers[-1])
    for (g0, c0), (g1, c1) in zip(zip(covers, factors), zip(covers[1:], factors[1:])):
        if g <= g1:
            return WOODLAND_RESIDUAL_FACTOR * (c0 + (c1 - c0) * (g - g0) / (g1 - g0))
    return WOODLAND_RESIDUAL_FACTOR * factors[-1]


def litter_cover_after_burn(post_burn_cover_pct: float, years_since_burn: float, recovery_years: float) -> float:
    """Litter cover recovering linearly from its post-burn level to 75% over recovery_years."""
    if years_since_burn >= recovery_years:
        return RECOVERED_LITTER_COVER_PCT
    target = max(RECOVERED_LITTER_COVER_PCT, post_burn_cover_pct)
    return post_burn_cover_pct + (target - post_burn_cover_pct) * years_since_burn / recovery_years


def plantable_share(canopy_pct: float, invasive_pct: float, already_planted_share: float = 0.0) -> float:
    """Share of a patch open for planting: no tall canopy overhead and no invasive thicket (assumed spread evenly),
    minus ground already planted (Jack, 2026-12-01: planting needs no clearing; clearing frees more ground)."""
    open_share = (1 - canopy_pct / 100) * (1 - invasive_pct / 100)
    return max(open_share - already_planted_share, 0.0)


def large_tree_survivors(trees: float, years_since_planting: int, mortality_early: float, mortality_late: float) -> float:
    """Trees still alive: mortality_early per year for years 1-5, mortality_late after (Piedmont Community Tree Guide)."""
    early = min(years_since_planting, 5)
    late = max(years_since_planting - 5, 0)
    return trees * (1 - mortality_early) ** early * (1 - mortality_late) ** late


def large_tree_crown_fraction(years_since_planting: float, years_to_canopy: float, full_crown_year: float = 20) -> float:
    """Share of full crown area counted as canopy: 0 until the tree passes 10 m, then linear to 1 at year 20."""
    if years_since_planting < years_to_canopy:
        return 0.0
    if years_to_canopy >= full_crown_year:
        return 1.0
    return min((years_since_planting - years_to_canopy) / (full_crown_year - years_to_canopy), 1.0)
