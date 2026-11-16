"""Run the Monte Carlo simulation for the starter scenarios in src/lullwater/interventions.py and save summaries.

Stops and lists the missing parameters if any needed parameter has no values yet.
Writes data/processed/results_metrics.csv and results_costs.csv.

Run: python scripts/run_simulation.py [--runs N] [--seed S]
"""

import argparse
import sys

from lullwater.db import PROJECT_ROOT
from lullwater.interventions import starter_scenarios
from lullwater.simulate import (HORIZON_YEARS, N_RUNS, MissingParameters, load_landscape, monte_carlo, summarize,
                                summarize_costs)

OUT_DIR = PROJECT_ROOT / "data" / "processed"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=N_RUNS)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    landscape = load_landscape()
    creek = landscape.patches.loc[landscape.creek_length_m > 0, "patch_id"].tolist()
    print(f"{len(landscape.patches)} patches, {len(landscape.trails)} trail ways "
          f"({landscape.trails['length_m'].sum():,.0f} m), creek crosses {creek} "
          f"({landscape.creek_length_m.sum():,.0f} m)")

    scenarios = starter_scenarios(landscape.patches, set(creek))
    for scenario in scenarios:
        print(f"  {scenario.name}: " + "; ".join(
            f"{a.intervention_id} on {', '.join(a.patch_ids or a.trail_ids)} in years {list(a.years)}" for a in scenario.actions))
    try:
        results = monte_carlo(landscape, scenarios, n_runs=args.runs, horizon=HORIZON_YEARS, seed=args.seed)
    except MissingParameters as err:
        sys.exit(str(err))
    metrics = summarize(results)
    costs = summarize_costs(results)
    metrics.to_csv(OUT_DIR / "results_metrics.csv", index=False)
    costs.to_csv(OUT_DIR / "results_costs.csv", index=False)
    final = metrics[metrics["year"] == HORIZON_YEARS].pivot(index="scenario", columns="metric", values="median")
    pv = costs[costs["cost"].isin(["cost_pv_3pct", "cost_pv_7pct"])].pivot(index="scenario", columns="cost", values="median")
    print(f"\nMedians at year {HORIZON_YEARS}, and present-value cost:")
    print(final.join(pv).round(3).to_string())
    print(f"Saved results for {len(scenarios)} scenario(s), {args.runs} runs each, to {OUT_DIR}")


if __name__ == "__main__":
    main()
