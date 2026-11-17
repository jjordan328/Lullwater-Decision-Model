"""Lullwater Preserve decision-support dashboard: build scenarios, run the Monte Carlo, compare results.

Run: uv run streamlit run app/dashboard.py
"""

import json
import warnings

import numpy as np
import pandas as pd
import streamlit as st

from lullwater.compare import (COST_COLUMNS, METRIC_DIRECTION, METRIC_LABELS, PER_DOLLARS, benefit_table,
                               rank_by_metric, weighted_scores)
from lullwater.interventions import BASELINE, Action, Scenario, patch_groups, starter_scenarios, validate_scenario
from lullwater.params import load_parameters, placeholder_ids
from lullwater.sensitivity import one_at_a_time, ranking_changes, tornado
from lullwater.simulate import HORIZON_YEARS, MissingParameters, load_landscape, monte_carlo, summarize, summarize_costs

st.set_page_config(page_title="Lullwater decision support", layout="wide")

INTERVENTION_NAMES = {"I1": "I1 Invasive removal", "I2": "I2 Native replanting",
                      "I3": "I3 Streambank stabilization", "I4": "I4 Trail closure"}
DEFAULT_RUNS = 200


@st.cache_resource
def landscape():
    """Patches, trails and creek lengths, loaded once."""
    return load_landscape()


def creek_ids() -> set[str]:
    """Patches the creek crosses."""
    land = landscape()
    return set(land.patches.loc[land.creek_length_m > 0, "patch_id"])


def scenario_key(scenario: Scenario) -> tuple:
    """Hashable description of a scenario (for caching)."""
    return (scenario.name, tuple((a.intervention_id, a.years, a.patch_ids, a.trail_ids) for a in scenario.actions))


def scenario_from_key(key: tuple) -> Scenario:
    """Rebuild a scenario from scenario_key()."""
    name, actions = key
    return Scenario(name, [Action(i, years, patch_ids, trail_ids) for i, years, patch_ids, trail_ids in actions])


