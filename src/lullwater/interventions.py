"""Scenarios: which interventions happen, on which patches or trails, in which years.

Jack chose to build scenarios in the dashboard (2026-11-16). Until the dashboard exists, scenarios are
written here as Python objects; the dashboard will create the same objects.
"""

from dataclasses import dataclass, field

from lullwater.params import load_intervention_ids

# Interventions the simulation knows how to apply. I0 (no action) needs no actions at all.
APPLIED_INTERVENTIONS = {"I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9"}

# Plain-language names and explanations of each intervention (for the dashboard and reports).
INTERVENTION_LABELS = {
    "I1": "Remove invasive plants",
    "I2": "Plant native trees and shrubs",
    "I3": "Stabilize creek banks",
    "I4": "Close trails",
    "I5": "Prescribed burn",
    "I6": "Plant larger nursery trees",
    "I7": "Convert mown turf to native woodland",
    "I8": "Mulch cleared ground",
    "I9": "Goat grazing",
}

# Prescribed burn options (Jack, 2026-12-01): the four intensity classes of Brose & Van Lear (1998) x three seasons.
BURN_LEVELS = {
    "LOW": "Low (litter partly burned, fire <65°C, under 75% of small stems killed above ground)",
    "MEDLOW": "Medium-low (litter fully burned, 65-135°C, 75-100% of small stems killed above ground)",
    "MEDHIGH": "Medium-high (2.5-7.5 cm wood burned, 135-200°C, some midstory trees die, bark scorch)",
    "HIGH": "High (logs partly burned, over 200°C, frequent midstory and occasional overstory deaths)",
}
BURN_SEASONS = {"WINTER": "Winter (dormant season)", "SPRING": "Spring (early growing season)",
                "SUMMER": "Summer (growing season)"}
DEFAULT_BURN = "LOW|WINTER"
OPEN_CANOPY = "OPEN"   # burn option flag: prescription meant to open the canopy (kills some canopy trees)
NO_SHELTERS = "no-shelters"   # option on I2 / I7 planting
TURF_HABITATS_FOR_CONVERSION = {"turf"}
FLOODPLAIN_HABITATS = {"floodplain_forest"}
INTERVENTION_HELP = {
    "I1": "Cut and herbicide-treat invasive plants (mainly Chinese privet and English ivy). Each treatment removes "
          "most of the cover, which then slowly grows back unless treated again. Soil is briefly exposed in "
          "treatment years, so erosion rises that year.",
    "I2": "Plant native seedlings in open ground: ground with no tall trees overhead and no invasive thicket. No "
          "clearing is needed, but clearing invasives first (same or earlier year) frees up more ground. Some "
          "seedlings die; survivors add tree canopy once they reach 10 m. Cost covers plants, labour and yearly "
          "upkeep; choose with or without tree shelters (shelters cost more but more seedlings survive).",
    "I3": "Structural work (e.g. rock or log toes, regrading, live stakes) along the creek where it runs through "
          "the chosen areas. Lowers the erosion risk of those areas.",
    "I4": "Close chosen trails and restore the ground. Removes trampling erosion but reduces walking access. "
          "(No cost data yet, so plans with trail closure cannot be run.)",
    "I5": "A planned, controlled fire. Choose its strength (intensity class) and season. Hotter and growing-season "
          "fires kill more invasive plants outright but also more trees, and burn more of the leaf litter, which "
          "raises erosion until the litter builds back (about 4 years). Privet that is only top-killed resprouts. "
          "Burns leave the tree canopy alone unless you mark the prescription as meant to open the canopy. "
          "Fire spreads poorly in wet floodplain forest, so floodplain burns have a reduced effect. Burning on an "
          "urban campus also needs smoke management and permits, which the model does not cover.",
    "I6": "Plant a chosen number of 2.5-3 inch nursery trees (about 4 m tall) anywhere: no clearing needed. They "
          "reach canopy height sooner than seedlings (about 8 years) and fewer die, but each costs hundreds of dollars.",
    "I7": "Stop mowing a turf area and plant native seedlings in its open ground (Emory goal: cut turf 15%). Once "
          "unmowed, any invasives mapped there can spread like on other open land.",
    "I8": "Spread wood-chip mulch on ground cleared of invasives in the same year, which cuts the extra erosion "
          "from clearing. Must be paired with removal in the same area and year.",
    "I9": "Rent a goat herd to browse invasive shrubs and vines each chosen year. Evidence is weak: the best study "
          "is on a different shrub (multiflora rose) and used herbicide afterwards.",
}


