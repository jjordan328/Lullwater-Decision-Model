"""One-at-a-time sensitivity analysis of the weighted-score ranking.

Jack's choices (2026-11-17): set each uncertain parameter to its low, then its high value with every other
parameter at mid, and track the weighted-score ranking (the dashboard's weights and discount rate):
how each scenario's score per $10,000 moves, and whether the scenario ranked first changes.
Each setting is one deterministic run per scenario (no random draws).
"""

import numpy as np
import pandas as pd

from lullwater.compare import benefit_table, weighted_scores
from lullwater.interventions import BASELINE, Scenario
from lullwater.params import load_parameters
from lullwater.simulate import (HORIZON_YEARS, Landscape, check_parameters, mid_parameters, needed_parameters,
                                run_scenario)


def varying_parameters(table: pd.DataFrame, needed: list[str]) -> list[str]:
    """Needed parameters whose low and high differ (fixed values are not tested)."""
    rows = table.set_index("param_id").loc[needed]
    return [pid for pid, row in rows.iterrows() if float(row["low"]) != float(row["high"])]


def deterministic_results(landscape: Landscape, scenarios: list[Scenario], params: dict[str, float],
                          horizon: int = HORIZON_YEARS) -> dict:
    """One run per scenario with fixed parameters, in the same format as monte_carlo() (one run)."""
    results = {}
    for scenario in scenarios:
        out = run_scenario(landscape, scenario, params, horizon)
        results[scenario.name] = {"metrics": {m: v[None, :] for m, v in out["metrics"].items()},
                                  "costs": pd.DataFrame([out["costs"]])}
    return results


def ranked_scores(results: dict, weights: dict[str, float], rate: str) -> pd.DataFrame:
    """Weighted score and score per $10,000 per scenario, with ranks (1 = best) on both."""
    scores = weighted_scores(benefit_table(results, BASELINE.name, rate), weights, BASELINE.name, rate)
    scores = scores[scores["scenario"] != BASELINE.name].copy()
    scores["rank_score"] = scores["score"].rank(ascending=False, method="min").astype(int)
    scores["rank_per_10k"] = scores["score_per_10k"].rank(ascending=False, method="min").astype(int)
    return scores[["scenario", "score", "score_per_10k", "rank_score", "rank_per_10k"]]


def one_at_a_time(landscape: Landscape, scenarios: list[Scenario], weights: dict[str, float], rate: str = "3%",
                  table: pd.DataFrame | None = None, horizon: int = HORIZON_YEARS) -> pd.DataFrame:
    """Scores and ranks of each scenario with all parameters at mid, then each varying parameter at low and high.

    Returns a long table: param_id ('(all at mid)' for the base case), setting, value, scenario, score,
    score_per_10k, rank_score, rank_per_10k.
    """
    table = load_parameters() if table is None else table
    if BASELINE.name not in {s.name for s in scenarios}:
        scenarios = [BASELINE] + list(scenarios)
    needed = list(dict.fromkeys(p for s in scenarios for p in needed_parameters(landscape, s)))
    check_parameters(table, needed)
    mid = mid_parameters(table)
    bounds = table.set_index("param_id")[["low", "high"]].astype(float)

    frames = []
    base = ranked_scores(deterministic_results(landscape, scenarios, mid, horizon), weights, rate)
    frames.append(base.assign(param_id="(all at mid)", setting="mid", value=np.nan))
    for pid in varying_parameters(table, needed):
        for setting in ("low", "high"):
            params = {**mid, pid: float(bounds.loc[pid, setting])}
            scores = ranked_scores(deterministic_results(landscape, scenarios, params, horizon), weights, rate)
            frames.append(scores.assign(param_id=pid, setting=setting, value=params[pid]))
    columns = ["param_id", "setting", "value", "scenario", "score", "score_per_10k", "rank_score", "rank_per_10k"]
    return pd.concat(frames, ignore_index=True)[columns]


def top_scenario(rows: pd.DataFrame, rank_column: str) -> str:
    """Name of the scenario ranked first (ties joined with ' = ')."""
    return " = ".join(sorted(rows.loc[rows[rank_column] == 1, "scenario"]))


def tornado(oat: pd.DataFrame, scenario: str, measure: str = "score_per_10k") -> pd.DataFrame:
    """For one scenario: the measure at each parameter's low and high, the swing, and the base value; largest first."""
    base_rows = oat.loc[(oat["param_id"] == "(all at mid)") & (oat["scenario"] == scenario), measure]
    if base_rows.empty:
        raise KeyError(f"No sensitivity results for scenario {scenario!r}")
    base = float(base_rows.iloc[0])
    sub = oat[(oat["scenario"] == scenario) & (oat["param_id"] != "(all at mid)")]
    wide = sub.pivot(index="param_id", columns="setting", values=measure)
    out = pd.DataFrame({"at_low": wide["low"], "at_high": wide["high"]})
    out["swing"] = (out["at_high"] - out["at_low"]).abs()
    out["base"] = base
    return out.sort_values("swing", ascending=False).reset_index()


def ranking_changes(oat: pd.DataFrame, rank_column: str = "rank_per_10k") -> pd.DataFrame:
    """For each parameter: the top scenario at low and at high, and how many scenarios change rank vs the base case."""
    base_rows = oat[oat["param_id"] == "(all at mid)"]
    base_rank = base_rows.set_index("scenario")[rank_column]
    base_top = top_scenario(base_rows, rank_column)
    rows = []
    for pid, group in oat[oat["param_id"] != "(all at mid)"].groupby("param_id", sort=False):
        row = {"param_id": pid}
        for setting in ("low", "high"):
            g = group[group["setting"] == setting]
            row[f"top_at_{setting}"] = top_scenario(g, rank_column)
            ranks = g.set_index("scenario")[rank_column].reindex(base_rank.index)
            row[f"moved_at_{setting}"] = int((ranks != base_rank).sum())
        row["top_changes"] = row["top_at_low"] != base_top or row["top_at_high"] != base_top
        rows.append(row)
    out = pd.DataFrame(rows)
    out.attrs["base_top"] = base_top
    if out.empty:
        return out
    out["moved"] = out[["moved_at_low", "moved_at_high"]].max(axis=1)
    return out.sort_values(["top_changes", "moved"], ascending=False).reset_index(drop=True)
