# CLAUDE.md — Lullwater Preserve Decision-Support Model

Read `PROJECT_SPEC.md` at the start of every session. It holds the goals, scope, phases, and folder structure.

## Roles
- **Jack makes all decisions** about scope, interventions, metrics, parameter values, modeling assumptions, and interpretation of results.
- **Claude writes code** and suggests options, but does not silently make modeling decisions. When a choice affects results (a distribution, a formula, a default value, a weighting), stop and ask, offering 2–3 options with trade-offs.
- Log every modeling decision Jack makes in `docs/decisions.md` (date, decision, reason, alternatives considered).

## Data and parameter rules (most important)
- **Never invent ecological rates, costs, or other parameter values.** If a number is needed and none is sourced, add a row to `data/parameters.csv` with `source_type = placeholder` and tell Jack.
- Every parameter needs `low`, `mid`, `high`, and a `source`.
- The model must print a visible warning listing any placeholder parameters used in a run.
- Do not overwrite raw data in `data/raw/`. Processing scripts write to `data/processed/`.

## Code style
- Python 3.11+. Use `geopandas`, `shapely`, `pandas`, `numpy`, `pytest`, and `streamlit`; ask before adding other dependencies.
- Keep model logic in plain, readable, well-commented functions. Jack must be able to explain every equation, so write a one-line plain-English docstring for each transition rule.
- Avoid clever abstractions; prefer simple and explicit.
- **When editing code, provide complete file replacements, not diff-style partial edits.**
- Give explicit terminal commands and step-by-step instructions when Jack needs to run something.

## Testing
- Write a sanity test for each transition rule. Example: with no intervention, invasive cover grows at the assumed rate; with removal, it drops by the assumed amount.
- Run `pytest` after changes and report results.
- A model that runs without errors can still be wrong; flag anything whose output looks implausible.

## Git
- Commit after each working step with a clear message.
- Keep large raw data files out of Git (use `.gitignore`).

## Working style
- Work phase by phase as laid out in `PROJECT_SPEC.md`. Don't jump ahead to the dashboard or advanced features before the database and parameter table exist.
- At the end of each session, summarize what was done, what's next, and any open decisions for Jack.
