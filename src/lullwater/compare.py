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
METRIC_DIRECTION = {"invasive_pct": -1, "canopy_pct": 1, "erosion_index": -1, "connectivity": 1, "open_trail_m": 1}
METRIC_LABELS = {"invasive_pct": "Invasive cover (%)", "canopy_pct": "Canopy cover (%)",
                 "erosion_index": "Erosion index (0-1)", "connectivity": "Creek connectivity (share)",
                 "open_trail_m": "Open trails (m)"}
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
