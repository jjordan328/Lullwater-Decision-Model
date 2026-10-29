# Lullwater Preserve Decision-Support Model — Project Spec

Owner: Jack (Emory University, Environmental Science – Social Science & Policy)
Status: Draft v0.1 — scope and parameter values are placeholders until reviewed by Jack

---

## 1. Background and decisions so far

**Goal:** Build a database and model of Lullwater Preserve (Emory University, Atlanta, GA) that can simulate the effects of interventions and land management decisions, identify the most valuable interventions, and compare the costs and benefits of different options.

**Deliverables:**
1. A working basic version of the model (Phases 1–4 below).
2. A written outline/proposal for a more advanced model (Phase 5).

**Key decisions:**
- **This is a decision-support tool, not a full ecosystem simulator.** The core loop is:
  divide the preserve into patches → describe each patch's current condition → define how each intervention changes a patch over time → sum costs and benefits → compare options.
- **Method:** a state-and-transition model on spatial patches, combined with cost-effectiveness analysis. Monte Carlo simulation over parameter ranges, so outputs are ranges, not single numbers.
- **AI writes code; humans make decisions.** Jack (and any collaborators) decides the scope, the parameter values, the model assumptions, and the interpretation of results. AI-generated numbers are never used as parameters without a verified source.
- **Build on existing Emory plans** rather than starting from scratch:
  - Lullwater Comprehensive Management Plan (2002): sections on streams & lakes, native plant habitat, invasive species (Chinese privet noted as dominating forest edges and floodplains), wildlife, teaching/research areas, recreation, residential areas; appendices on history, wildlife species, and usage data. https://sustainability.emory.edu/resources/lullwater-comprehensive-management-plan
  - Emory Forest Management Plan (2010): goals include forest connectivity along the South Peachtree Creek corridor.
  - 2017 Land Classification Plan and 2021 Framework Plan.
  - Habitat types reported by Emory: oak and oak-beech hardwood forest, mature hardwood forest, mixed forest, floodplain forest, wetlands, turf.
- **Stakeholders to consult early:** Emory Office of Sustainability, Campus Services grounds staff, Environmental Sciences faculty working in Lullwater. Ask what decisions they face, what unpublished data they hold, and whether fieldwork needs permission.

---

## 2. Starter scope (DRAFT — Jack to confirm or edit)

### Interventions (3–5)
| ID | Intervention | Notes |
|----|-------------|-------|
| `I0` | No action (baseline) | Required for every comparison |
| `I1` | Invasive removal (privet / English ivy), with follow-up removal cycles | One-time vs. repeated removal as variants |
| `I2` | Native replanting after removal | Can be combined with I1 |
| `I3` | Streambank stabilization | Floodplain/stream-adjacent patches only |
| `I4` | Trail closure or rerouting | Reduces trampling/erosion; affects access metric |

### Outcome metrics (3–5)
| ID | Metric | Unit |
|----|--------|------|
| `M1` | Invasive plant cover | % of patch area |
| `M2` | Native canopy cover | % of patch area |
| `M3` | Erosion / sediment risk | relative index (0–1), RUSLE-inspired |
| `M4` | Habitat connectivity | index along the creek corridor |
| `M5` | Visitor access | trail length open / accessible area |

### Time horizon
10–20 years, annual time steps.

---

## 3. Phases

### Phase 1 — Database
- Spatial data in a **GeoPackage** (move to PostGIS only if needed).
- Core layer: **patches** (polygons) with attributes: `patch_id`, `habitat_type`, `area_m2`, `slope_mean`, `soil_type`, `invasive_cover_pct`, `canopy_cover_pct`, `dist_to_trail_m`, `dist_to_stream_m`, `data_source`, `verified_in_field` (bool), `notes`.
- Supporting layers: preserve boundary, trails, streams/lake, interventions applied.
- Public data to pull (run on Jack's machine): USGS 3DEP LiDAR (terrain, canopy height), NLCD land cover, NRCS gSSURGO soils, iNaturalist and eBird observations (via APIs).
- Field-verify a sample of patches; mark them `verified_in_field = true`.

### Phase 2 — Parameter table
- Single file: `data/parameters.csv`.
- Columns: `param_id`, `description`, `intervention_id`, `habitat_type`, `unit`, `low`, `mid`, `high`, `source`, `source_type` (literature / staff / faculty / expert_guess), `verified_by`, `date_added`, `notes`.
- Examples: privet regrowth rate after removal, planted-native survival rate, removal cost per acre, labor hours per acre, bank stabilization cost per linear meter.
- **Rule:** no row without a `source`. Placeholder rows are allowed only with `source_type = placeholder`, and the model must warn when placeholders are used.

### Phase 3 — Simulation
- Python. Each patch steps forward year by year under a chosen intervention plan.
- Transition rules are plain, readable functions (one per process: invasive spread, removal effect, planting survival, erosion change).
- Monte Carlo: sample each parameter from its low/mid/high range (triangular distribution by default), N runs per scenario.
- Output per scenario: metric trajectories with median and 5th–95th percentile bands, plus total cost.

### Phase 4 — Comparison and interface
- Rank interventions by benefit per dollar for each metric, plus an optional weighted multi-criteria score with user-set weights.
- Sensitivity analysis: which parameters most change the rankings? (This shows which data are worth collecting next.)
- Simple dashboard (Streamlit) to choose interventions, patches, and weights, and to view results.

### Phase 5 — Advanced model proposal (written document)
Possible extensions: finer spatial resolution, hydrology/erosion modeling (SWAT or full RUSLE), species distribution models, remote-sensing updates, spatial spread between neighboring patches, and budget-constrained optimization.

---

## 4. Proposed folder structure

```
lullwater-model/
├── CLAUDE.md
├── PROJECT_SPEC.md
├── README.md
├── pyproject.toml
├── data/
│   ├── raw/            # downloaded source data (gitignored if large)
│   ├── processed/      # lullwater.gpkg
│   └── parameters.csv
├── src/lullwater/
│   ├── __init__.py
│   ├── db.py           # load/save patches, schema checks
│   ├── params.py       # load + validate parameter table
│   ├── transitions.py  # transition rules (plain functions)
│   ├── interventions.py
│   ├── simulate.py     # time stepping + Monte Carlo
│   ├── compare.py      # cost-effectiveness, rankings, sensitivity
│   └── metrics.py
├── scripts/            # data download / prep scripts
├── app/
│   └── dashboard.py    # Streamlit
├── tests/
└── docs/
    ├── decisions.md    # log of modeling decisions and who made them
    └── advanced_model_proposal.md
```

---

## 5. Immediate next steps
1. Jack reviews and edits Section 2 (interventions and metrics).
2. Set up the repo, environment, and folder structure (Phase 1 scaffold).
3. Define the patch schema and create an empty GeoPackage with a validation script.
4. Create `parameters.csv` with columns and placeholder rows, plus a validator.
5. Draft emails to the Office of Sustainability / grounds staff / faculty.
