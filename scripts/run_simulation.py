"""Run the Monte Carlo simulation for the scenarios in src/lullwater/interventions.py and save summaries.

Stops and lists the missing parameters if any needed parameter has no values yet.
Writes data/processed/results_metrics.csv and results_costs.csv.

Run: python scripts/run_simulation.py [--runs N] [--seed S]
"""

import argparse
import sys

from lullwater.db import PROJECT_ROOT
from lullwater.interventions import BASELINE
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

    scenarios = [BASELINE]
    try:
        results = monte_carlo(landscape, scenarios, n_runs=args.runs, horizon=HORIZON_YEARS, seed=args.seed)
    except MissingParameters as err:
        sys.exit(str(err))
    summarize(results).to_csv(OUT_DIR / "results_metrics.csv", index=False)
    summarize_costs(results).to_csv(OUT_DIR / "results_costs.csv", index=False)
    print(f"Saved results for {len(scenarios)} scenario(s), {args.runs} runs each, to {OUT_DIR}")


if __name__ == "__main__":
    main()
