# Modeling decisions log

Every decision that affects model results is recorded here: who made it, when, why,
and what alternatives were considered.

| Date | Decision | Made by | Reason | Alternatives considered |
|------|----------|---------|--------|-------------------------|
| 2026-10-29 | Build a decision-support tool (patch state-and-transition + cost-effectiveness), not a full ecosystem simulator | Jack | Feasible scope; answers the management question directly | Full ecosystem/process simulator |
| 2026-10-29 | Start from Emory's existing plans (2002 Lullwater Comprehensive Management Plan, Forest Management Plan) | Jack | Builds on existing institutional knowledge and priorities | Start from scratch |
| 2026-10-29 | No parameter value enters the model without a source | Jack | Credibility; avoid AI-invented numbers | — |
| 2026-10-29 | Project CRS is NAD83 / Georgia West, US survey feet (EPSG:2240). Patch attributes stay in metres (`area_m2`, `dist_*_m`), converted from feet in `db.py` | Jack | Matches local Georgia GIS data | NAD83 / UTM 16N (EPSG:26916), metres |
| 2026-10-29 | Placeholder parameters may leave low/mid/high blank. A run that needs a blank parameter will stop and list it. A run using a placeholder that has values prints a warning | Jack (delegated to Claude: "do what you think is best") | Nobody has to make up a number, and the model can't quietly run on missing values | Require numbers for every placeholder |
| 2026-10-29 | Habitat types limited to Emory's six (`data/habitat_types.csv`); add or rename types by editing that file | Jack | Use Emory's own classification for now, but keep it flexible | Free text; fixed list in code |
| 2026-10-29 | Intervention IDs read from `data/interventions.csv` (I0–I4 from the draft Section 2), not hard-coded | Jack (delegated to Claude) | Changing the intervention list should only require editing one file | Fixed list in code |
| 2026-11-15 | Add `rasterio` as a dependency for reading and processing rasters (DEM, NLCD) | Jack | Needed to check and process raster data; geopandas does not read rasters | No raster library (blocks processing) |
| 2026-11-15 | Patches = management units drawn from Emory plans / grounds staff (Option C), not a grid or a data overlay | Jack | Results map onto how Emory actually manages the preserve; most credible for a proposal | Regular grid (A); overlay of NLCD, soils, slope, stream and trail zones (B) |
