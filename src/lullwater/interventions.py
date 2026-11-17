"""Scenarios: which interventions happen, on which patches or trails, in which years.

Jack chose to build scenarios in the dashboard (2026-11-16). Until the dashboard exists, scenarios are
written here as Python objects; the dashboard will create the same objects.
"""

from dataclasses import dataclass, field

from lullwater.params import load_intervention_ids

# Interventions the simulation knows how to apply. I0 (no action) needs no actions at all.
APPLIED_INTERVENTIONS = {"I1", "I2", "I3", "I4"}

# Plain-language names and explanations of each intervention (for the dashboard and reports).
INTERVENTION_LABELS = {
    "I1": "Remove invasive plants",
    "I2": "Plant native trees and shrubs",
    "I3": "Stabilize creek banks",
    "I4": "Close trails",
}
INTERVENTION_HELP = {
    "I1": "Cut and herbicide-treat invasive plants (mainly Chinese privet and English ivy). Each treatment removes "
          "most of the cover, which then slowly grows back unless treated again. Soil is briefly exposed in "
          "treatment years, so erosion rises that year.",
    "I2": "Plant native seedlings on the ground cleared of invasives (so the area must be cleared first, in the same "
          "or an earlier year). Some die; survivors start adding tree canopy once they reach canopy height. Cost "
          "covers plants, labour, protection and yearly upkeep for the cleared part of each area only.",
    "I3": "Structural work (e.g. rock or log toes, regrading, live stakes) along the creek where it runs through "
          "the chosen areas. Lowers the erosion risk of those areas.",
    "I4": "Close chosen trails and restore the ground. Removes trampling erosion but reduces walking access. "
          "(No cost data yet, so plans with trail closure cannot be run.)",
}


@dataclass(frozen=True)
class Action:
    """One intervention applied to some patches (I1-I3) or trails (I4) in some years (1 = first year)."""

    intervention_id: str
    years: tuple[int, ...]
    patch_ids: tuple[str, ...] = ()
    trail_ids: tuple[str, ...] = ()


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
                      horizon: int) -> list[str]:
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
        if action.intervention_id == "I2" and action.years:
            cleared = {pid for a in scenario.actions if a.intervention_id == "I1" and a.years
                       and min(a.years) <= min(action.years) for pid in a.patch_ids}
            not_cleared = sorted(set(action.patch_ids) - cleared)
            if not_cleared:
                problems.append(f"{label}: planting only covers ground cleared of invasives; clear {not_cleared} "
                                "in the same or an earlier year")
    return problems


# Draft starter scenarios (Claude, 2026-11-16) for Jack to review; based on the 2002 plan's recommendations
# (remove privet from the floodplain forest; remove invasives from natural areas; replant after removal).
REMOVAL_YEARS = (1, 2)                          # initial treatment, then a follow-up herbicide treatment a year later
MAINTENANCE_YEARS = (5, 8, 11, 14, 17)          # follow-up treatment every 3 years after that
HEAVY_INFESTATION_PCT = 30.0                    # "heavily infested" = starting invasive cover at least this


def starter_scenarios(patches, creek_patch_ids: set[str]) -> list[Scenario]:
    """Draft scenarios: no action, floodplain privet removal (one-off and maintained), heavy-infestation removal,
    removal plus replanting, streambank stabilization, and a combined plan."""
    land = patches[patches["habitat_type"] != "open_water"]
    floodplain = tuple(land.loc[land["habitat_type"] == "floodplain_forest", "patch_id"])
    heavy = tuple(land.loc[land["invasive_cover_pct"] >= HEAVY_INFESTATION_PCT, "patch_id"])
    creek = tuple(sorted(creek_patch_ids))
    maintained = REMOVAL_YEARS + MAINTENANCE_YEARS
    remove_floodplain = Action("I1", maintained, patch_ids=floodplain)
    replant_floodplain = Action("I2", (2,), patch_ids=floodplain)
    stabilize = Action("I3", (1,), patch_ids=creek)
    return [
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
    ]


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