@st.cache_data(show_spinner=False)
def run(keys: tuple, n_runs: int, seed: int) -> tuple[dict, list[str]]:
    """Monte Carlo for the given scenarios; returns results and any placeholder warnings."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        results = monte_carlo(landscape(), [scenario_from_key(k) for k in keys], n_runs=n_runs, seed=seed)
    return results, [str(w.message) for w in caught]


def describe(action: Action) -> str:
    """One-line description of an action."""
    where = action.patch_ids or tuple(trail_label(t) for t in action.trail_ids)
    return f"{INTERVENTION_NAMES[action.intervention_id]} on {', '.join(where)} in year{'s' if len(action.years) > 1 else ''} {', '.join(map(str, action.years))}"


def trail_label(trail_id: str) -> str:
    """Trail name (or 'unnamed') with its OSM id and length."""
    row = landscape().trails.set_index("trail_id").loc[trail_id]
    name = row["name"] if isinstance(row["name"], str) else "unnamed"
    return f"{name} ({trail_id}, {row['length_m']:.0f} m)"


def patch_map(highlight: set[str]) -> dict:
    """Vega-Lite map of the patches with their IDs; highlighted patches are filled darker."""
    patches = landscape().patches.to_crs("EPSG:4326")
    features = json.loads(patches[["patch_id", "habitat_type", "invasive_cover_pct", "canopy_cover_pct",
                                   "geometry"]].to_json())["features"]
    for f in features:
        f["properties"]["selected"] = f["properties"]["patch_id"] in highlight
    points = patches.representative_point()
    labels = [{"patch_id": pid, "lon": p.x, "lat": p.y} for pid, p in zip(patches["patch_id"], points)]
    return {
        "projection": {"type": "mercator"},
        "layer": [
            {"data": {"values": features, "format": {"type": "json"}}, "mark": {"type": "geoshape", "stroke": "#444",
                                                                                  "strokeWidth": 0.6},
             "encoding": {"color": {"field": "properties.selected", "type": "nominal",
                                    "scale": {"domain": [False, True], "range": ["#dfe9d8", "#3b7d3b"]}, "legend": None},
                          "tooltip": [{"field": "properties.patch_id", "title": "Patch"},
                                      {"field": "properties.habitat_type", "title": "Habitat"},
                                      {"field": "properties.invasive_cover_pct", "title": "Invasive %", "format": ".0f"},
                                      {"field": "properties.canopy_cover_pct", "title": "Canopy %", "format": ".0f"}]}},
            {"data": {"values": labels}, "mark": {"type": "text", "fontSize": 9},
             "encoding": {"longitude": {"field": "lon", "type": "quantitative"},
                          "latitude": {"field": "lat", "type": "quantitative"}, "text": {"field": "patch_id"}}},
        ],
    }


def band_chart(summary: pd.DataFrame, metric: str) -> dict:
    """Vega-Lite chart: median line and 5th-95th percentile band per scenario over the years."""
    data = summary[summary["metric"] == metric].to_dict("records")
    color = {"field": "scenario", "type": "nominal", "legend": {"orient": "bottom", "columns": 2, "labelLimit": 320}}
    return {
        "data": {"values": data},
        "layer": [
            {"mark": {"type": "area", "opacity": 0.12},
             "encoding": {"x": {"field": "year", "type": "quantitative", "title": "Year"},
                          "y": {"field": "p5", "type": "quantitative", "title": METRIC_LABELS[metric],
                                "scale": {"zero": False}},
                          "y2": {"field": "p95"}, "color": {**color, "legend": None}}},
            {"mark": {"type": "line", "strokeWidth": 2},
             "encoding": {"x": {"field": "year", "type": "quantitative"}, "y": {"field": "median", "type": "quantitative"},
                          "color": color,
                          "tooltip": [{"field": "scenario"}, {"field": "year"},
                                      {"field": "median", "format": ".3f"}, {"field": "p5", "format": ".3f"},
                                      {"field": "p95", "format": ".3f"}]}},
        ],
    }


@st.cache_data(show_spinner=False)
def run_sensitivity(keys: tuple, weights: tuple, rate: str) -> pd.DataFrame:
    """One-at-a-time sensitivity of the weighted-score ranking for the given scenarios, weights and rate."""
    return one_at_a_time(landscape(), [scenario_from_key(k) for k in keys], dict(weights), rate)


def tornado_chart(table: pd.DataFrame, measure_label: str) -> dict:
    """Vega-Lite tornado: bars from the base value to the value at each parameter's low and high."""
    rows = [{"param_id": r.param_id, "setting": f"{setting} value", "value": getattr(r, f"at_{setting}"),
             "base": r.base, "swing": r.swing} for r in table.itertuples() for setting in ("low", "high")]
    order = list(table["param_id"])
    return {
        "data": {"values": rows}, "height": {"step": 30},
        "layer": [
            {"mark": {"type": "bar", "height": 16},
             "encoding": {"y": {"field": "param_id", "type": "nominal", "sort": order, "title": None,
                                "axis": {"labelLimit": 260}},
                          "x": {"field": "value", "type": "quantitative", "title": measure_label,
                                "scale": {"zero": False}},
                          "x2": {"field": "base"},
                          "color": {"field": "setting", "type": "nominal", "title": "Parameter at",
                                    "scale": {"domain": ["low value", "high value"], "range": ["#4c78a8", "#e45756"]},
                                    "legend": {"orient": "bottom"}},
                          "tooltip": [{"field": "param_id", "title": "Parameter"}, {"field": "setting"},
                                      {"field": "value", "format": ".4f"}, {"field": "base", "format": ".4f"}]}},
            {"mark": {"type": "rule", "strokeDash": [4, 3]}, "encoding": {"x": {"aggregate": "mean", "field": "base"}}},
        ],
    }


