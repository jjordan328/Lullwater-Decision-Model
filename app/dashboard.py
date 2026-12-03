"""Lullwater Preserve decision-support dashboard: pick or design management plans, run the model, compare results.

Run: uv run streamlit run app/dashboard.py
"""

import hashlib
import json
import os
import warnings
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from lullwater.compare import (BENEFIT_WORDS, COST_COLUMNS, METRIC_HELP, METRIC_LABELS, METRIC_UNITS, PER_DOLLARS,
                               benefit_table, best_by_metric, overlapping_groups, rank_by_metric, weighted_scores)
from lullwater.interventions import (BASELINE, BURN_LEVELS, BURN_SEASONS, FLOODPLAIN_HABITATS, INTERVENTION_HELP,
                                     INTERVENTION_LABELS, NO_SHELTERS, OPEN_CANOPY, TURF_HABITATS_FOR_CONVERSION, Action,
                                     Scenario, patch_groups, starter_scenarios, validate_scenario)
from lullwater.assumption_sets import (BASELINE_NAME, apply_set, check_overrides, delete_set, list_sets, load_set,
                                       save_set)
from lullwater.goals import canopy_change, forest_acres, forest_cleared, load_goals, turf_acres
from lullwater.params import load_parameters, placeholder_ids
from lullwater.sensitivity import one_at_a_time, ranking_changes, tornado
from lullwater.simulate import (HORIZON_YEARS, MissingParameters, load_landscape, monte_carlo, summarize, summarize_costs,
                                summarize_patches)

st.set_page_config(page_title="Lullwater plan comparison", layout="wide")

DEFAULT_RUNS = 200


def model_version() -> str:
    """Fingerprint of the model code and data files; part of every cached-run key.

    Streamlit only resets a cached function when that function's own code changes, so without this a push that
    changes the model (e.g. adds a measure) keeps serving runs made by the old model.
    """
    import lullwater
    from lullwater.db import find_project_root
    files = sorted(Path(lullwater.__file__).parent.glob("*.py")) + sorted((find_project_root() / "data").glob("*.csv"))
    digest = hashlib.sha256()
    for f in files:
        digest.update(f.name.encode()); digest.update(f.read_bytes())
    return digest.hexdigest()[:12]


MODEL_VERSION = model_version()


def reload_model_if_changed() -> bool:
    """Reload the lullwater model modules if their files changed since this server process loaded them.

    Streamlit Community Cloud pulls a push into the running process: this script is re-read on every run, but
    modules it imports stay in memory, so the page could run new dashboard code against the old model. Returns
    True if modules were reloaded (the caller then clears caches and reruns the page).
    """
    import importlib
    import sys
    import lullwater
    if getattr(lullwater, "loaded_version", None) == MODEL_VERSION:
        return False
    names = sorted(n for n in sys.modules if n.startswith("lullwater."))
    for _ in range(2):  # second pass re-binds names one module imports from another reloaded earlier
        for name in names:
            importlib.reload(sys.modules[name])
    lullwater.loaded_version = MODEL_VERSION
    return True
BASE_LABEL = "(all inputs at best guess)"
PALETTE = ["#e45756", "#4c9be8", "#f2a541", "#54a24b", "#b279a2", "#eeca3b", "#ff9da6", "#72b7b2"]
RATE_LABELS = {"3%": "3% (standard)", "7%": "7% (stricter)"}
UPLOADED = "Loaded from file: "


def read_only() -> bool:
    """True on the public hosted app: visitors cannot save or delete shared assumption sets.
    Turned on with the environment variable or Streamlit secret LULLWATER_READ_ONLY = "1"."""
    if os.environ.get("LULLWATER_READ_ONLY") == "1":
        return True
    try:
        return str(st.secrets.get("LULLWATER_READ_ONLY", "")) == "1"
    except Exception:  # no secrets file when running locally
        return False


def speed() -> float:
    """Seconds per plan per run: about 0.015 on a laptop; the free hosted server is about 4x slower (measured)."""
    return 0.065 if read_only() else 0.015


NOTICE = ("**Draft student research model** (Emory University). Not official Emory guidance; inputs are still "
          "under review.")
CREDITS = ("Data: Emory University, Lullwater Comprehensive Management Plan (2002), Maps 7 and 8; USGS 3D Elevation "
           "Program lidar and elevation; USDA NRCS SSURGO soils; USFS / MRLC Tree Canopy Cover; USGS National "
           "Hydrography Dataset; iNaturalist observations; map data © OpenStreetMap contributors (ODbL). "
           "Sources for every model input are listed under Model inputs.")


# ---------- data and labels ----------

@st.cache_resource
def landscape():
    """Patches, trails and creek lengths, loaded once."""
    return load_landscape()


@st.cache_resource
def habitat_names() -> dict[str, str]:
    """Plain habitat name for each habitat code (from data/habitat_types.csv, without the Map 7 reference)."""
    from lullwater.db import HABITAT_TYPES_PATH
    table = pd.read_csv(HABITAT_TYPES_PATH)
    return {r.habitat_type: r.description.split(" (")[0].split(";")[0] for r in table.itertuples()}


@st.cache_resource
def parameter_names() -> dict[str, str]:
    """Plain description (first line) and unit for each parameter ID."""
    table = load_parameters()
    return {r.param_id: f"{str(r.description).splitlines()[0].split(';')[0]} ({r.unit})" for r in table.itertuples()}


def creek_ids() -> set[str]:
    """Areas (patches) the creek runs through."""
    land = landscape()
    return set(land.patches.loc[land.creek_length_m > 0, "patch_id"])


def starter_names() -> set[str]:
    """Names of the ready-made plans."""
    return {s.name for s in starter_scenarios(landscape().patches, creek_ids())}


def years_text(years: tuple[int, ...]) -> str:
    """'year 1' / 'years 1 and 2' / 'years 1, 2, 5 and 8'."""
    if len(years) == 1:
        return f"year {years[0]}"
    return "years " + ", ".join(map(str, years[:-1])) + f" and {years[-1]}"


def areas_text(patch_ids: tuple[str, ...]) -> str:
    """'3 floodplain forest areas (P01, P03, P11)' or '9 areas (...)' when habitats are mixed."""
    habitats = set(landscape().patches.set_index("patch_id").loc[list(patch_ids), "habitat_type"])
    kind = habitat_names().get(next(iter(habitats)), "").lower() + " " if len(habitats) == 1 else ""
    noun = "area" if len(patch_ids) == 1 else "areas"
    return f"{len(patch_ids)} {kind}{noun} ({', '.join(patch_ids)})"


def trail_label(trail_id: str) -> str:
    """Trail name (or 'unnamed trail') with its length."""
    row = landscape().trails.set_index("trail_id").loc[trail_id]
    name = row["name"] if isinstance(row["name"], str) else "Unnamed trail"
    return f"{name} ({row['length_m']:.0f} m, {trail_id})"


def option_text(action: Action) -> str:
    """Extra detail for actions with options: burn strength and season, shelters, number of trees."""
    if action.intervention_id == "I5":
        parts = (action.option or "LOW|WINTER").split("|")
        text = f"{BURN_LEVELS[parts[0]].split(' (')[0].lower()} intensity, {BURN_SEASONS[parts[1]].split(' (')[0].lower()}"
        return f" ({text}{', meant to open the canopy' if len(parts) > 2 else ''})"
    if action.intervention_id in ("I2", "I7"):
        return " (without tree shelters)" if action.option == NO_SHELTERS else " (with tree shelters)"
    if action.intervention_id == "I6":
        return f" ({action.amount:g} trees per area)"
    return ""


def describe(action: Action) -> str:
    """One action in words, e.g. 'Remove invasive plants in 3 floodplain forest areas (...) in years 1 and 2'."""
    where = (f"on {len(action.trail_ids)} trail(s): " + ", ".join(trail_label(t) for t in action.trail_ids)
             if action.trail_ids else f"in {areas_text(action.patch_ids)}")
    return f"{INTERVENTION_LABELS[action.intervention_id]}{option_text(action)} {where} in {years_text(action.years)}"


