"""Year-by-year simulation of every patch under a scenario, and the Monte Carlo around it.

Settings chosen by Jack (2026-11-16): 20-year horizon; each Monte Carlo run draws every parameter
once (triangular low/mid/high) and uses that draw for all patches, years and scenarios.
Rules come from src/lullwater/transitions.py (docs/model_structure.md).
"""

import warnings
from dataclasses import dataclass

import geopandas as gpd
import numpy as np
import pandas as pd

from lullwater import transitions as tr
from lullwater.canopy import FOREST_HABITATS
from lullwater.db import PROJECT_CRS, US_SURVEY_FOOT_M, load_patches
from lullwater.download import load_boundary
from lullwater.interventions import (BURN_LEVELS, BURN_SEASONS, DEFAULT_BURN, FLOODPLAIN_HABITATS, NO_SHELTERS, OPEN_CANOPY,
                                     TURF_HABITATS_FOR_CONVERSION, Scenario, validate_scenario)
from lullwater.params import blank_value_ids, load_parameters, placeholder_ids
from lullwater.patch_attributes import line_length_in_patches_m, load_creek, load_trail_ways

HORIZON_YEARS = 20
N_RUNS = 1000
M2_PER_ACRE = 4046.8564224

# Habitats left out of the invasive, canopy and erosion rules: privet and ivy do not grow in open water,
# and there is no RUSLE cover factor for water. (Claude's choice, 2026-11-16; flagged for Jack.)
NON_LAND_HABITATS = {"open_water"}

DISCOUNT_RATE_IDS = ("DISCOUNT_RATE_3", "DISCOUNT_RATE_7")

CORE_PARAMETERS = ["INV_SPREAD_RATE", "INV_SPREAD_RATE_UPLAND", "INV_MAX_COVER", "CANOPY_BASE_CHANGE_FOREST", "CANOPY_BASE_CHANGE_OPEN",
                   "CANOPY_LOSS_PER_10PCT_INVASIVE",
                   "TRAIL_CORRIDOR_WIDTH", "RUSLE_C_BARE_TRAIL", *DISCOUNT_RATE_IDS]
INTERVENTION_PARAMETERS = {
    "I1": ["INV_GROWTH_RATE", "PLANT_YEARS_TO_CANOPY", "REMOVAL_EFFICACY", "RUSLE_C_AFTER_REMOVAL", "COST_REMOVAL_INITIAL", "COST_REMOVAL_FOLLOWUP",
           "LABOR_REMOVAL_INITIAL"],
    "I2": ["PLANT_DENSITY", "PLANT_SURVIVAL_Y1", "PLANT_SURVIVAL_ANNUAL", "PLANT_YEARS_TO_CANOPY",
           "CANOPY_GROWTH_PLANTED", "COST_PLANTING_PER_PLANT", "COST_PLANTING_MAINT", "COST_PLANTING_NO_SHELTER",
           "NO_SHELTER_SURVIVAL_FACTOR"],
    "I3": ["BANK_EROSION_REDUCTION", "COST_BANK_STABILIZATION"],
    "I4": ["COST_TRAIL_CLOSURE"],
    "I5": ["INV_GROWTH_RATE", "PLANT_YEARS_TO_CANOPY", "BURN_LITTER_RECOVERY_YEARS", "BURN_FLOODPLAIN_SHARE",
           "COST_BURN_PER_ACRE", "COST_FIREBREAK_PER_FT"]
          + [f"BURN_INV_KILL_{s}_{lv}" for s in BURN_SEASONS for lv in BURN_LEVELS]
          + [f"BURN_CANOPY_LOSS_{k}" for k in ("LOW", "MEDLOW_DORMANT", "MEDLOW_GROWING", "MEDHIGH", "HIGH")]
          + [f"BURN_GROUND_COVER_{lv}" for lv in BURN_LEVELS],
    "I6": ["LARGE_TREE_COST", "LARGE_TREE_YEARS_TO_CANOPY", "LARGE_TREE_MORTALITY_EARLY", "LARGE_TREE_MORTALITY_LATE",
           "LARGE_TREE_CROWN_AREA_M2"],
    "I7": ["PLANT_DENSITY", "PLANT_SURVIVAL_Y1", "PLANT_SURVIVAL_ANNUAL", "PLANT_YEARS_TO_CANOPY",
           "CANOPY_GROWTH_PLANTED", "COST_PLANTING_PER_PLANT", "COST_PLANTING_MAINT", "COST_PLANTING_NO_SHELTER",
           "NO_SHELTER_SURVIVAL_FACTOR", "TURF_SITE_PREP_COST"],
    "I8": ["MULCH_FACTOR", "COST_MULCH"],
    "I9": ["PLANT_YEARS_TO_CANOPY", "GOAT_EFFICACY", "COST_GOATS"],
}
METRICS = ["invasive_pct", "canopy_pct", "erosion_index", "creek_canopy_pct", "carbon_stored_t", "carbon_uptake_t",
           "open_trail_m"]