@dataclass(frozen=True)
class Action:
    """One intervention applied to some patches (or trails, for I4) in some years (1 = first year).

    option: burn level and season as "LEVEL|SEASON" for I5; NO_SHELTERS for planting without tree shelters (I2, I7).
    amount: number of trees per area for I6.
    """

    intervention_id: str
    years: tuple[int, ...]
    patch_ids: tuple[str, ...] = ()
    trail_ids: tuple[str, ...] = ()
    option: str = ""
    amount: float = 0.0


@dataclass
class Scenario:
    """A named plan: a list of actions. A scenario with no actions is the no-action baseline (I0)."""

    name: str
    actions: list[Action] = field(default_factory=list)
    description: str = ""

    def interventions(self) -> set[str]:
        """Intervention IDs used by this scenario."""
        return {a.intervention_id for a in self.actions}


BASELINE = Scenario("No action", description="Leave the preserve as it is. Every other plan is compared with this one.")


def validate_scenario(scenario: Scenario, patch_ids: set[str], creek_patch_ids: set[str], trail_ids: set[str],
                      horizon: int, turf_patch_ids: set[str] | None = None) -> list[str]:
    """Check a scenario against the patches, trails and time horizon; return a list of problems (empty = valid)."""
    problems = []
    known = load_intervention_ids()
    for i, action in enumerate(scenario.actions, start=1):
        label = f"{scenario.name}, action {i} ({action.intervention_id})"
        if action.intervention_id not in known:
            problems.append(f"{label}: not in data/interventions.csv")
            continue
        if action.intervention_id not in APPLIED_INTERVENTIONS:
            problems.append(f"{label}: the simulation does not apply this intervention")
        if not action.years:
            problems.append(f"{label}: no years given")
        bad_years = [y for y in action.years if not 1 <= y <= horizon]
        if bad_years:
            problems.append(f"{label}: years {bad_years} outside 1-{horizon}")
        unknown = sorted(set(action.patch_ids) - patch_ids)
        if unknown:
            problems.append(f"{label}: unknown patches {unknown}")
        if action.intervention_id == "I3":
            off_creek = sorted(set(action.patch_ids) - creek_patch_ids)
            if off_creek:
                problems.append(f"{label}: streambank work on patches the creek does not cross {off_creek}")
        if action.intervention_id == "I4":
            if not action.trail_ids:
                problems.append(f"{label}: no trails given")
            unknown_trails = sorted(set(action.trail_ids) - trail_ids)
            if unknown_trails:
                problems.append(f"{label}: unknown trails {unknown_trails}")
        elif not action.patch_ids:
            problems.append(f"{label}: no patches given")
        if action.intervention_id == "I5":
            parts = (action.option or DEFAULT_BURN).split("|")
            level, season = parts[0], parts[1] if len(parts) > 1 else ""
            if level not in BURN_LEVELS or season not in BURN_SEASONS or (len(parts) > 2 and parts[2] != OPEN_CANOPY):
                problems.append(f"{label}: unknown burn level or season '{action.option}'")
        if action.intervention_id == "I6" and action.amount <= 0:
            problems.append(f"{label}: give the number of trees to plant in each area")
        if action.intervention_id == "I7" and turf_patch_ids is not None:
            not_turf = sorted(set(action.patch_ids) - turf_patch_ids)
            if not_turf:
                problems.append(f"{label}: turf conversion only applies to mown turf areas; {not_turf} are not turf")
        if action.intervention_id == "I8":
            cleared_then = {(pid, y) for a in scenario.actions if a.intervention_id == "I1"
                            for pid in a.patch_ids for y in a.years}
            unpaired = sorted({pid for pid in action.patch_ids for y in action.years if (pid, y) not in cleared_then})
            if unpaired:
                problems.append(f"{label}: mulch covers ground cleared that year; add invasive removal for {unpaired} "
                                "in the same years")
    return problems


