"""Scenarios: which interventions happen, on which patches or trails, in which years.

Jack chose to build scenarios in the dashboard (2026-11-16). Until the dashboard exists, scenarios are
written here as Python objects; the dashboard will create the same objects.
"""

from dataclasses import dataclass, field

from lullwater.params import load_intervention_ids

# Interventions the simulation knows how to apply. I0 (no action) needs no actions at all.
APPLIED_INTERVENTIONS = {"I1", "I2", "I3", "I4"}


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

    def interventions(self) -> set[str]:
        """Intervention IDs used by this scenario."""
        return {a.intervention_id for a in self.actions}


BASELINE = Scenario("I0 No action")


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
    return problems