PER_PATCH_METRICS = ["invasive_pct", "canopy_pct", "erosion_index"]


def parse_burn(option: str) -> tuple[str, str, bool]:
    """Burn option "LEVEL|SEASON" or "LEVEL|SEASON|OPEN" -> (level, season, meant to open the canopy)."""
    parts = (option or DEFAULT_BURN).split("|")
    return parts[0], parts[1], len(parts) > 2 and parts[2] == OPEN_CANOPY


def burn_canopy_key(level: str, season: str) -> str:
    """Parameter suffix for canopy loss: medium-low burns differ by dormant (winter) vs growing season."""
    if level == "MEDLOW":
        return "MEDLOW_DORMANT" if season == "WINTER" else "MEDLOW_GROWING"
    return level


class MissingParameters(Exception):
    """Raised when a run needs parameters that have no values yet."""


@dataclass
class Landscape:
    """Everything fixed about the preserve: patches, trails, and creek length in each patch."""

    patches: gpd.GeoDataFrame
    trails: gpd.GeoDataFrame
    creek_length_m: np.ndarray

    @property
    def land(self) -> np.ndarray:
        """True for patches the invasive, canopy and erosion rules apply to."""
        return ~self.patches["habitat_type"].isin(NON_LAND_HABITATS).to_numpy()

    @property
    def erosion_patches(self) -> np.ndarray:
        """True for land patches with soil and slope factors."""
        return self.land & self.patches["k_factor"].notna().to_numpy() & self.patches["ls_factor"].notna().to_numpy()


def load_landscape() -> Landscape:
    """Read patches from the GeoPackage, trails from OSM, and the creek from NHD (creek through lakes left out)."""
    patches = load_patches().to_crs(PROJECT_CRS)
    preserve = load_boundary().to_crs(PROJECT_CRS).union_all()
    creek = np.asarray(line_length_in_patches_m(patches, load_creek()))
    creek[patches["habitat_type"].isin(NON_LAND_HABITATS).to_numpy()] = 0.0
    return Landscape(patches, load_trail_ways(preserve), creek)


def needed_parameters(landscape: Landscape, scenario: Scenario) -> list[str]:
    """Parameter IDs a scenario needs: the core rules, cover factors for its habitats, and its interventions."""
    needed = list(CORE_PARAMETERS)
    habitats = sorted(set(landscape.patches.loc[landscape.erosion_patches, "habitat_type"]))
    needed += [f"RUSLE_C_{h.upper()}" for h in habitats]
    if landscape.patches.loc[landscape.land, "invasive_cover_pct"].isna().any():
        needed.append("INV_INIT_COVER_DEFAULT")
    for intervention in sorted(scenario.interventions()):
        needed += INTERVENTION_PARAMETERS.get(intervention, [])
    return list(dict.fromkeys(needed))


def check_parameters(table: pd.DataFrame, needed: list[str]) -> list[str]:
    """Stop if a needed parameter is missing or blank; otherwise return the needed ones that are placeholders."""
    missing = sorted(set(needed) - set(table["param_id"]))
    blank = sorted(set(needed) & set(blank_value_ids(table)))
    if missing or blank:
        raise MissingParameters(f"Cannot run: parameters with no values {blank}; not in the table {missing}")
    return sorted(set(needed) & set(placeholder_ids(table)))