# Draft starter scenarios (Claude, 2026-11-16) for Jack to review; based on the 2002 plan's recommendations
# (remove privet from the floodplain forest; remove invasives from natural areas; replant after removal).
REMOVAL_YEARS = (1, 2)                          # initial treatment, then a follow-up herbicide treatment a year later
MAINTENANCE_YEARS = (5, 8, 11, 14, 17)          # follow-up treatment every 3 years after that
HEAVY_INFESTATION_PCT = 30.0                    # "heavily infested" = starting invasive cover at least this
BURN_YEARS = (1, 4, 7, 10, 13, 16, 19)          # draft burn cycle: every 3 years
UPLAND_FOREST = {"oak_hardwood", "oak_beech_hardwood", "mixed_forest"}


def starter_scenarios(patches, creek_patch_ids: set[str]) -> list[Scenario]:
    """Draft scenarios: no action, floodplain privet removal (one-off and maintained), heavy-infestation removal,
    removal plus replanting, streambank stabilization, and a combined plan."""
    land = patches[patches["habitat_type"] != "open_water"]
    floodplain = tuple(land.loc[land["habitat_type"] == "floodplain_forest", "patch_id"])
    heavy = tuple(land.loc[land["invasive_cover_pct"] >= HEAVY_INFESTATION_PCT, "patch_id"])
    creek = tuple(sorted(creek_patch_ids))
    upland = tuple(land.loc[land["habitat_type"].isin(UPLAND_FOREST), "patch_id"])
    turf = tuple(land.loc[land["habitat_type"].isin(TURF_HABITATS_FOR_CONVERSION), "patch_id"])
    maintained = REMOVAL_YEARS + MAINTENANCE_YEARS
    remove_floodplain = Action("I1", maintained, patch_ids=floodplain)
    replant_floodplain = Action("I2", (2,), patch_ids=floodplain)
    stabilize = Action("I3", (1,), patch_ids=creek)
    plans = [
        BASELINE,
        Scenario("Clear floodplain invasives once", [Action("I1", REMOVAL_YEARS, patch_ids=floodplain)],
                 "Remove privet and ivy from the floodplain forest along the creek, with one follow-up treatment "
                 "the next year, then leave it."),
        Scenario("Clear floodplain invasives + upkeep", [remove_floodplain],
                 "Same floodplain clearing, then re-treat every 3 years to keep regrowth down."),
        Scenario("Clear all heavily invaded areas + upkeep", [Action("I1", maintained, patch_ids=heavy)],
                 f"Clear every area where invasives covered at least {HEAVY_INFESTATION_PCT:.0f}% at the start "
                 "(floodplain and upland), re-treating every 3 years."),
        Scenario("Clear floodplain + replant natives", [remove_floodplain, replant_floodplain],
                 "Floodplain clearing with upkeep, plus planting native seedlings in the cleared floodplain."),
        Scenario("Stabilize creek banks", [stabilize],
                 "Structural bank repair wherever the creek runs through the preserve; no invasive work."),
        Scenario("Full floodplain restoration", [remove_floodplain, replant_floodplain, stabilize],
                 "Everything along the creek: clearing with upkeep, replanting, and bank repair."),
        Scenario("Prescribed burns in upland forest", [Action("I5", BURN_YEARS, upland, option=DEFAULT_BURN)],
                 "Low-intensity winter burns every 3 years in the oak, oak-beech and mixed upland forest; no "
                 "invasive removal. Draft added 2026-12-01."),
        Scenario("Turn lawns into native woodland", [Action("I7", (1,), turf)],
                 "Stop mowing the mown turf areas and plant native seedlings with tree shelters. Draft added "
                 "2026-12-01."),
    ]
    # Leave out any ready-made plan with nothing to act on (e.g. no turf areas).
    return [pl for pl in plans if all(a.patch_ids or a.trail_ids for a in pl.actions)]


def patch_groups(patches, creek_patch_ids: set[str]) -> dict[str, tuple[str, ...]]:
    """Named groups of land patches for quick selection: all land, floodplain, creek-side, heavily infested."""
    land = patches[patches["habitat_type"] != "open_water"]
    return {
        "Every land area": tuple(land["patch_id"]),
        "Floodplain forest": tuple(land.loc[land["habitat_type"] == "floodplain_forest", "patch_id"]),
        "Areas the creek runs through": tuple(sorted(creek_patch_ids)),
        f"Heavily invaded (≥{HEAVY_INFESTATION_PCT:.0f}% at start)":
            tuple(land.loc[land["invasive_cover_pct"] >= HEAVY_INFESTATION_PCT, "patch_id"]),
    }
