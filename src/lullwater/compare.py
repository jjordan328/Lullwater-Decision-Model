"""Compare scenarios: benefit against no action, benefit per dollar, and a weighted multi-criteria score.

Jack's choices (2026-11-16):
- Benefit on a metric = scenario minus no action at the final year, signed so that bigger = better.
  It is computed run by run (both scenarios use the same parameter draw), then summarized.
- Per-dollar figures use present-value cost at 3% or 7% (dashboard toggle, 3% by default).
- Weighted score: each metric's median benefit is scaled 0-1 across the compared scenarios
  (worst = 0, best = 1), then averaged with the user's weights.
"""

import numpy as np
import pandas as pd

# +1: higher is better; -1: lower is better. Open trail length is the access metric (more = better access).
METRIC_DIRECTION = {"invasive_pct": -1, "canopy_pct": 1, "erosion_index": -1, "creek_canopy_pct": 1,
                    "carbon_stored_t": 1, "carbon_uptake_t": 1, "open_trail_m": 1}
METRIC_LABELS = {"invasive_pct": "Invasive plant cover", "canopy_pct": "Tree canopy cover",
                 "erosion_index": "Erosion risk", "creek_canopy_pct": "Tree canopy along the creek",
                 "carbon_stored_t": "Carbon stored in trees", "carbon_uptake_t": "Carbon taken up each year",
                 "open_trail_m": "Open trail length"}
METRIC_UNITS = {"invasive_pct": "% of land", "canopy_pct": "% of land", "erosion_index": "index, 0-1",
                "creek_canopy_pct": "% of creek-side land", "carbon_stored_t": "tonnes CO₂",
                "carbon_uptake_t": "tonnes CO₂ per year", "open_trail_m": "metres"}
METRIC_HELP = {
    "invasive_pct": "Share of the preserve's land covered by invasive plants (mainly privet and English ivy), "
                    "averaged by area. Lower is better.",
    "canopy_pct": "Share of the preserve's land under tree canopy (trees 10 m or taller), averaged by area. "
                  "Higher is better.",
    "erosion_index": "Relative soil-erosion risk from slope, soil, ground cover, trails and creek banks, scaled so "
                     "the riskiest area today = 1. Lower is better.",
    "creek_canopy_pct": "Average tree canopy in the areas the creek runs through, weighted by how much creek is in "
                        "each — a measure of the forested corridor wildlife use along the creek. Higher is better.",
    "carbon_stored_t": "Carbon held in the preserve's trees, as tonnes of CO₂: tree canopy area x the carbon stored "
                       "per square metre of canopy measured in Atlanta (Nowak et al. 2013). It follows canopy, so it "
                       "does not track tree age or size. Higher is better.",
    "carbon_uptake_t": "CO₂ the preserve's trees take up each year after tree death and decay (net), from canopy "
                       "area x the Atlanta rate in Nowak et al. 2013. Higher is better.",
    "open_trail_m": "Total length of trails open to walkers (access). Higher is better.",
}
# How a positive benefit reads in words, per metric.
BENEFIT_WORDS = {"invasive_pct": "points less invasive cover", "canopy_pct": "points more canopy",
                 "erosion_index": "lower erosion risk (index)", "creek_canopy_pct": "points more canopy along the creek",
                 "carbon_stored_t": "more tonnes of CO₂ stored", "carbon_uptake_t": "more tonnes of CO₂ taken up a year",
                 "open_trail_m": "m more open trail"}
COST_COLUMNS = {"3%": "cost_pv_3pct", "7%": "cost_pv_7pct"}
PER_DOLLARS = 10_000  # benefit is reported per this many dollars of present-value cost


def benefit_runs(results: dict, scenario: str, baseline: str, metric: str) -> np.ndarray:
    """Per-run benefit of a scenario over the baseline on one metric at the final year (bigger = better)."""
    diff = results[scenario]["metrics"][metric][:, -1] - results[baseline]["metrics"][metric][:, -1]
    benefit = METRIC_DIRECTION[metric] * diff
    return np.where(np.abs(benefit) < 1e-9, 0.0, benefit)  # floating-point noise (and -0) -> 0