def show_sensitivity(keys: tuple, weights: dict[str, float], rate: str):
    """Sensitivity tab: which parameters change the weighted-score ranking."""
    st.markdown("Each uncertain parameter is set to its **low**, then its **high** value with every other parameter "
                "at mid (one run per scenario, no random draws). Uses the weights from the *Weighted score* tab "
                f"and the {rate} discount rate. Fixed parameters are not tested.")
    if sum(weights.values()) == 0:
        st.info("Set at least one weight above 0 in the Weighted score tab.")
        return
    if len(keys) < 3:
        st.info("Compare at least two scenarios besides no action to see ranking changes.")
        return
    if not st.button(f"Run sensitivity analysis (about {0.03 * len(keys) * 30:.0f} s)"):
        if "sensitivity" not in st.session_state or st.session_state.sensitivity[0] != (keys, weights, rate):
            return
    else:
        with st.spinner("Running each parameter at low and high…"):
            try:
                oat = run_sensitivity(keys, tuple(sorted(weights.items())), rate)
            except (MissingParameters, ValueError) as err:
                st.error(str(err))
                return
        st.session_state.sensitivity = ((keys, weights, rate), oat)
    oat = st.session_state.sensitivity[1]

    by = st.radio("Rank scenarios by", ["Score per $10k", "Score (0–1)"], horizontal=True)
    rank_column, measure = ("rank_per_10k", "score_per_10k") if by == "Score per $10k" else ("rank_score", "score")
    changes = ranking_changes(oat, rank_column)
    base_top = changes.attrs.get("base_top", "")
    flips = changes[changes["top_changes"]] if not changes.empty else changes
    st.markdown(f"With every parameter at mid, **{base_top}** ranks first.")
    if flips.empty:
        st.success("No single parameter, moved to its low or high value, changes which scenario ranks first.")
    else:
        st.warning("The top scenario changes when these parameters move to their low or high value: "
                   + "; ".join(f"**{r.param_id}** (low → {r.top_at_low}; high → {r.top_at_high})"
                               for r in flips.itertuples()))
    moved = changes[changes["moved"] > 0] if not changes.empty else changes
    if not moved.empty:
        st.markdown("**Parameters that change the ranking** (number of scenarios whose rank changes)")
        st.dataframe(moved[["param_id", "top_at_low", "moved_at_low", "top_at_high", "moved_at_high"]].rename(columns={
            "param_id": "Parameter", "top_at_low": "Top at low", "moved_at_low": "Ranks changed at low",
            "top_at_high": "Top at high", "moved_at_high": "Ranks changed at high"}), width="stretch", hide_index=True)

    scenarios = list(oat.loc[oat["param_id"] == "(all at mid)", "scenario"])
    scenario = st.selectbox("Tornado chart for", scenarios,
                            index=scenarios.index(base_top) if base_top in scenarios else 0)
    table = tornado(oat, scenario, measure)
    shown = table[table["swing"] > 0].head(15)
    if shown.empty:
        st.info("No parameter changes this scenario's result.")
    else:
        st.vega_lite_chart(tornado_chart(shown, by), width="stretch")
        st.caption(f"Dashed line = value with every parameter at mid. Showing the {len(shown)} parameters with the "
                   f"largest swing; {int((table['swing'] == 0).sum())} others have no effect on this scenario.")


def init_state():
    """Load the starter scenarios and an empty draft on first visit."""
    if "scenarios" not in st.session_state:
        st.session_state.scenarios = {s.name: s for s in starter_scenarios(landscape().patches, creek_ids())}
        st.session_state.draft = []
        st.session_state.results = None