def sample_parameters(table: pd.DataFrame, rng: np.random.Generator) -> dict[str, float]:
    """One draw of every parameter: triangular(low, mid, high), or the fixed value if low == high. Blanks are NaN."""
    draw = {}
    for row in table.itertuples():
        low, mid, high = float(row.low), float(row.mid), float(row.high)
        if np.isnan(low):
            draw[row.param_id] = float("nan")
        elif low == high:
            draw[row.param_id] = low
        else:
            draw[row.param_id] = float(rng.triangular(low, mid, high))
    return draw


def mid_parameters(table: pd.DataFrame) -> dict[str, float]:
    """Every parameter at its mid value (a single best-guess run)."""
    return dict(zip(table["param_id"], table["mid"].astype(float)))


def trail_corridor_share(landscape: Landscape, open_trails: np.ndarray, width_m: float) -> np.ndarray:
    """Share of each patch's area within width_m / 2 of an open trail (the trampled corridor)."""
    lines = landscape.trails.geometry[open_trails]
    if lines.empty or width_m <= 0:
        return np.zeros(len(landscape.patches))
    corridor = lines.union_all().buffer(width_m / 2 / US_SURVEY_FOOT_M)
    geoms = landscape.patches.geometry
    return (geoms.intersection(corridor).area / geoms.area).to_numpy()


def area_mean(values: np.ndarray, areas: np.ndarray, include: np.ndarray) -> float:
    """Area-weighted mean of values over the included patches (NaN if none)."""
    w = areas[include]
    return float((values[include] * w).sum() / w.sum()) if w.sum() > 0 else float("nan")


def discount_factor(year: int, rate: float) -> float:
    """Present-value factor for a cost paid in `year` (year 1 = now, undiscounted)."""
    return (1 + rate) ** -(year - 1)