def benefit_table(results: dict, baseline: str, rate: str = "3%") -> pd.DataFrame:
    """Median and 5th-95th percentile benefit, cost, and benefit per $10,000 for each scenario and metric."""
    rows = []
    for name, res in results.items():
        if name == baseline:
            continue
        cost = res["costs"][COST_COLUMNS[rate]].to_numpy(float)
        for metric in METRIC_DIRECTION:
            benefit = benefit_runs(results, name, baseline, metric)
            with np.errstate(divide="ignore", invalid="ignore"):
                per = np.where(cost > 0, benefit / cost * PER_DOLLARS, np.nan)
            b5, b50, b95 = np.nanpercentile(benefit, [5, 50, 95])
            row = {"scenario": name, "metric": metric, "benefit_median": b50, "benefit_p5": b5, "benefit_p95": b95,
                   "cost_median": float(np.median(cost))}
            if np.isnan(per).all():
                row.update(per_10k_median=np.nan, per_10k_p5=np.nan, per_10k_p95=np.nan)
            else:
                p5, p50, p95 = np.nanpercentile(per, [5, 50, 95])
                row.update(per_10k_median=p50, per_10k_p5=p5, per_10k_p95=p95)
            rows.append(row)
    return pd.DataFrame(rows)


def rank_by_metric(table: pd.DataFrame, metric: str) -> pd.DataFrame:
    """Scenarios ordered by median benefit per $10,000 on one metric (best first; no-benefit scenarios last)."""
    sub = table[table["metric"] == metric].copy()
    sub["rank"] = sub["per_10k_median"].rank(ascending=False, method="min")
    return sub.sort_values(["per_10k_median", "benefit_median"], ascending=False, na_position="last")


def scale_0_1(values: pd.Series) -> pd.Series:
    """Min-max scale across scenarios: worst = 0, best = 1; all equal -> all 0."""
    span = values.max() - values.min()
    if not np.isfinite(span) or span == 0:
        return pd.Series(0.0, index=values.index)
    return (values - values.min()) / span


def weighted_scores(table: pd.DataFrame, weights: dict[str, float], baseline: str, rate: str = "3%") -> pd.DataFrame:
    """Weighted score (0-1) per scenario, including no action at benefit 0, plus score per $10,000."""
    wide = table.pivot(index="scenario", columns="metric", values="benefit_median")
    wide.loc[baseline] = 0.0
    costs = table.groupby("scenario")["cost_median"].first()
    costs.loc[baseline] = 0.0
    total = sum(w for m, w in weights.items() if m in wide.columns)
    out = pd.DataFrame(index=wide.index)
    for metric in wide.columns:
        out[f"scaled_{metric}"] = scale_0_1(wide[metric])
    out["score"] = (sum(weights.get(m, 0) * out[f"scaled_{m}"] for m in wide.columns) / total) if total > 0 else np.nan
    out["cost_median"] = costs
    out["score_per_10k"] = np.where(out["cost_median"] > 0, out["score"] / out["cost_median"] * PER_DOLLARS, np.nan)
    out.attrs["rate"] = rate
    return out.sort_values("score", ascending=False).reset_index()


def overlapping_groups(summary: pd.DataFrame, metric: str, share_of_range: float = 0.005) -> list[list[str]]:
    """Groups of scenarios whose median lines for a metric are indistinguishable on a chart: every year within
    share_of_range (0.5%) of the chart's value range, or identical if the range is zero. Groups have 2+ scenarios."""
    sub = summary[summary["metric"] == metric]
    lines = {name: g.sort_values("year")["median"].to_numpy() for name, g in sub.groupby("scenario", sort=False)}
    span = float(sub["median"].max() - sub["median"].min()) if len(sub) else 0.0
    tolerance = max(share_of_range * span, 1e-9)
    groups: list[list[str]] = []
    for name, line in lines.items():
        for group in groups:
            if np.allclose(lines[group[0]], line, atol=tolerance, rtol=0):
                group.append(name)
                break
        else:
            groups.append([name])
    return [g for g in groups if len(g) > 1]


def best_by_metric(table: pd.DataFrame) -> pd.DataFrame:
    """Per metric: the scenario with the largest median benefit and the one with the most benefit per $10,000."""
    rows = []
    for metric, sub in table.groupby("metric", sort=False):
        if sub["benefit_median"].max() <= 0:
            rows.append({"metric": metric, "most_benefit": None, "best_value": None, "benefit": 0.0})
            continue
        top = sub.loc[sub["benefit_median"].idxmax()]
        value = sub.dropna(subset=["per_10k_median"])
        value = value[value["per_10k_median"] > 0]
        rows.append({"metric": metric, "most_benefit": top["scenario"], "benefit": top["benefit_median"],
                     "best_value": value.loc[value["per_10k_median"].idxmax(), "scenario"] if len(value) else None})
    return pd.DataFrame(rows)