def turf_ids() -> set[str]:
    """Mown turf areas (the only ones turf conversion applies to)."""
    p = landscape().patches
    return set(p.loc[p["habitat_type"].isin(TURF_HABITATS_FOR_CONVERSION), "patch_id"])


def check_plan(actions: list[Action]) -> list[str]:
    """Problems with a draft plan, in plain words (empty = ready to save)."""
    land = landscape()
    return validate_scenario(Scenario("draft", list(actions)), set(land.patches["patch_id"]), creek_ids(),
                             set(land.trails["trail_id"]), HORIZON_YEARS, turf_ids())


def money(value: float) -> str:
    """$12,345 (or — for missing)."""
    return "—" if pd.isna(value) else f"${value:,.0f}"


# ---------- running the model ----------

def scenario_key(scenario: Scenario) -> tuple:
    """Hashable description of a plan (for caching)."""
    return (scenario.name, tuple((a.intervention_id, a.years, a.patch_ids, a.trail_ids, a.option, a.amount)
                                 for a in scenario.actions))


def scenario_from_key(key: tuple) -> Scenario:
    """Rebuild a plan from scenario_key()."""
    name, actions = key
    return Scenario(name, [Action(*a) for a in actions])


def table_with(overrides: tuple) -> pd.DataFrame:
    """The sourced parameter table with changed values swapped in (overrides = ((param_id, (low, mid, high)), ...))."""
    return apply_set(load_parameters(), {pid: list(v) for pid, v in overrides}, "dashboard edits")


def run(keys: tuple, n_runs: int, seed: int, overrides: tuple = ()) -> tuple[dict, list[str]]:
    """Monte Carlo for the given plans and assumptions; returns results and any placeholder warnings."""
    return _run(MODEL_VERSION, keys, n_runs, seed, overrides)