def scenario_builder():
    """Sidebar form to assemble a new scenario action by action."""
    land = landscape()
    st.sidebar.header("Build a scenario")
    intervention = st.sidebar.selectbox("Intervention", list(INTERVENTION_NAMES), format_func=INTERVENTION_NAMES.get)
    patch_ids, trail_ids = (), ()
    if intervention == "I4":
        trail_ids = tuple(st.sidebar.multiselect("Trails", list(land.trails["trail_id"]), format_func=trail_label))
    else:
        allowed = sorted(creek_ids()) if intervention == "I3" else list(land.patches.loc[land.land, "patch_id"])
        groups = {k: v for k, v in patch_groups(land.patches, creek_ids()).items()
                  if set(v) <= set(allowed)}
        group = st.sidebar.selectbox("Start from a group", ["(none)"] + list(groups))
        default = list(groups.get(group, ()))
        patch_ids = tuple(st.sidebar.multiselect("Patches", allowed, default=default,
                                                 key=f"patches_{intervention}_{group}"))
    years = tuple(sorted(st.sidebar.multiselect("Years", list(range(1, HORIZON_YEARS + 1)), default=[1])))
    if st.sidebar.button("Add action", disabled=not (patch_ids or trail_ids) or not years):
        st.session_state.draft.append(Action(intervention, years, patch_ids, trail_ids))

    if st.session_state.draft:
        st.sidebar.markdown("**Actions so far**")
        for a in st.session_state.draft:
            st.sidebar.caption("• " + describe(a))
        name = st.sidebar.text_input("Scenario name", value=f"C{len(st.session_state.scenarios)} Custom")
        col1, col2, col3 = st.sidebar.columns(3)
        if col1.button("Save"):
            scenario = Scenario(name.strip(), list(st.session_state.draft))
            problems = validate_scenario(scenario, set(land.patches["patch_id"]), creek_ids(),
                                         set(land.trails["trail_id"]), HORIZON_YEARS)
            if not scenario.name or scenario.name in st.session_state.scenarios:
                st.sidebar.error("Give the scenario a new, unique name.")
            elif problems:
                st.sidebar.error("\n".join(problems))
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

    highlight = set().union(*[a.patch_ids for a in st.session_state.draft]) if st.session_state.draft else set(patch_ids)
    with st.expander("Patch map", expanded=True):
        st.vega_lite_chart(patch_map(highlight), width="stretch", height=460)
        st.caption("Dark green = patches selected in the scenario builder. Hover for habitat, invasive and canopy cover.")


def scenario_list():
    """Table of saved scenarios with a delete option for custom ones."""
    with st.expander("Scenarios", expanded=False):
        for name, s in st.session_state.scenarios.items():
            st.markdown(f"**{name}**")
            for a in s.actions:
                st.caption("• " + describe(a))
            if not s.actions:
                st.caption("• No actions (baseline)")
        custom = [n for n in st.session_state.scenarios
                  if n not in {s.name for s in starter_scenarios(landscape().patches, creek_ids())}]
        if custom:
            remove = st.selectbox("Delete a custom scenario", ["(none)"] + custom)
            if remove != "(none)" and st.button("Delete"):
                del st.session_state.scenarios[remove]
                st.rerun()


