# Lullwater Preserve Decision-Support Model

A state-and-transition model on spatial patches, combined with cost-effectiveness
analysis, for comparing land-management interventions in Lullwater Preserve.
See `PROJECT_SPEC.md` for goals and phases, and `CLAUDE.md` for working rules.

## Setup

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -e ".[dev]"
```

## Phase 1 commands

```bash
python scripts/create_empty_gpkg.py      # create data/processed/lullwater.gpkg (empty patches layer)
python scripts/validate_gpkg.py          # check the patches layer against the schema
python scripts/validate_parameters.py    # check data/parameters.csv
pytest                                   # run sanity tests
```