@st.cache_data(show_spinner=False)
def _run(version: str, keys: tuple, n_runs: int, seed: int, overrides: tuple) -> tuple[dict, list[str]]:
    """Cached Monte Carlo; `version` (the model fingerprint) makes a model change start a fresh cache."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        results = monte_carlo(landscape(), [scenario_from_key(k) for k in keys], table=table_with(overrides),
                              n_runs=n_runs, seed=seed)
    return results, [str(w.message) for w in caught]


def run_sensitivity(keys: tuple, weights: tuple, rate: str, overrides: tuple = ()) -> pd.DataFrame:
    """One-at-a-time sensitivity of the overall ranking for the given plans, weights, rate and assumptions."""
    return _run_sensitivity(MODEL_VERSION, keys, weights, rate, overrides)


@st.cache_data(show_spinner=False)
def _run_sensitivity(version: str, keys: tuple, weights: tuple, rate: str, overrides: tuple) -> pd.DataFrame:
    """Cached sensitivity run, keyed on the model fingerprint."""
    return one_at_a_time(landscape(), [scenario_from_key(k) for k in keys], dict(weights), rate,
                         table=table_with(overrides))


# ---------- charts ----------

def patch_map(highlight: set[str]) -> dict:
    """Map of the areas with their IDs; highlighted areas are dark green."""
    patches = landscape().patches.to_crs("EPSG:4326").copy()
    patches["habitat"] = patches["habitat_type"].map(habitat_names())
    features = json.loads(patches[["patch_id", "habitat", "invasive_cover_pct", "canopy_cover_pct",
                                   "geometry"]].to_json())["features"]
    for f in features:
        f["properties"]["selected"] = f["properties"]["patch_id"] in highlight
    points = patches.representative_point()
    labels = [{"patch_id": pid, "lon": p.x, "lat": p.y} for pid, p in zip(patches["patch_id"], points)]
    return {
        "projection": {"type": "mercator"},
        "layer": [
            {"data": {"values": features, "format": {"type": "json"}},
             "mark": {"type": "geoshape", "stroke": "#444", "strokeWidth": 0.6},
             "encoding": {"color": {"field": "properties.selected", "type": "nominal",
                                    "scale": {"domain": [False, True], "range": ["#dfe9d8", "#3b7d3b"]}, "legend": None},
                          "tooltip": [{"field": "properties.patch_id", "title": "Area"},
                                      {"field": "properties.habitat", "title": "Habitat"},
                                      {"field": "properties.invasive_cover_pct", "title": "Invasive cover today (%)",
                                       "format": ".0f"},
                                      {"field": "properties.canopy_cover_pct", "title": "Tree canopy today (%)",
                                       "format": ".0f"}]}},
            {"data": {"values": labels}, "mark": {"type": "text", "fontSize": 9},
             "encoding": {"longitude": {"field": "lon", "type": "quantitative"},
                          "latitude": {"field": "lat", "type": "quantitative"}, "text": {"field": "patch_id"}}},
        ],
    }


AXIS_FORMAT = {"invasive_pct": ".0f", "canopy_pct": ".0f", "erosion_index": ".3f", "creek_canopy_pct": ".0f",
               "carbon_stored_t": ",.0f", "carbon_uptake_t": ",.0f", "open_trail_m": ",.0f"}
# Measures whose ranking weight starts at 0 (carbon: Jack, 2026-12-02, so existing rankings are unchanged by default).
ZERO_WEIGHT_DEFAULT = {"open_trail_m", "carbon_stored_t", "carbon_uptake_t"}


def band_chart(summary: pd.DataFrame, metric: str, groups: list[list[str]],
               show_bands: bool = True) -> tuple[dict, dict[str, str]]:
    """Median line and likely range (5th-95th percentile band) per plan; plans with identical results share a line."""
    data = summary[summary["metric"] == metric].copy()
    for group in groups:
        data = data[~data["scenario"].isin(group[1:])]
        data.loc[data["scenario"] == group[0], "scenario"] = " = ".join(group)
    domain = list(dict.fromkeys(data["scenario"]))
    palette = iter(PALETTE)
    colors = ["#9a9a9a" if name.split(" = ")[0] == BASELINE.name or BASELINE.name in name.split(" = ")
              else next(palette, "#888888") for name in domain]
    color = {"field": "scenario", "type": "nominal", "title": "Plan", "scale": {"domain": domain, "range": colors},
             "legend": None}
    y_title = f"{METRIC_LABELS[metric]} ({METRIC_UNITS[metric]})"
    return {
        "data": {"values": data.to_dict("records")},
        "layer": [
            {"mark": {"type": "area", "opacity": 0.12 if show_bands else 0},
             "encoding": {"x": {"field": "year", "type": "quantitative", "title": "Years from now"},
                          "y": {"field": "p5", "type": "quantitative", "title": y_title, "scale": {"zero": False},
                                "axis": {"format": AXIS_FORMAT[metric]}},
                          "y2": {"field": "p95"}, "color": {**color, "legend": None}}},
            {"mark": {"type": "line", "strokeWidth": 2.5},
             "encoding": {"x": {"field": "year", "type": "quantitative"}, "y": {"field": "median", "type": "quantitative"},
                          "color": color,
                          "tooltip": [{"field": "scenario", "title": "Plan"}, {"field": "year", "title": "Year"},
                                      {"field": "median", "title": "Most likely", "format": ".2f"},
                                      {"field": "p5", "title": "Low end", "format": ".2f"},
                                      {"field": "p95", "title": "High end", "format": ".2f"}]}},
        ],
    }, dict(zip(domain, colors))


def tornado_chart(table: pd.DataFrame, measure_label: str) -> dict:
    """Bars from the best-guess result to the result with each input at its low and high value."""
    rows = [{"input": r.label, "setting": f"input at its {setting}", "value": getattr(r, f"at_{setting}"),
             "base": r.base} for r in table.itertuples() for setting in ("low", "high")]
    return {
        "data": {"values": rows}, "height": {"step": 30},
        "layer": [
            {"mark": {"type": "bar", "height": 16},
             "encoding": {"y": {"field": "input", "type": "nominal", "sort": list(table["label"]), "title": None,
                                "axis": {"labelLimit": 380}},
                          "x": {"field": "value", "type": "quantitative", "title": measure_label,
                                "scale": {"zero": False}},
                          "x2": {"field": "base"},
                          "color": {"field": "setting", "type": "nominal", "title": None,
                                    "scale": {"domain": ["input at its low", "input at its high"],
                                              "range": ["#4c78a8", "#e45756"]},
                                    "legend": {"orient": "bottom"}},
                          "tooltip": [{"field": "input", "title": "Input"}, {"field": "setting", "title": "Setting"},
                                      {"field": "value", "title": "Result", "format": ".4f"},
                                      {"field": "base", "title": "Best guess", "format": ".4f"}]}},
            {"mark": {"type": "rule", "strokeDash": [4, 3]}, "encoding": {"x": {"aggregate": "mean", "field": "base"}}},
        ],
    }


# ---------- page sections ----------

def init_state():
    """Load the ready-made plans and an empty draft on first visit."""
    if "scenarios" not in st.session_state:
        st.session_state.scenarios = {s.name: s for s in starter_scenarios(landscape().patches, creek_ids())}
        st.session_state.draft = []
        st.session_state.results = None


PACKAGES = {
    "Clear invasives and keep them clear": "Removal in the start year, a follow-up the next year, then every 3 years.",
    "Clear invasives, mulch, and replant natives": "As above, with mulch in the clearing years and native seedlings "
                                                   "planted the year after the first clearing.",
    "Prescribed burns on a cycle": "A burn of your chosen strength and season, repeated every few years.",
    "Turn mown lawn into native woodland": "Stop mowing the chosen turf areas and plant native seedlings.",
}


def year_picker(sb, key: str, default_every: int = 0) -> tuple[int, ...]:
    """'Once', 'every N years from year X' or hand-picked years."""
    how = sb.radio("When", ["Once", "Repeat", "Pick years"], horizontal=True, key=f"when_{key}",
                   index=1 if default_every else 0)
    if how == "Pick years":
        return tuple(sorted(sb.multiselect("Years from now", list(range(1, HORIZON_YEARS + 1)), default=[1],
                                           key=f"years_{key}")))
    c1, c2 = sb.columns(2)
    start = c1.number_input("Start year", 1, HORIZON_YEARS, 1, key=f"start_{key}")
    if how == "Once":
        return (int(start),)
    every = c2.number_input("Every N years", 1, 10, default_every or 3, key=f"every_{key}")
    return tuple(range(int(start), HORIZON_YEARS + 1, int(every)))


def burn_controls(sb, key: str, patch_ids: tuple[str, ...]) -> str:
    """Burn strength, season and canopy-opening choice; warns about floodplain areas."""
    level = sb.selectbox("Burn strength", list(BURN_LEVELS), format_func=lambda k: BURN_LEVELS[k], key=f"level_{key}")
    season = sb.selectbox("Season", list(BURN_SEASONS), format_func=BURN_SEASONS.get, key=f"season_{key}")
    opens = sb.checkbox("Prescription is meant to open the canopy (kills some canopy trees)", key=f"open_{key}")
    habitat = landscape().patches.set_index("patch_id")["habitat_type"]
    wet = [p for p in patch_ids if habitat.get(p) in FLOODPLAIN_HABITATS]
    if wet:
        sb.warning(f"Fire spreads poorly in floodplain forest ({', '.join(wet)}): burns there are modelled as "
                   "reaching about 63% of the area (Cash 2019).")
    return f"{level}|{season}" + (f"|{OPEN_CANOPY}" if opens else "")


def area_picker(sb, key: str, allowed: list[str]) -> tuple[str, ...]:
    """Quick-pick group plus area multiselect (labelled with habitat)."""
    land = landscape()
    groups = {k: v for k, v in patch_groups(land.patches, creek_ids()).items() if set(v) <= set(allowed)}
    group = sb.selectbox("Where: quick pick", ["Choose areas myself"] + list(groups), key=f"group_{key}")
    habitat = land.patches.set_index("patch_id")["habitat_type"].map(habitat_names())
    return tuple(sb.multiselect("Where: areas (see the map)", allowed, default=list(groups.get(group, ())),
                                format_func=lambda p: f"{p} · {habitat[p]}", key=f"patches_{key}_{group}"))


def package_actions(name: str, areas: tuple[str, ...], start: int, burn: str, every: int, shelters: bool) -> list[Action]:
    """The steps a ready-made package adds."""
    keep = tuple(sorted({start, start + 1} | set(range(start + 4, HORIZON_YEARS + 1, 3))))
    keep = tuple(y for y in keep if y <= HORIZON_YEARS)
    plant_option = "" if shelters else NO_SHELTERS
    if name == "Clear invasives and keep them clear":
        return [Action("I1", keep, areas)]
    if name == "Clear invasives, mulch, and replant natives":
        steps = [Action("I1", keep, areas), Action("I8", tuple(y for y in (start, start + 1) if y <= HORIZON_YEARS), areas)]
        if start + 1 <= HORIZON_YEARS:
            steps.append(Action("I2", (start + 1,), areas, option=plant_option))
        return steps
    if name == "Prescribed burns on a cycle":
        return [Action("I5", tuple(range(start, HORIZON_YEARS + 1, every)), areas, option=burn)]
    return [Action("I7", (start,), areas, option=plant_option)]


def plan_builder():
    """Sidebar: design a custom plan from single steps or ready-made packages, with a live plan check."""
    land = landscape()
    sb = st.sidebar
    sb.header("Design your own plan")
    sb.caption("Add steps (what, where, when), check the plan, name it and save it. It then appears in the list "
               "of plans to compare. Steps don't need to follow any order: planting needs no clearing first.")
    mode = sb.radio("Add", ["One step", "A ready-made package"], horizontal=True)
    all_land = list(land.patches.loc[land.land, "patch_id"])
    picked: tuple[str, ...] = ()
    if mode == "One step":
        intervention = sb.selectbox("What to do", list(INTERVENTION_LABELS), format_func=INTERVENTION_LABELS.get)
        sb.caption(INTERVENTION_HELP[intervention])
        option, amount, trail_ids = "", 0.0, ()
        if intervention == "I4":
            trail_ids = tuple(sb.multiselect("Which trails", list(land.trails["trail_id"]), format_func=trail_label))
        else:
            allowed = (sorted(creek_ids()) if intervention == "I3" else
                       sorted(turf_ids()) if intervention == "I7" else all_land)
            picked = area_picker(sb, intervention, allowed)
        if intervention == "I5":
            option = burn_controls(sb, "step", picked)
        if intervention in ("I2", "I7") and not sb.checkbox("Use tree shelters", value=True, key="shelters_step"):
            option = NO_SHELTERS
        if intervention == "I6":
            amount = float(sb.number_input("Trees to plant in each area", 1, 500, 5))
        years = year_picker(sb, intervention, 3 if intervention in ("I5", "I9") else 0)
        ready = (picked or trail_ids) and years
        if sb.button("Add this step", disabled=not ready, type="primary"):
            st.session_state.draft.append(Action(intervention, years, picked, trail_ids, option, amount))
            st.rerun()
    else:
        package = sb.selectbox("Package", list(PACKAGES))
        sb.caption(PACKAGES[package])
        allowed = sorted(turf_ids()) if package.startswith("Turn mown") else all_land
        picked = area_picker(sb, "package", allowed)
        start = int(sb.number_input("Start year", 1, HORIZON_YEARS, 1, key="pkg_start"))
        burn, every, shelters = "", 3, True
        if package == "Prescribed burns on a cycle":
            burn = burn_controls(sb, "package", picked)
            every = int(sb.number_input("Burn every N years", 1, 10, 3, key="pkg_every"))
        if package in ("Clear invasives, mulch, and replant natives", "Turn mown lawn into native woodland"):
            shelters = sb.checkbox("Use tree shelters", value=True, key="shelters_pkg")
        if sb.button("Add this package", disabled=not picked, type="primary"):
            st.session_state.draft.extend(package_actions(package, picked, start, burn, every, shelters))
            st.rerun()

    if st.session_state.draft:
        sb.markdown("**Your plan so far**")
        for i, a in enumerate(st.session_state.draft, start=1):
            sb.caption(f"{i}. {describe(a)}")
        problems = check_plan(st.session_state.draft)
        if problems:
            sb.warning("Before saving, fix:\n\n" + "\n".join(f"- {p.split(': ', 1)[-1]}" for p in problems))
        else:
            sb.success("Plan check: ready to save.")
        custom = len([n for n in st.session_state.scenarios if n not in starter_names()])
        name = sb.text_input("Plan name", value=f"My plan {custom + 1}")
        description = sb.text_input("Short description (optional)")
        col1, col2, col3 = sb.columns(3)
        if col1.button("Save", disabled=bool(problems)):
            scenario = Scenario(name.strip(), list(st.session_state.draft), description.strip())
            if not scenario.name or scenario.name in st.session_state.scenarios:
                sb.error("Give the plan a new name that isn't already used.")
            else:
                st.session_state.scenarios[scenario.name] = scenario
                st.session_state.draft = []
                st.rerun()
        if col2.button("Undo"):
            st.session_state.draft.pop()
            st.rerun()
        if col3.button("Clear"):
            st.session_state.draft = []
            st.rerun()
    return set().union(*[a.patch_ids for a in st.session_state.draft]) if st.session_state.draft else set(picked)


def plan_picker() -> list[str]:
    """Step 1: tick the plans to compare; each shows its description and steps."""
    st.subheader("1. Choose plans to compare")
    st.caption("Tick the plans you want to compare (none are ticked to start). Every plan is compared with "
               "**No action** (leaving the preserve as it is), which is always included.")
    chosen = []
    custom = [n for n in st.session_state.scenarios if n not in starter_names()]
    cols = st.columns(2)
    names = [n for n in st.session_state.scenarios if n != BASELINE.name]
    for i, name in enumerate(names):
        scenario = st.session_state.scenarios[name]
        with cols[i % 2].container(border=True):
            st.markdown(f"#### {name}" + ("  \n*your plan*" if name in custom else ""))
            # Ready-made plans start unticked (Jack, 2026-12-03); a plan the user built starts ticked.
            if st.checkbox("Include in comparison", value=name in custom, key=f"pick_{name}"):
                chosen.append(name)
            if scenario.description:
                st.markdown(scenario.description)
            for a in scenario.actions:
                st.caption("• " + describe(a))
            if name in custom and st.button("Delete this plan", key=f"del_{name}"):
                del st.session_state.scenarios[name]
                st.rerun()
    return chosen


def same(a, b) -> bool:
    """Equal numbers, or both missing."""
    return (pd.isna(a) and pd.isna(b)) or (not pd.isna(a) and not pd.isna(b) and abs(float(a) - float(b)) < 1e-12)


def assumptions_section() -> tuple[str, tuple]:
    """Step 2: choose a saved assumption set, view and adjust inputs, save changes as a named set.
    Returns a label for the assumptions in use and the changed values."""
    st.subheader("2. Check the model's assumptions")
    st.caption("Every model input has a low, best-guess and high value from a cited source (data/parameters.csv). "
               "You can try other values here and save them as a named set; the sourced table itself never changes.")
    locked = read_only()
    if "aset_pending" in st.session_state:
        st.session_state.aset = st.session_state.pop("aset_pending")
    uploaded = st.session_state.get("uploaded_set")
    sets = [BASELINE_NAME] + list_sets() + ([UPLOADED + uploaded["name"]] if uploaded else [])
    if st.session_state.get("aset") not in sets:
        st.session_state.aset = BASELINE_NAME
    choice = st.selectbox("Assumption set to use", sets, key="aset")
    base = load_parameters()
    if choice == BASELINE_NAME:
        info = None
    elif choice.startswith(UPLOADED):
        info = uploaded
    else:
        info = load_set(choice)
    saved = {} if info is None else info["overrides"]
    if saved:
        st.caption(f"Saved {info.get('saved', '')}. {info.get('note') or ''} "
                   f"Changes {len(saved)} input(s) from the sourced values.")
    current = apply_set(base, saved, choice) if saved else base
    names = parameter_names()
    with st.expander("View and adjust assumptions", expanded=False):
        view = pd.DataFrame({"Input": current["param_id"].map(names), "Low": current["low"].astype(float),
                             "Best guess": current["mid"].astype(float), "High": current["high"].astype(float),
                             "Source type": current["source_type"], "Code": current["param_id"]})
        edited = st.data_editor(view, key=f"editor_{choice}", hide_index=True, width="stretch",
                                disabled=["Input", "Source type", "Code"],
                                column_config={c: st.column_config.NumberColumn(c, format="%.4g")
                                               for c in ("Low", "Best guess", "High")})
        overrides = {}
        sourced = base.set_index("param_id")
        for r in edited.itertuples(index=False):
            new = (r.Low, r._2, r.High)
            old = tuple(sourced.loc[r.Code, c] for c in ("low", "mid", "high"))
            if not all(same(a, b) for a, b in zip(new, old)):
                overrides[r.Code] = new
        problems = check_overrides(base, overrides)
        if problems:
            st.error("Fix these before running or saving:\n\n" + "\n".join(f"- {p}" for p in problems))
        if overrides:
            st.markdown(f"**{len(overrides)} input(s) differ from the sourced values**")
            st.dataframe(pd.DataFrame([{"Input": names.get(pid, pid),
                                        "Sourced (low / best / high)": " / ".join(f"{float(v):.4g}" for v in sourced.loc[pid, ["low", "mid", "high"]]
                                                                                   if not pd.isna(v)) or "blank",
                                        "Now (low / best / high)": " / ".join(f"{float(v):.4g}" for v in vals)}
                                       for pid, vals in overrides.items()]), hide_index=True, width="stretch")
        default_name = "" if info is None else info["name"]
        c1, c2 = st.columns([2, 3])
        new_name = c1.text_input("Name for these values", value=default_name)
        note = c2.text_input("Note (optional)", value="" if info is None else info.get("note", ""))
        b1, b2, b3 = st.columns(3)
        payload = json.dumps({"name": new_name.strip() or "My assumptions", "saved": date.today().isoformat(),
                              "note": note, "overrides": {k: [float(x) for x in v] for k, v in overrides.items()}},
                             indent=2)
        b1.download_button("Download these values (file)", payload, file_name="lullwater_assumptions.json",
                           mime="application/json", disabled=not overrides or bool(problems))
        if locked:
            st.caption("On this public site, sets can't be saved for everyone: download your values as a file and "
                       "load the file again next time.")
        else:
            if b2.button("Save assumption set", disabled=not overrides or bool(problems) or not new_name.strip()):
                try:
                    save_set(new_name, overrides, base, note)
                    st.session_state.aset_pending = new_name.strip()
                    st.rerun()
                except ValueError as err:
                    st.error(str(err))
            if info is not None and not choice.startswith(UPLOADED) and b3.button(f"Delete '{choice}'"):
                delete_set(choice)
                st.session_state.aset_pending = BASELINE_NAME
                st.rerun()
        file = st.file_uploader("Load values from a file you downloaded earlier", type="json", key="set_upload")
        if file is not None and st.session_state.get("uploaded_from") != file.file_id:
            try:
                data = json.loads(file.getvalue())
                errs = check_overrides(base, data["overrides"])
                if errs:
                    raise ValueError("; ".join(errs))
                st.session_state.uploaded_set = {"name": str(data.get("name", "file")), "note": data.get("note", ""),
                                                 "saved": data.get("saved", ""), "overrides": data["overrides"]}
                st.session_state.uploaded_from = file.file_id
                st.session_state.aset_pending = UPLOADED + st.session_state.uploaded_set["name"]
                st.rerun()
            except (ValueError, KeyError, TypeError) as err:
                st.error(f"That file couldn't be loaded: {err}")
    if problems:
        return choice, None
    unsaved = {k: list(v) for k, v in overrides.items()} != {k: list(v) for k, v in saved.items()}
    label = choice + (" + unsaved changes" if unsaved else "")
    return label, tuple(sorted((pid, tuple(float(x) for x in v)) for pid, v in overrides.items()))


def run_section(chosen: list[str], assumptions: tuple[str, tuple]):
    """Step 3: run button with advanced settings."""
    st.subheader("3. Run the model")
    label, overrides = assumptions
    st.caption(f"Assumptions: **{label}**")
    with st.expander("Advanced settings"):
        st.caption("The model runs each plan many times, each time with a different set of plausible input values "
                   "(growth rates, costs, …), to show how uncertain the results are. More runs = smoother results "
                   "but slower. The random seed makes runs repeatable.")
        c1, c2 = st.columns(2)
        n_runs = c1.number_input("Runs per plan", 20, 2000, DEFAULT_RUNS, step=100)
        seed = c2.number_input("Random seed", 0, 10_000, 0)
    seconds = speed() * n_runs * (len(chosen) + 1)
    n_plans = len(chosen) + 1
    if st.button(f"Run the model ({n_plans} plan{'s' if n_plans != 1 else ''}, about {seconds:.0f} s)", type="primary",
                 disabled=not chosen or overrides is None):
        keys = tuple(scenario_key(st.session_state.scenarios[n]) for n in [BASELINE.name] + chosen)
        with st.spinner("Running…"):
            try:
                st.session_state.results = (*run(keys, int(n_runs), int(seed), overrides), keys, label, overrides)
                st.session_state.run_settings = (int(n_runs), int(seed))
                st.session_state.just_ran = True
            except (MissingParameters, ValueError) as err:
                st.session_state.results = None
                st.error(f"The model couldn't run these plans:\n\n{err}")
    if not chosen:
        st.info("Tick at least one plan above.")


def takeaways(table: pd.DataFrame, costs: pd.DataFrame, rate: str):
    """Plain-language summary of the main results."""
    lines = []
    for r in best_by_metric(table).itertuples():
        if r.metric == "open_trail_m":
            continue
        label = METRIC_LABELS[r.metric].lower()
        if pd.isna(r.most_benefit):
            lines.append(f"- **{METRIC_LABELS[r.metric]}:** no plan improves {label} compared with no action.")
            continue
        sub = table[table["metric"] == r.metric]
        tied = sub.loc[(sub["benefit_median"] - r.benefit).abs() < 1e-9, "scenario"].tolist()
        who = "*" + "*, *".join(tied) + "*" + (" tie for the biggest improvement" if len(tied) > 1 else " improves it most")
        text = f"- **{METRIC_LABELS[r.metric]}:** {who} ({r.benefit:.3g} {BENEFIT_WORDS[r.metric]} by year {HORIZON_YEARS})"
        if not pd.isna(r.best_value) and r.best_value != r.most_benefit:
            text += f"; *{r.best_value}* gets the most improvement per dollar"
        lines.append(text + ".")
    pv = costs[costs["cost"] == COST_COLUMNS[rate]].set_index("scenario")["median"].drop(BASELINE.name, errors="ignore")
    if len(pv):
        lines.append(f"- **Cost:** from {money(pv.min())} (*{pv.idxmin()}*) to {money(pv.max())} (*{pv.idxmax()}*), "
                     "in today's dollars.")
    st.markdown("\n".join(lines))


def results_section(results: dict, messages: list[str], keys: tuple, label: str, overrides: tuple):
    """Step 4: key takeaways and result tabs."""
    st.subheader("4. Results")
    st.caption(f"Assumptions used: **{label}**" + (f" ({len(overrides)} input(s) changed from sourced values)"
                                                   if overrides else ""))
    for message in messages:
        st.warning("Some inputs are still placeholders, so treat these results with extra caution. " + message)
    rate = st.radio("How to value future spending", list(COST_COLUMNS), format_func=RATE_LABELS.get, horizontal=True,
                    key="rate",
                    help="Money spent in later years counts for less in today's dollars ('present value'). 3% is the "
                         "standard rate; 7% discounts the future more and is a common check.")
    summary = summarize(results)
    costs = summarize_costs(results)
    table = benefit_table(results, BASELINE.name, rate)

    with st.container(border=True):
        st.markdown(f"**Key takeaways** (most likely results after {HORIZON_YEARS} years, compared with no action)")
        takeaways(table, costs, rate)

    tabs = st.tabs(["Over time", "Where things change (map)", "Costs", "Value for money", "Overall ranking",
                    "Emory goals", "What could change the answer", "Model inputs"])
    with tabs[0]:
        over_time(summary)
    with tabs[1]:
        where_tab(keys, *st.session_state.run_settings, overrides)
    with tabs[2]:
        cost_tab(costs, rate)
    with tabs[3]:
        value_tab(table, rate)
    with tabs[4]:
        weights = ranking_tab(table, rate)
    with tabs[5]:
        goals_tab(summary, costs, table, keys, rate)
    with tabs[6]:
        sensitivity_tab(keys, weights, rate, overrides)
    with tabs[7]:
        inputs_tab(table_with(overrides), label)


MAP_MEASURES = {"canopy_pct": ("Tree canopy (%)", 1), "invasive_pct": ("Invasive plant cover (%)", -1),
                "erosion_index": ("Erosion risk (index)", -1)}
MAP_VIEWS = ["Value in that year", "Change since today", "Difference from no action"]


def patch_medians(keys: tuple, n_runs: int, seed: int, overrides: tuple, plan: str, metric: str):
    """Median per-area values (years x areas) for one plan and measure, from the cached run."""
    return _patch_medians(MODEL_VERSION, keys, n_runs, seed, overrides, plan, metric)


@st.cache_data(show_spinner=False)
def _patch_medians(version: str, keys: tuple, n_runs: int, seed: int, overrides: tuple, plan: str, metric: str):
    """Cached per-area medians, keyed on the model fingerprint."""
    results, _ = run(keys, n_runs, seed, overrides)
    return summarize_patches(results, plan, metric)


def map_layer(values, metric: str, view: str) -> dict:
    """Vega-Lite map of the areas coloured by a value per area."""
    patches = landscape().patches.to_crs("EPSG:4326").copy()
    patches["habitat"] = patches["habitat_type"].map(habitat_names())
    patches["value"] = [None if pd.isna(v) else round(float(v), 4) for v in values]
    features = json.loads(patches[["patch_id", "habitat", "value", "geometry"]].to_json())["features"]
    label, better = MAP_MEASURES[metric]
    if view == MAP_VIEWS[0]:
        scale = {"scheme": "greens" if better > 0 else "oranges"}
    else:
        reach = max(abs(v) for v in patches["value"].dropna()) if patches["value"].notna().any() else 1.0
        scale = {"scheme": "redyellowgreen", "reverse": better < 0,
                 "domain": [-(reach or 1.0), reach or 1.0], "domainMid": 0}
    return {
        "projection": {"type": "mercator"},
        "layer": [{"data": {"values": features, "format": {"type": "json"}},
                   "mark": {"type": "geoshape", "stroke": "#555", "strokeWidth": 0.5},
                   "encoding": {"color": {"field": "properties.value", "type": "quantitative", "scale": scale,
                                          "title": label if view == MAP_VIEWS[0] else "Change",
                                          "legend": {"orient": "bottom", "direction": "horizontal"}},
                                "tooltip": [{"field": "properties.patch_id", "title": "Area"},
                                            {"field": "properties.habitat", "title": "Habitat"},
                                            {"field": "properties.value", "title": label, "format": ".2f"}]}}],
    }


def where_tab(keys: tuple, n_runs: int, seed: int, overrides: tuple):
    """Map of change by area over time, for any plan, plus a GeoJSON download for QGIS."""
    st.markdown("**Where things change.** Pick a plan, a measure and a year to see each area of the preserve. "
                "Values are the most likely result across the model runs.")
    plans = [k[0] for k in keys]
    c1, c2 = st.columns(2)
    plan = c1.selectbox("Plan", plans, index=min(1, len(plans) - 1), key="map_plan")
    metric = c2.selectbox("Measure", list(MAP_MEASURES), format_func=lambda m: MAP_MEASURES[m][0], key="map_metric")
    view = st.radio("Show", MAP_VIEWS, horizontal=True, key="map_view")
    year = st.slider("Year", 0, HORIZON_YEARS, HORIZON_YEARS, key="map_year")
    med = patch_medians(keys, n_runs, seed, overrides, plan, metric)
    if view == MAP_VIEWS[0]:
        values = med[year]
    elif view == MAP_VIEWS[1]:
        values = med[year] - med[0]
    else:
        values = med[year] - patch_medians(keys, n_runs, seed, overrides, BASELINE.name, metric)[year]
    st.vega_lite_chart(map_layer(values, metric, view), width="stretch", height=480)
    st.caption("Blank areas are open water (not modelled). For change views, green = better and red = worse.")
    patches = landscape().patches.to_crs("EPSG:4326")[["patch_id", "habitat_type", "geometry"]].copy()
    for y in range(HORIZON_YEARS + 1):
        patches[f"{metric}_y{y:02d}"] = med[y]
    st.download_button("Download this plan's values by area and year (GeoJSON, opens in QGIS)", patches.to_json(),
                       file_name=f"lullwater_{metric}_{plan[:40].replace(' ', '_')}.geojson",
                       mime="application/geo+json")
    st.caption("In QGIS: Layer → Add Layer → Add Vector Layer, choose the file, then style by a year column. "
               "Free satellite imagery (Sentinel-2) classified in QGIS can map privet patches of 40%+ cover with about "
               "92% accuracy (Cash 2019), a route to updating the 2002 invasive map.")


def over_time(summary: pd.DataFrame):
    """Trajectory chart with explanation and year-20 table."""
    metric = st.selectbox("Show", list(METRIC_LABELS), format_func=METRIC_LABELS.get)
    st.caption(METRIC_HELP[metric])
    groups = overlapping_groups(summary, metric)
    plans = summary["scenario"].nunique()
    if len(groups) == 1 and len(groups[0]) == plans:
        value = summary.loc[summary["metric"] == metric, "median"].iloc[0]
        why = {"open_trail_m": " No plan closes trails yet: trail closure can't be modelled until it has cost data.",
               }
        st.info(f"No plan changes this measure: it stays at {value:{AXIS_FORMAT[metric]}} "
                f"({METRIC_UNITS[metric]}) for all {HORIZON_YEARS} years in every plan.{why.get(metric, '')}")
        return
    show_bands = st.checkbox("Show likely ranges (shaded)", value=True)
    spec, colors = band_chart(summary, metric, groups, show_bands)
    st.markdown("<br>".join(
        f"<span style='color:{c}; font-size:1.3em'>━</span>&nbsp;{name}" for name, c in colors.items()),
        unsafe_allow_html=True)
    st.vega_lite_chart(spec, width="stretch", height=420)
    notes = ["Lines show the most likely result; shaded bands show the likely range (90% of model runs fall inside)."]
    if groups:
        notes.append("Plans joined with = give the same (or practically the same) result for this measure, so "
                     "they share one line — e.g. bank repair doesn't change invasive cover.")
    st.caption(" ".join(notes))
    final = summary[summary["year"] == HORIZON_YEARS].pivot(index="scenario", columns="metric", values="median")
    final = final[list(METRIC_LABELS)].rename(columns={m: f"{METRIC_LABELS[m]} ({METRIC_UNITS[m]})" for m in METRIC_LABELS})
    st.markdown(f"**Most likely values after {HORIZON_YEARS} years**")
    st.dataframe(final.rename_axis("Plan").round(2), width="stretch")


def cost_tab(costs: pd.DataFrame, rate: str):
    """Cost table in words."""
    wide = costs.pivot(index="scenario", columns="cost", values=["median", "p5", "p95"])
    col = COST_COLUMNS[rate]
    show = pd.DataFrame({
        f"Total spending over {HORIZON_YEARS} years": wide[("median", "cost_undiscounted")].map(money),
        "Cost in today's dollars": wide[("median", col)].map(money),
        "Likely range": [f"{money(lo)} – {money(hi)}" for lo, hi in zip(wide[("p5", col)], wide[("p95", col)])],
        "Volunteer hours": wide[("median", "volunteer_hours")].map(lambda v: f"{v:,.0f}"),
    }).rename_axis("Plan")
    st.dataframe(show, width="stretch")
    st.caption(f"In 2026 US dollars. 'Today's dollars' discounts later spending at {RATE_LABELS[rate]}. "
               "Likely range = 90% of model runs. Volunteer hours are shown separately and are not included in cost.")


def value_tab(table: pd.DataFrame, rate: str):
    """Improvement per $10,000 for one goal."""
    metric = st.selectbox("Goal", [m for m in METRIC_LABELS if m != "open_trail_m"], format_func=METRIC_LABELS.get,
                          key="value_metric")
    st.caption(f"How much each plan improves **{METRIC_LABELS[metric].lower()}** compared with no action after "
               f"{HORIZON_YEARS} years, and how much improvement you get for every ${PER_DOLLARS:,} spent "
               "(in today's dollars). Higher is better in both columns.")
    ranked = rank_by_metric(table, metric)
    digits = 3 if metric == "erosion_index" else 1
    show = pd.DataFrame({
        "Plan": ranked["scenario"],
        f"Improvement ({BENEFIT_WORDS[metric]})": ranked["benefit_median"].round(digits),
        "Likely range": [f"{lo:.{digits}f} to {hi:.{digits}f}" for lo, hi in
                         zip(ranked["benefit_p5"], ranked["benefit_p95"])],
        "Cost in today's dollars": ranked["cost_median"].map(money),
        f"Improvement per ${PER_DOLLARS:,}": ranked["per_10k_median"].map(
            lambda v: "—" if pd.isna(v) else f"{v:.{digits + 1}f}"),
    })
    st.dataframe(show, width="stretch", hide_index=True)


def final_medians(summary: pd.DataFrame, scenario: str) -> pd.Series:
    """Median value of every measure for one plan in the last year."""
    rows = summary[(summary["year"] == HORIZON_YEARS) & (summary["scenario"] == scenario)]
    return rows.set_index("metric")["median"]


def ranking_tab(table: pd.DataFrame, rate: str) -> dict[str, float]:
    """Weights sliders and the overall score table; returns the weights."""
    st.markdown("**How much does each goal matter to you?** 0 = ignore it, 10 = very important.")
    cols = st.columns(len(METRIC_LABELS))
    weights = {m: c.slider(METRIC_LABELS[m], 0, 10, 0 if m in ZERO_WEIGHT_DEFAULT else 5, key=f"w_{m}",
                           help=METRIC_HELP[m]) for m, c in zip(METRIC_LABELS, cols)}
    if sum(weights.values()) == 0:
        st.info("Set at least one goal above 0.")
        return weights
    scores = weighted_scores(table, weights, BASELINE.name, rate)
    show = pd.DataFrame({
        "Rank": range(1, len(scores) + 1), "Plan": scores["scenario"], "Overall score (0–1)": scores["score"].round(2),
        "Cost in today's dollars": scores["cost_median"].map(money),
        f"Score per ${PER_DOLLARS:,}": scores["score_per_10k"].map(lambda v: "—" if pd.isna(v) else f"{v:.3f}"),
    })
    st.dataframe(show, width="stretch", hide_index=True)
    st.caption("For each goal, the best plan among those you ran scores 1 and the worst scores 0; the overall score "
               "averages these using your weights. Adding or removing plans can change the scores.")
    return weights


def sensitivity_tab(keys: tuple, weights: dict[str, float], rate: str, overrides: tuple = ()):
    """Which uncertain inputs could change the overall ranking."""
    st.markdown("Many model inputs (growth rates, costs, …) are uncertain. This checks each one in turn: it sets "
                "that input to its **low** and then its **high** value, keeps everything else at its best guess, "
                "and sees whether the **Overall ranking** changes (using your weights from that tab).")
    if sum(weights.values()) == 0:
        st.info("Set at least one goal above 0 in the Overall ranking tab.")
        return
    if len(keys) < 3:
        st.info("Compare at least two plans (besides no action) to see whether the ranking changes.")
        return
    state = st.session_state.get("sensitivity")
    if st.button(f"Check the inputs (about {2 * speed() * len(keys) * 30:.0f} s)", type="primary"):
        with st.spinner("Trying each input at its low and high value…"):
            try:
                state = ((keys, weights, rate, overrides),
                         run_sensitivity(keys, tuple(sorted(weights.items())), rate, overrides))
            except (MissingParameters, ValueError) as err:
                st.error(str(err))
                return
        st.session_state.sensitivity = state
    if not state or state[0] != (keys, weights, rate, overrides):
        return
    oat = state[1]
    names = parameter_names()

    by = st.radio("Rank plans by", ["Score per dollar", "Overall score (ignoring cost)"], horizontal=True)
    rank_column, measure, measure_label = (
        ("rank_per_10k", "score_per_10k", f"Score per ${PER_DOLLARS:,}") if by == "Score per dollar"
        else ("rank_score", "score", "Overall score (0–1)"))
    changes = ranking_changes(oat, rank_column)
    base_top = changes.attrs.get("base_top", "")
    st.markdown(f"With every input at its best guess, **{base_top}** ranks first.")
    flips = changes[changes["top_changes"]] if not changes.empty else changes
    if flips.empty:
        st.success("No single input, moved to its low or high value, changes which plan ranks first. "
                   "The top choice is robust to each uncertainty on its own.")
    else:
        st.warning("The top plan changes if any of these inputs is at the edge of its range — these are the ones "
                   "most worth measuring better:\n\n" + "\n".join(
                       f"- **{names.get(r.param_id, r.param_id)}**: at its low value *{r.top_at_low}* ranks first; "
                       f"at its high value *{r.top_at_high}*" for r in flips.itertuples()))
    moved = changes[changes["moved"] > 0] if not changes.empty else changes
    if not moved.empty:
        st.markdown("**Inputs that reshuffle the ranking**")
        st.dataframe(pd.DataFrame({
            "Input": moved["param_id"].map(lambda p: names.get(p, p)),
            "Plans that change rank (input low)": moved["moved_at_low"],
            "Plans that change rank (input high)": moved["moved_at_high"],
        }), width="stretch", hide_index=True)

    plans = list(oat.loc[oat["param_id"] == "(all at mid)", "scenario"])
    plan = st.selectbox("Show how much each input moves the result for", plans,
                        index=plans.index(base_top) if base_top in plans else 0)
    table = tornado(oat, plan, measure)
    table["label"] = table["param_id"].map(lambda p: names.get(p, p))
    shown = table[table["swing"] > 0].head(15)
    if shown.empty:
        st.info("None of the inputs changes this plan's result.")
        return
    st.vega_lite_chart(tornado_chart(shown, measure_label), width="stretch")
    st.caption(f"Dashed line = result with every input at its best guess. Longest bars = inputs that matter most. "
               f"{int((table['swing'] == 0).sum())} other inputs have no effect on this plan.")


def goal_scorecard(summary, costs, keys: tuple, rate: str) -> pd.DataFrame:
    """One row per plan: the headline goal checks and cost, for the overview."""
    patches = landscape().patches
    pv = costs[costs["cost"] == COST_COLUMNS[rate]].set_index("scenario")["median"]
    trees = costs[costs["cost"] == "trees_planted"].set_index("scenario")["median"]
    change = canopy_change(summary, HORIZON_YEARS)
    final = summary[summary["year"] == HORIZON_YEARS].pivot(index="scenario", columns="metric", values="median")
    rows = []
    for p in (scenario_from_key(k) for k in keys):
        _, share = forest_cleared(patches, p)
        rows.append({
            "Plan": p.name,
            f"Invasive cover, year {HORIZON_YEARS}": f"{final.loc[p.name, 'invasive_pct']:.0f}%",
            f"Canopy along the creek, year {HORIZON_YEARS}": f"{final.loc[p.name, 'creek_canopy_pct']:.0f}%",
            "No net loss of canopy (G1)": "Yes" if change[p.name] >= 0 else f"No ({change[p.name]:+.1f} pts)",
            f"Carbon stored, year {HORIZON_YEARS} (G7)": f"{final.loc[p.name, 'carbon_stored_t']:,.0f} t CO₂",
            "Clears ≥25% of forest of invasives (G2)": f"{'Yes' if share >= 0.25 else 'No'} ({share:.0%})",
            "Trees planted (G5)": f"{trees.get(p.name, 0):,.0f}",
            "Cost (today's $)": money(pv.get(p.name, 0)),
        })
    return pd.DataFrame(rows)


def overview_page():
    """Top-level Overview tab: what the tool does, how to use it, and the latest results at a glance."""
    st.header("Overview")
    st.markdown(
        f"""This tool compares ways of managing **Lullwater Preserve** over the next **{HORIZON_YEARS} years**. For each