def show_results(results: dict, messages: list[str], keys: tuple):
    """Tabs with trajectories, costs, benefit per dollar, weighted score, and parameter warnings."""
    for message in messages:
        st.warning(message)
    rate = st.radio("Discount rate for present-value cost", list(COST_COLUMNS), horizontal=True)
    summary = summarize(results)
    costs = summarize_costs(results)
    table = benefit_table(results, BASELINE.name, rate)
    tabs = st.tabs(["Trajectories", "Costs", "Benefit per dollar", "Weighted score", "Sensitivity", "Parameters"])

    with tabs[0]:
        metric = st.selectbox("Metric", list(METRIC_LABELS), format_func=METRIC_LABELS.get)
        st.vega_lite_chart(band_chart(summary, metric), width="stretch", height=420)
        st.caption("Lines are medians; shaded bands are the 5th–95th percentile across runs.")
        final = summary[(summary["year"] == HORIZON_YEARS)].pivot(index="scenario", columns="metric", values="median")
        st.markdown(f"**Medians at year {HORIZON_YEARS}**")
        st.dataframe(final.rename(columns=METRIC_LABELS).round(3), width="stretch")

    with tabs[1]:
        wide = costs.pivot(index="scenario", columns="cost", values=["median", "p5", "p95"])
        show = pd.DataFrame({
            "Undiscounted (median)": wide[("median", "cost_undiscounted")],
            f"PV {rate} (median)": wide[("median", COST_COLUMNS[rate])],
            f"PV {rate} 5th pct": wide[("p5", COST_COLUMNS[rate])],
            f"PV {rate} 95th pct": wide[("p95", COST_COLUMNS[rate])],
            "Volunteer hours (median)": wide[("median", "volunteer_hours")],
        })
        st.dataframe(show.style.format("{:,.0f}"), width="stretch")
        st.caption("Costs in 2026 USD. Volunteer hours are reported separately and not included in cost.")

    with tabs[2]:
        metric = st.selectbox("Rank by", list(METRIC_LABELS), format_func=METRIC_LABELS.get, key="rank_metric")
        ranked = rank_by_metric(table, metric)
        better = "lower" if METRIC_DIRECTION[metric] < 0 else "higher"
        st.markdown(f"Benefit = scenario minus no action at year {HORIZON_YEARS}, signed so positive is better "
                    f"({better} {METRIC_LABELS[metric].lower()} is better). Per ${PER_DOLLARS:,} of PV cost at {rate}.")
        st.dataframe(ranked[["scenario", "benefit_median", "benefit_p5", "benefit_p95", "cost_median",
                             "per_10k_median", "per_10k_p5", "per_10k_p95"]].rename(columns={
            "benefit_median": "Benefit (median)", "benefit_p5": "Benefit 5th", "benefit_p95": "Benefit 95th",
            "cost_median": f"PV cost {rate}", "per_10k_median": "Per $10k (median)", "per_10k_p5": "Per $10k 5th",
            "per_10k_p95": "Per $10k 95th"}).style.format(
            {"Benefit (median)": "{:.3f}", "Benefit 5th": "{:.3f}", "Benefit 95th": "{:.3f}",
             f"PV cost {rate}": "{:,.0f}", "Per $10k (median)": "{:.4f}", "Per $10k 5th": "{:.4f}",
             "Per $10k 95th": "{:.4f}"}, na_rep="—"), width="stretch", hide_index=True)

    with tabs[3]:
        st.markdown("Each metric's median benefit is scaled 0–1 across the scenarios run (worst = 0, best = 1), "
                    "then averaged with your weights. Scores change if you add or remove scenarios.")
        cols = st.columns(len(METRIC_LABELS))
        weights = {m: c.slider(METRIC_LABELS[m], 0, 10, 0 if m == "open_trail_m" else 5, key=f"w_{m}")
                   for m, c in zip(METRIC_LABELS, cols)}
        if sum(weights.values()) == 0:
            st.info("Set at least one weight above 0.")
        else:
            scores = weighted_scores(table, weights, BASELINE.name, rate)
            show = scores[["scenario", "score", "cost_median", "score_per_10k"]].rename(columns={
                "score": "Score (0–1)", "cost_median": f"PV cost {rate}", "score_per_10k": "Score per $10k"})
            st.dataframe(show.style.format({"Score (0–1)": "{:.3f}", f"PV cost {rate}": "{:,.0f}",
                                            "Score per $10k": "{:.4f}"}, na_rep="—"), width="stretch", hide_index=True)

    with tabs[4]:
        show_sensitivity(keys, weights, rate)

    with tabs[5]:
        params = load_parameters()
        placeholders = set(placeholder_ids(params))
        st.markdown(f"{len(params)} parameters; {len(placeholders)} still placeholders: "
                    f"{', '.join(sorted(placeholders)) or 'none'}.")
        st.dataframe(params[["param_id", "description", "unit", "low", "mid", "high", "source_type", "verified_by"]],
                     width="stretch", hide_index=True)


def main():
    """Page layout."""
    init_state()
    st.title("Lullwater Preserve — intervention comparison")
    st.caption("Patch-based state-and-transition model with Monte Carlo uncertainty. "
               f"{HORIZON_YEARS}-year horizon; every scenario is compared with no action on the same parameter draws.")
    scenario_builder()
    scenario_list()

    names = [n for n in st.session_state.scenarios if n != BASELINE.name]
    chosen = st.multiselect("Scenarios to compare (no action is always included)", names, default=names)
    col1, col2, col3 = st.columns([1, 1, 2])
    n_runs = col1.number_input("Runs per scenario", 20, 2000, DEFAULT_RUNS, step=100)
    seed = col2.number_input("Random seed", 0, 10_000, 0)
    col3.caption(f"About {0.015 * n_runs * (len(chosen) + 1):.0f} s to run.")
    if st.button("Run simulation", type="primary"):
        keys = tuple(scenario_key(st.session_state.scenarios[n]) for n in [BASELINE.name] + chosen)
        with st.spinner("Running Monte Carlo…"):
            try:
                st.session_state.results = (*run(keys, int(n_runs), int(seed)), keys)
            except (MissingParameters, ValueError) as err:
                st.session_state.results = None
                st.error(str(err))
    if st.session_state.results:
        show_results(*st.session_state.results)


main()