def run_scenario(landscape: Landscape, scenario: Scenario, p: dict[str, float],
                 horizon: int = HORIZON_YEARS) -> dict:
    """Step every patch forward `horizon` years under one scenario with one parameter draw.

    Each year: apply that year's actions, then canopy change (using invasive cover after removal), then
    invasive spread, then record metrics. Year 0 is the starting state.
    Returns per-year preserve metrics, per-patch invasive/canopy/erosion, and costs.
    """
    patches = landscape.patches
    n = len(patches)
    areas = patches["area_m2"].to_numpy(float)
    acres = areas / M2_PER_ACRE
    land, eroding = landscape.land, landscape.erosion_patches
    index_of = {pid: i for i, pid in enumerate(patches["patch_id"])}
    trail_index = {tid: i for i, tid in enumerate(landscape.trails["trail_id"])}
    creek = landscape.creek_length_m

    invasive = patches["invasive_cover_pct"].to_numpy(float).copy()
    invasive[land & np.isnan(invasive)] = p.get("INV_INIT_COVER_DEFAULT", np.nan)
    invasive[~land] = 0.0
    # Jack's decision (2026-11-16): starting cover above the growth ceiling is capped at the ceiling, so a
    # patch with no action does not lose invasives (and gain canopy) just by falling to the ceiling.
    invasive = np.minimum(invasive, p["INV_MAX_COVER"])
    invasive_start = invasive.copy()
    # Jack (2026-11-17): invasives are only simulated in patches where they were mapped at the start.
    mapped_at_start = invasive_start > 0
    habitats = patches["habitat_type"].to_numpy()
    canopy = patches["canopy_cover_pct"].to_numpy(float).copy()
    is_forest = patches["habitat_type"].isin(FOREST_HABITATS).to_numpy()
    base_change = np.where(is_forest, p["CANOPY_BASE_CHANGE_FOREST"], p["CANOPY_BASE_CHANGE_OPEN"])
    k = np.nan_to_num(patches["k_factor"].to_numpy(float))
    ls = np.nan_to_num(patches["ls_factor"].to_numpy(float))
    c_habitat = np.array([p.get(f"RUSLE_C_{h.upper()}", np.nan) if e else 0.0
                          for h, e in zip(patches["habitat_type"], eroding)])

    open_trails = np.ones(len(landscape.trails), bool)
    stabilized = np.zeros(n, bool)
    removal_count = np.zeros(n, int)
    # Fast (cleared-ground) regrowth applies while cover is below this level: no limit after removal (I1);
    # only back to the pre-burn cover after a burn (Jack, 2026-12-01).
    fast_until = np.full(n, -np.inf)
    first_cleared = np.full(n, np.nan)  # year of each patch's first invasive treatment (removal, burn, goats)
    # Planted seedlings: per patch, cohorts of [year planted, planted share of patch, survival factor, canopy added]
    cohorts: list[list[list[float]]] = [[] for _ in range(n)]
    # Larger nursery trees: per patch, cohorts of [year planted, number of trees, cap share, canopy points added]
    tree_cohorts: list[list[list[float]]] = [[] for _ in range(n)]
    unmowed = np.zeros(n, bool)          # turf converted to woodland (I7)
    burned = [None] * n                  # last burn: (year, post-burn litter cover %, share of patch burned)
    geoms = patches.geometry.to_numpy()
    edge_cache: dict[tuple, float] = {}

    def burn_edge_ft(idx: list[int]) -> float:
        """Outer edge (ft) of all land areas burned together: shared edges need no firebreak."""
        key = tuple(sorted(idx))
        if key not in edge_cache:
            edge_cache[key] = float(gpd.GeoSeries(geoms[list(key)], crs=patches.crs).union_all().length)
        return edge_cache[key]
    corridor_cache: dict[bytes, np.ndarray] = {}

    def corridor() -> np.ndarray:
        key = open_trails.tobytes()
        if key not in corridor_cache:
            corridor_cache[key] = trail_corridor_share(landscape, open_trails, p["TRAIL_CORRIDOR_WIDTH"])
        return corridor_cache[key]

    def cover_factor(i: int, exposed_share: float, year: int) -> float:
        """C for patch i this year: habitat C, raised while a burn's litter recovers, then by soil exposed by removal."""
        c = c_habitat[i]
        if burned[i] is not None and year - burned[i][0] < p["BURN_LITTER_RECOVERY_YEARS"]:
            byear, post_cover, share = burned[i]
            cover = tr.litter_cover_after_burn(post_cover, year - byear, p["BURN_LITTER_RECOVERY_YEARS"])
            c = c * (1 - share) + max(c, tr.burned_cover_factor(cover)) * share
        if exposed_share > 0:
            c = tr.removal_year_cover_factor(c, p["RUSLE_C_AFTER_REMOVAL"], exposed_share)
        return c

    def raw_erosion(exposed: np.ndarray, year: int = 0) -> np.ndarray:
        c = np.array([cover_factor(i, exposed[i], year) if eroding[i] else 0.0 for i in range(n)])
        share = corridor()
        raw = np.array([tr.erosion_raw(k[i], ls[i], c[i], tr.trail_multiplier(share[i], tr.bare_trail_erosion_mult(p["RUSLE_C_BARE_TRAIL"], c[i])),
                                       tr.bank_multiplier(stabilized[i], p.get("BANK_EROSION_REDUCTION", 0.0)))
                        for i in range(n)])
        return np.where(eroding, raw, np.nan)

    baseline_max = float(np.nanmax(raw_erosion(np.zeros(n)))) if eroding.any() else 0.0
    creek_patches = creek > 0
    trail_lengths = landscape.trails["length_m"].to_numpy(float)

    metrics = {m: np.full(horizon + 1, np.nan) for m in METRICS}
    per_patch = {m: np.full((horizon + 1, n), np.nan) for m in ("invasive_pct", "canopy_pct", "erosion_index")}
    cost_by_year = np.zeros(horizon + 1)
    volunteer_hours = 0.0
    trees_planted = 0.0

    def record(year: int, exposed: np.ndarray) -> None:
        erosion = np.array([tr.erosion_index(r, baseline_max) for r in raw_erosion(exposed, year)])
        per_patch["invasive_pct"][year] = np.where(land, invasive, np.nan)
        per_patch["canopy_pct"][year] = canopy
        per_patch["erosion_index"][year] = erosion
        metrics["invasive_pct"][year] = area_mean(invasive, areas, land)
        metrics["canopy_pct"][year] = area_mean(canopy, areas, land)
        metrics["erosion_index"][year] = area_mean(erosion, areas, eroding)
        metrics["creek_canopy_pct"][year] = tr.corridor_canopy(list(creek[creek_patches]), list(canopy[creek_patches]))
        land_canopy, land_areas = list(canopy[land]), list(areas[land])
        metrics["carbon_stored_t"][year] = tr.canopy_carbon_t_co2(land_canopy, land_areas,
                                                                  p["CARBON_STORED_PER_M2_CANOPY"])
        metrics["carbon_uptake_t"][year] = tr.canopy_carbon_t_co2(land_canopy, land_areas,
                                                                  p["CARBON_NET_UPTAKE_PER_M2_CANOPY"])
        metrics["open_trail_m"][year] = tr.open_trail_length(list(trail_lengths), list(open_trails))

    record(0, np.zeros(n))
    for year in range(1, horizon + 1):
        exposed = np.zeros(n)  # share of each patch with soil exposed by removal this year
        mulched = np.zeros(n, bool)
        cost = 0.0
        # Clearing (I1) is applied before planting (I2) in the same year, so planting can follow clearing.
        for action in sorted(scenario.actions, key=lambda a: a.intervention_id):
            if year not in action.years:
                continue
            idx = [index_of[pid] for pid in action.patch_ids]
            if action.intervention_id == "I1":
                for i in idx:
                    if not land[i]:
                        continue
                    before = invasive[i]
                    invasive[i] = tr.invasive_removal(invasive[i], p["REMOVAL_EFFICACY"])
                    exposed[i] = min(1.0, exposed[i] + (before - invasive[i]) / 100)
                    fast_until[i] = np.inf
                    if np.isnan(first_cleared[i]):
                        first_cleared[i] = year
                    if removal_count[i] == 0:
                        cost += p["COST_REMOVAL_INITIAL"] * acres[i]
                        volunteer_hours += p["LABOR_REMOVAL_INITIAL"] * acres[i]
                    else:
                        cost += p["COST_REMOVAL_FOLLOWUP"] * acres[i]
                    removal_count[i] += 1
            elif action.intervention_id in ("I2", "I7"):
                sheltered = action.option != NO_SHELTERS
                for i in idx:
                    if not land[i]:
                        continue
                    if action.intervention_id == "I7":
                        unmowed[i] = True
                    # Plant into open ground: no canopy overhead, no invasive thicket (Jack, 2026-12-01).
                    share = tr.plantable_share(canopy[i], invasive[i], sum(c[1] for c in cohorts[i]))
                    if share <= 0:
                        continue
                    factor = 1.0 if sheltered else p["NO_SHELTER_SURVIVAL_FACTOR"]
                    cohorts[i].append([year, share, factor, 0.0])
                    per_plant = p["COST_PLANTING_PER_PLANT"] if sheltered else p["COST_PLANTING_NO_SHELTER"]
                    cost += p["PLANT_DENSITY"] * acres[i] * share * per_plant
                    if action.intervention_id == "I7":
                        cost += p["TURF_SITE_PREP_COST"] * acres[i] * share
                    trees_planted += p["PLANT_DENSITY"] * acres[i] * share
            elif action.intervention_id == "I3":
                for i in idx:
                    if not stabilized[i]:
                        stabilized[i] = True
                        cost += p["COST_BANK_STABILIZATION"] * creek[i]
            elif action.intervention_id == "I5":
                level, season, opens_canopy = parse_burn(action.option)
                burned_now = [i for i in idx if land[i]]
                if burned_now:
                    cost += p["COST_FIREBREAK_PER_FT"] * burn_edge_ft(burned_now)
                for i in idx:
                    if not land[i]:
                        continue
                    share = p["BURN_FLOODPLAIN_SHARE"] if habitats[i] in FLOODPLAIN_HABITATS else 1.0
                    before = invasive[i]
                    invasive[i] *= 1 - share * p[f"BURN_INV_KILL_{season}_{level}"]
                    # Jack (2026-12-01): burns only kill canopy trees when the prescription is meant to open the canopy.
                    if opens_canopy:
                        canopy[i] = tr.clamp_percent(canopy[i] * (1 - share * p[f"BURN_CANOPY_LOSS_{burn_canopy_key(level, season)}"]))
                    burned[i] = (year, p[f"BURN_GROUND_COVER_{level}"], share)
                    fast_until[i] = max(fast_until[i], before)
                    if np.isnan(first_cleared[i]):
                        first_cleared[i] = year
                    cost += p["COST_BURN_PER_ACRE"] * acres[i]
            elif action.intervention_id == "I6":
                for i in idx:
                    if not land[i]:
                        continue
                    cap = 1 - canopy[i] / 100   # larger trees can only add canopy where there is none yet
                    tree_cohorts[i].append([year, action.amount, cap, 0.0])
                    cost += p["LARGE_TREE_COST"] * action.amount
                    trees_planted += action.amount
            elif action.intervention_id == "I8":
                for i in idx:
                    mulched[i] = True
                    cost += p["COST_MULCH"] * acres[i]
            elif action.intervention_id == "I9":
                for i in idx:
                    if not land[i]:
                        continue
                    invasive[i] *= 1 - p["GOAT_EFFICACY"]
                    if np.isnan(first_cleared[i]):
                        first_cleared[i] = year
                    cost += p["COST_GOATS"] * acres[i]
            elif action.intervention_id == "I4":
                for tid in action.trail_ids:
                    j = trail_index[tid]
                    if open_trails[j]:
                        open_trails[j] = False
                        cost += p["COST_TRAIL_CLOSURE"] * trail_lengths[j]

        # Mulch cuts the extra erosion from soil exposed by removal in the same year (AH537 Table 9).
        exposed = np.where(mulched, exposed * p.get("MULCH_FACTOR", 1.0), exposed)
        # Planting maintenance each year while plantings are establishing (before they add canopy).
        for i in range(n):
            for py, share, _, _ in cohorts[i]:
                if 0 <= year - py < p.get("PLANT_YEARS_TO_CANOPY", 0):
                    cost += p["COST_PLANTING_MAINT"] * acres[i] * share

        new_canopy = canopy.copy()
        for i in np.flatnonzero(land):
            gain = 0.0
            for cohort in cohorts[i]:
                py, share, factor, added = cohort
                full = tr.planted_canopy_gain(year - py, p["PLANT_YEARS_TO_CANOPY"], p["CANOPY_GROWTH_PLANTED"],
                                              tr.planted_surviving_share(year - py, p["PLANT_SURVIVAL_Y1"] * factor,
                                                                         p["PLANT_SURVIVAL_ANNUAL"]))
                step = tr.limit_planted_gain(full, share, added)
                cohort[3] += step
                gain += step
            for cohort in tree_cohorts[i]:
                py, count, cap, added = cohort
                alive = tr.large_tree_survivors(count, year - py, p["LARGE_TREE_MORTALITY_EARLY"], p["LARGE_TREE_MORTALITY_LATE"])
                crown = alive * p["LARGE_TREE_CROWN_AREA_M2"] * tr.large_tree_crown_fraction(year - py, p["LARGE_TREE_YEARS_TO_CANOPY"])
                target = min(100 * crown / areas[i], 100 * cap)
                step = target - added
                cohort[3] = target
                gain += step
            seen = tr.invasive_seen_by_canopy(
                invasive[i], invasive_start[i], None if np.isnan(first_cleared[i]) else year - first_cleared[i],
                p.get("PLANT_YEARS_TO_CANOPY", 0.0))
            new_canopy[i] = tr.clamp_percent(tr.canopy_background_change(
                canopy[i], seen, base_change[i], p["CANOPY_LOSS_PER_10PCT_INVASIVE"], invasive_start[i]) + gain)
        canopy = new_canopy
        for i in np.flatnonzero(land):
            habitat = "oldfield" if unmowed[i] else habitats[i]   # converted turf is no longer mown
            normal = tr.invasive_rate(habitat, mapped_at_start[i], False, p["INV_SPREAD_RATE"],
                                      p["INV_SPREAD_RATE_UPLAND"], p.get("INV_GROWTH_RATE", np.nan))
            grown = tr.invasive_spread(invasive[i], normal, p["INV_MAX_COVER"])
            if invasive[i] < fast_until[i]:
                fast = tr.invasive_rate(habitat, mapped_at_start[i], True, p["INV_SPREAD_RATE"],
                                        p["INV_SPREAD_RATE_UPLAND"], p.get("INV_GROWTH_RATE", np.nan))
                # Fast regrowth stops at the pre-burn cover (no limit after removal); normal spread still applies.
                grown = max(min(tr.invasive_spread(invasive[i], fast, p["INV_MAX_COVER"]), fast_until[i]), grown)
            invasive[i] = grown

        cost_by_year[year] = cost
        record(year, exposed)

    years = np.arange(horizon + 1)
    costs = {"cost_undiscounted": float(cost_by_year.sum())}
    for rate_id in DISCOUNT_RATE_IDS:
        rate = p[rate_id]
        costs[f"cost_pv_{rate_id[-1]}pct"] = float(sum(cost_by_year[y] * discount_factor(y, rate)
                                                       for y in years[1:]))
    costs["volunteer_hours"] = volunteer_hours
    costs["trees_planted"] = trees_planted
    costs["volunteer_value"] = volunteer_hours * p.get("VOLUNTEER_HOUR_VALUE", np.nan) if volunteer_hours else 0.0
    return {"metrics": metrics, "per_patch": per_patch, "cost_by_year": cost_by_year, "costs": costs}