plan it estimates what happens to five things, compared with doing nothing, and what it would cost:

- **Invasive plant cover**: privet, English ivy and other invasives, as a share of the preserve's land.
- **Tree canopy**: the share of land under trees taller than 10 m.
- **Tree canopy along the creek**: the forest buffer along South Fork Peachtree Creek.
- **Erosion risk**: a relative index from slope, soil, ground cover, trails and creek banks.
- **Carbon**: CO₂ stored in the trees and taken up each year, estimated from tree canopy area.

**Management options:** remove invasive plants, plant native seedlings, plant larger nursery trees, prescribed
burns (four intensity classes, three seasons), turn mown lawn into native woodland, mulch cleared ground, goat
grazing, and stabilize creek banks. Mix them freely, in any order.

**How to use it**
1. **Compare plans** tab: tick the ready-made plans you want, or design your own in the left sidebar (single
   steps or ready-made packages such as "clear, mulch and replant").
2. Optionally check or change the model's assumptions (step 2), and save them as a named set.
3. Click **Run the model**. Results appear below the button, in several tabs, including a **map** of where
   things change, year by year.
4. **Emory goals** tab: see how each plan measures up against Emory's sustainability goals and policies.

**A Structured Decision Making workflow.** The tool follows the usual steps: *objectives* (the five measures,
cost, and Emory's goals), *alternatives* (the plans), *consequences* (the model's projections with likely
ranges), *trade-offs* (value for money and the weighted ranking), and *uncertainty* (what could change the answer).
""")
    if st.session_state.results:
        results, messages, keys, label, _ = st.session_state.results
        rate = st.session_state.get("rate", "3%")
        summary, costs = summarize(results), summarize_costs(results)
        table = benefit_table(results, BASELINE.name, rate)
        with st.container(border=True):
            st.subheader("Your latest run at a glance")
            st.caption(f"{len(keys)} plans (including no action), assumptions: {label}; costs in today's dollars at "
                       f"{RATE_LABELS[rate]}. Most likely results; see the Compare plans tab for ranges.")
            takeaways(table, costs, rate)
            st.dataframe(goal_scorecard(summary, costs, keys, rate), hide_index=True, width="stretch")
            if messages:
                st.warning("Some inputs used are still placeholders; treat these results with extra caution.")
    else:
        st.info("No results yet. Go to **Compare plans** and click **Run the model**; a summary will appear here.")
    with st.expander("How the model works, and its main limits"):
        st.markdown(
            """- The preserve is split into **29 areas** (from the 2002 Lullwater management plan's vegetation map). Each
  area is stepped forward one year at a time with simple rules: invasives spread or are cleared, canopy changes,
  plantings grow, and erosion risk follows ground cover.
- Every input has a low, best-guess and high value from a cited source. The model runs each plan **many times**
  with different input values drawn from those ranges, so results come with likely ranges, not single numbers.
- **Main limits** (see docs/sanity_check_2026-11-17.md): starting invasive cover comes from a 2002 map, which
  only partly matches recent iNaturalist sightings; invasives do not spread between neighbouring areas; erosion
  is a relative index with no local data to check it; several inputs are estimates awaiting review.
- **Prescribed burns:** effects on privet use red maple (a similar resprouter) as a stand-in; erosion after
  burns follows the USDA handbook for burned woodland and is probably an upper bound (measured erosion after
  low-intensity burns in eastern hardwoods is often small); smoke management and permits on an urban campus
  are not modelled.""")


def goals_page():
    """Top-level Emory goals tab: goal cards, with each plan's numbers once the model has been run."""
    st.header("Emory goals and Lullwater")
    if st.session_state.results:
        results, _, keys, label, _ = st.session_state.results
        rate = st.session_state.get("rate", "3%")
        st.caption(f"Plan numbers from your latest run (assumptions: {label}; costs in today's dollars at "
                   f"{RATE_LABELS[rate]}).")
        goals_tab(summarize(results), summarize_costs(results), benefit_table(results, BASELINE.name, rate), keys, rate)
    else:
        st.info("Run the model on the **Compare plans** tab to see what each plan does for these goals and what it "
                "would cost. The goals themselves are listed below.")
        goals_tab(None, None, None, (), "3%")


def goals_tab(summary, costs, table, keys: tuple, rate: str):
    """Emory sustainability goals that bear on Lullwater, and what each plan does for them (tables need results)."""
    st.markdown("Emory goals and policies that bear on Lullwater, what the preserve can contribute, and what each "
                "plan you ran does for them and at what cost (today's dollars). Goals compiled from Emory's Office "
                "of Sustainability Initiatives and Emory News; Emory's 2025–2036 Sustainability Vision (built on "
                "the UN Sustainable Development Goals) was not yet published online, so these come from the 2015–2025 "
                "Vision and standing policies. *Draft links for review.*")
    patches = landscape().patches
    plans = [scenario_from_key(k) for k in keys]
    if summary is not None:
        pv = costs[costs["cost"] == COST_COLUMNS[rate]].set_index("scenario")["median"]
        trees = costs[costs["cost"] == "trees_planted"].set_index("scenario")["median"]
        benefit = table.pivot(index="scenario", columns="metric", values="benefit_median")
        change = canopy_change(summary, HORIZON_YEARS)
    total_forest = forest_acres(patches)
    for g in load_goals().itertuples():
        with st.container(border=True):
            st.markdown(f"**{g.goal_id}. {g.goal}**")
            st.caption(f"{g.status}. Source: [{g.source}]({g.source_url})")
            st.markdown(f"**Lullwater's part:** {g.lullwater_link}")
            rows = []
            if not plans and g.model_check not in ("turf_area", "not_modelled"):
                pass
            elif g.model_check == "canopy_no_net_loss":
                for p in plans:
                    rows.append({"Plan": p.name, f"Tree canopy change by year {HORIZON_YEARS} (points)": round(change[p.name], 1),
                                 "No net loss?": "Yes" if change[p.name] >= 0 else "No", "Cost": money(pv.get(p.name, 0))})
            elif g.model_check == "forest_cleared_share":
                st.caption(f"Lullwater has {total_forest:.0f} acres of forest areas.")
                for p in plans:
                    acres, share = forest_cleared(patches, p)
                    rows.append({"Plan": p.name, "Forest cleared of invasives (acres)": round(acres, 1),
                                 "Share of Lullwater forest": f"{share:.0%}", "Reaches 25%?": "Yes" if share >= 0.25 else "No",
                                 "Cost": money(pv.get(p.name, 0))})
            elif g.model_check == "creek_canopy_and_erosion":
                for p in plans:
                    if p.name == BASELINE.name:
                        continue
                    rows.append({"Plan": p.name,
                                 "Creek-side canopy vs no action (points)": round(benefit.loc[p.name, "creek_canopy_pct"], 1),
                                 "Erosion risk vs no action (lower is better)": round(-benefit.loc[p.name, "erosion_index"], 4),
                                 "Cost": money(pv.get(p.name, 0))})
            elif g.model_check == "trees_planted":
                for p in plans:
                    n = trees.get(p.name, 0)
                    rows.append({"Plan": p.name, "Native trees and shrubs planted": f"{n:,.0f}",
                                 "Share of the 200-tree target": f"{n / 200:.0%}", "Cost": money(pv.get(p.name, 0))})
            elif g.model_check == "turf_area":
                total, target = turf_acres(patches)
                st.markdown(f"Lullwater has **{total:.1f} acres** of mown turf; a 15% cut would convert **{target:.1f} acres**. "
                            "The model has no turf-conversion action or cost data yet, so this is not costed.")
            elif g.model_check == "carbon":
                base = final_medians(summary, BASELINE.name)
                st.caption(f"With no action, Lullwater's trees hold about {base['carbon_stored_t']:,.0f} t CO₂ in year "
                           f"{HORIZON_YEARS} and take up about {base['carbon_uptake_t']:,.0f} t CO₂ a year (net). "
                           "Estimated from canopy area with Atlanta rates (Nowak et al. 2013).")
                for p in plans:
                    if p.name == BASELINE.name:
                        continue
                    rows.append({"Plan": p.name,
                                 "Extra carbon stored vs no action (t CO₂)": round(benefit.loc[p.name, "carbon_stored_t"]),
                                 "Extra yearly uptake vs no action (t CO₂/yr)": round(benefit.loc[p.name, "carbon_uptake_t"], 1),
                                 "Cost": money(pv.get(p.name, 0))})
            else:
                st.markdown("Not estimated by the model.")
            if rows:
                st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            st.markdown(f"**What Lullwater can do:** {g.what_lullwater_can_do}")


def inputs_tab(params: pd.DataFrame | None = None, label: str = BASELINE_NAME):
    """Parameter table in words (the inputs used for the results shown)."""
    params = load_parameters() if params is None else params
    st.caption(f"Inputs used: **{label}**")
    placeholders = set(placeholder_ids(params))
    names = parameter_names()
    st.markdown(f"The model uses **{len(params)} inputs**, each with a low, best-guess and high value from a cited "
                f"source. **{len(placeholders)}** still have no sourced value: "
                f"{', '.join(names[p] for p in sorted(placeholders)) or 'none'}.")
    st.dataframe(pd.DataFrame({
        "Input": params["param_id"].map(names), "Low": params["low"], "Best guess": params["mid"],
        "High": params["high"], "Source type": params["source_type"], "Source": params["source"],
        "Code": params["param_id"],
    }), width="stretch", hide_index=True)


def main():
    """Page layout."""
    if reload_model_if_changed():
        st.cache_data.clear()
        st.cache_resource.clear()
        st.rerun()
    init_state()
    if st.session_state.get("model_version") != MODEL_VERSION:
        # Results shown in this browser session came from an older model: clear them so the page asks for a new run.
        st.session_state.results = None
        st.session_state.model_version = MODEL_VERSION
    st.title("Lullwater Preserve: comparing management plans")
    st.caption(NOTICE)
    st.markdown(
        "This tool estimates how different management plans would change Lullwater Preserve over the next "
        f"{HORIZON_YEARS} years — invasive plants, tree canopy, erosion, forest along the creek and carbon — and what each "
        "would cost. It splits the preserve into 29 areas (see the map) and steps each one forward year by year.")
    highlight = plan_builder()
    page = st.tabs(["Overview", "Compare plans", "Emory goals"])
    with page[0]:
        overview_page()
    with page[1]:
        with st.expander("Map of the preserve's areas", expanded=False):
            st.vega_lite_chart(patch_map(highlight), width="stretch", height=460)
            st.caption("Each area has an ID (P01–P29). Hover for its habitat and today's invasive and canopy cover. "
                       "Areas you pick in **Design your own plan** (left) turn dark green.")
        chosen = plan_picker()
        assumptions = assumptions_section()
        run_section(chosen, assumptions)
        if st.session_state.results:
            results_section(*st.session_state.results)
    with page[2]:
        goals_page()
    st.divider()
    st.caption(NOTICE + " " + CREDITS)
    # The Overview tab is drawn before the run button; refresh once after a run so it shows the new results.
    if st.session_state.pop("just_ran", False):
        st.rerun()


main()
