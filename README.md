# Lullwater Preserve Decision-Support Model

A state-and-transition model on spatial patches, combined with cost-effectiveness
analysis, for comparing land-management interventions in Lullwater Preserve.
See `PROJECT_SPEC.md` for goals and phases, and `CLAUDE.md` for working rules.

## Getting your own copy

The code is MIT licensed (see `LICENSE`): you can copy, change and redeploy it, keeping the copyright notice.

1. **Fork** this repository on GitHub (button at the top right). The fork is your own copy, with the full history.
2. **Run it on your computer:** install [uv](https://docs.astral.sh/uv/), then
   ```bash
   git clone https://github.com/<your-username>/Lullwater-Decision-Model.git
   cd Lullwater-Decision-Model
   uv sync --extra dev
   uv run streamlit run app/dashboard.py
   ```
   The model runs from the files already in `data/`; no downloads are needed.
3. **Your own website (optional):** sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub and deploy
   your fork (steps under *Deploying* below). It is separate from the original site.
4. **Change the model:** inputs are in `data/parameters.csv` (each with a source); rules are in
   `src/lullwater/transitions.py`; plans and interventions in `src/lullwater/interventions.py`. Run `uv run pytest`
   after changes. `docs/model_structure.md` explains the model and `docs/decisions.md` why each choice was made.
5. **Rebuild the raw data (optional):** the large downloads are not in the repository; `scripts/download_*.py`
   fetch them again (see *Downloading public data*).

`CLAUDE.md` holds the working rules used when building this with Claude Code; edit the names in it if you use it.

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

## Editable lookup tables

- `data/habitat_types.csv`: allowed `habitat_type` codes. Add a row to add a type.
- `data/interventions.csv`: allowed `intervention_id` codes. Add a row to add an intervention.

## Coordinates and units

Geometries use NAD83 / Georgia West (EPSG:2240), which measures in US survey feet.
Patch attributes are stored in metres; use `geometry_area_m2()` and `feet_to_m()` in
`src/lullwater/db.py` to convert.

## Downloading public data

```bash
python scripts/download_all.py     # runs every script below in order
```

| Script | Source | Saves to `data/raw/` |
|--------|--------|----------------------|
| `download_boundary.py` | OpenStreetMap (Nominatim), way 34803794 | `osm/lullwater_boundary.geojson` (candidate boundary, not official) |
| `download_osm_features.py` | OpenStreetMap (Overpass) | `osm/osm_trails_water.json` (paths, streams, water) |
| `download_3dep_dem.py` | USGS 3DEP dynamic elevation service | `3dep/dem_3dep.tif` (~1 m DEM, EPSG:2240, metres) |
| `download_3dep_lidar.py` | USGS The National Map | `3dep_lidar/lidar_tiles.csv` (list only; `--download PROJECT` fetches tiles) |
| `download_nlcd.py` | MRLC NLCD 2021 (WCS) | `nlcd/` land cover + impervious, native 30 m Albers (EPSG:5070) |
| `download_soils.py` | USDA NRCS SSURGO (Soil Data Access) | `soils/` map units, aggregate attributes, components with K factor |
| `download_nhd.py` | USGS NHDPlus HR | `nhd/` flowlines, waterbodies, areas |
| `download_inaturalist.py` | iNaturalist API v2 | `inaturalist/inat_observations.jsonl` (all quality grades) |
| `download_ebird.py` | eBird API (needs `EBIRD_API_KEY`) | `ebird/` hotspots, species lists, last-30-day observations |

All scripts download the preserve boundary buffered by 250 m. Each folder gets a
`MANIFEST.json` recording the URL, date, size, and SHA-256 of every file; the manifests
are committed to Git, the data files are not.

To check the downloaded rasters (pixel counts and values inside the preserve):

```bash
python scripts/summarize_rasters.py
```

Note: the NLCD impervious file labels 0 as "no data", but 0 means 0% impervious.
`values_inside(..., zero_is_valid=True)` in `src/lullwater/rasters.py` handles this.

## Building the patches

```bash
python scripts/build_patches.py --force
```

Patches are management units traced from Map 7 (Vegetation Plan) of the 2002 Lullwater
Comprehensive Management Plan (`data/raw/emory/`). The script lines the scanned map up with
the preserve boundary, reads each zone from its legend colour, adds Candler Lake and Biology
Pond from OpenStreetMap, and computes slope, soil, and distances to trails and streams.
Check the result in `data/processed/map7_zones_check.png` (original map beside the traced
zones). Invasive and canopy cover are blank until sourced.

## Running the simulation and dashboard

```bash
python scripts/run_simulation.py          # starter scenarios, 1,000 runs each, saves CSVs to data/processed/
streamlit run app/dashboard.py            # build scenarios, run them, compare results in the browser
```

The dashboard lets you build scenarios from interventions, patches (or patch groups) and years,
then shows metric trajectories with 5th–95th percentile bands, costs, benefit per $10,000 of
present-value cost (3% or 7%), and a weighted score with adjustable metric weights.

## Deploying (Streamlit Community Cloud)

The dashboard runs from this repository as-is: `requirements.txt` (pinned from `uv.lock`, plus `-e .`) installs
everything, and the only data it reads at runtime are committed (`data/processed/lullwater.gpkg`,
`data/parameters.csv`, and three small source files under `data/raw/osm` and `data/raw/nhd`).

1. Push this repository to GitHub.
2. At https://share.streamlit.io, create an app from the repository: branch `main`, main file `app/dashboard.py`,
   Python 3.11 (Advanced settings).
3. In the app's Secrets, add `LULLWATER_READ_ONLY = "1"`. This hides saving and deleting shared assumption sets
   on the public site; visitors can still edit values, download them as a file and load the file again.
4. Every push to `main` redeploys the app.

To regenerate `requirements.txt` after changing dependencies:
`uv export --format requirements-txt --no-hashes --no-dev --no-emit-project`, then add `-e .` as the last line.