def monte_carlo(landscape: Landscape, scenarios: list[Scenario], table: pd.DataFrame | None = None,
                n_runs: int = N_RUNS, horizon: int = HORIZON_YEARS, seed: int = 0) -> dict:
    """Run every scenario n_runs times; run r uses the same parameter draw for every scenario.

    Returns {scenario name: {"metrics": {metric: array (runs, years)}, "costs": DataFrame (runs),
    "per_patch": {metric: float32 array (runs, years, patches)}}}.
    Stops if a needed parameter is blank; warns about placeholders.
    """
    table = load_parameters() if table is None else table
    patch_ids = set(landscape.patches["patch_id"])
    creek_ids = set(landscape.patches.loc[landscape.creek_length_m > 0, "patch_id"])
    trail_ids = set(landscape.trails["trail_id"])
    turf_ids = set(landscape.patches.loc[landscape.patches["habitat_type"].isin(TURF_HABITATS_FOR_CONVERSION), "patch_id"])
    placeholders = set()
    for scenario in scenarios:
        problems = validate_scenario(scenario, patch_ids, creek_ids, trail_ids, horizon, turf_ids)
        if problems:
            raise ValueError("Invalid scenario:\n  - " + "\n  - ".join(problems))
        placeholders |= set(check_parameters(table, needed_parameters(landscape, scenario)))
    if placeholders:
        warnings.warn(f"Results use placeholder parameters: {sorted(placeholders)}", stacklevel=2)

    rng = np.random.default_rng(seed)
    n_patches = len(landscape.patches)
    results = {s.name: {"metrics": {m: np.empty((n_runs, horizon + 1)) for m in METRICS}, "costs": [],
                        "per_patch": {m: np.empty((n_runs, horizon + 1, n_patches), np.float32) for m in PER_PATCH_METRICS}}
               for s in scenarios}
    for r in range(n_runs):
        draw = sample_parameters(table, rng)
        for scenario in scenarios:
            out = run_scenario(landscape, scenario, draw, horizon)
            for m in METRICS:
                results[scenario.name]["metrics"][m][r] = out["metrics"][m]
            for m in PER_PATCH_METRICS:
                results[scenario.name]["per_patch"][m][r] = out["per_patch"][m]
            results[scenario.name]["costs"].append(out["costs"])
    for res in results.values():
        res["costs"] = pd.DataFrame(res["costs"])
    return results


def summarize(results: dict) -> pd.DataFrame:
    """Median and 5th-95th percentile of each metric in each year, per scenario (long table)."""
    rows = []
    for name, res in results.items():
        for metric, runs in res["metrics"].items():
            p5, med, p95 = np.nanpercentile(runs, [5, 50, 95], axis=0)
            for year in range(runs.shape[1]):
                rows.append({"scenario": name, "metric": metric, "year": year,
                             "median": med[year], "p5": p5[year], "p95": p95[year]})
    return pd.DataFrame(rows)


def summarize_costs(results: dict) -> pd.DataFrame:
    """Median and 5th-95th percentile of total cost (undiscounted and at each discount rate), per scenario."""
    rows = []
    for name, res in results.items():
        for column in res["costs"].columns:
            p5, med, p95 = np.nanpercentile(res["costs"][column], [5, 50, 95])
            rows.append({"scenario": name, "cost": column, "median": med, "p5": p5, "p95": p95})
    return pd.DataFrame(rows)


def summarize_patches(results: dict, scenario: str, metric: str) -> np.ndarray:
    """Median of a per-patch metric over runs: array (years, patches)."""
    return np.nanmedian(results[scenario]["per_patch"][metric], axis=0)
