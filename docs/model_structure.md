# Model structure (approved by Jack 2026-11-15; see docs/decisions.md)

Each patch steps forward one year at a time. Every rule below is a plain function in
`src/lullwater/transitions.py` (Phase 3). Parameter IDs refer to rows in `data/parameters.csv`.
Nothing here is final until Jack approves it and it is logged in `docs/decisions.md`.

Notation: `I` = invasive cover (% of patch), `C` = native canopy cover (% of patch), `t` = year.

## M1 Invasive cover

**Spread (every year):** invasive cover grows fastest at middle values and
levels off as the patch fills up (logistic growth).

    I[t+1] = I[t] + r × I[t] × (1 − I[t] / INV_MAX_COVER)

The rate r depends on the patch (Jack, 2026-11-17; `invasive_rate` in transitions.py):

| Patch | r |
|---|---|
| No invasives mapped at the start (Map 8 = 0%) | 0 — invasives are only simulated where they were mapped |
| Mowed turf (`turf`) | 0 — cover stays at the mapped value |
| Cleared at least once (I1) | `INV_GROWTH_RATE` (0.23/0.32/0.41): regrowth from seedbank and neighbours, measured on cleared plots |
| Untreated upland forest (oak, oak-beech, mixed) | `INV_SPREAD_RATE_UPLAND` (0.019/0.024/0.028): Jack's estimate, 20% below the floodplain rate |
| Other untreated land | `INV_SPREAD_RATE` (0.024/0.030/0.035): spread of invaded extent, Ward 2002 |

The earlier version used the cleared-plot regrowth rate everywhere, which took nearly every patch, including
mowed lawn, to the 62% ceiling within 20 years, and was inconsistent with Map 8: at r = 0.32 a patch mapped
at 10% in 2002 would already be near 62% today; at r = 0.03 it would be near 17%.

**Removal (I1, in each treatment year):** a treatment removes a fixed fraction of the cover present.

    I_after = I[t] × (1 − REMOVAL_EFFICACY)

Regrowth after removal then follows the spread rule from the reduced cover. Follow-up cycles
(e.g. every year for 3 years) are scenario settings, not parameters.

**Starting cover:** percent of each patch's area inside an invasive zone on Map 8 of the 2002
plan (Jack, 2026-11-16; `src/lullwater/invasives_map.py`). This is a 2002 extent proxy, not a measured
density, and the palest Map 8 fills (kudzu, "multiple invasive" hatching) are mostly not detected, so it
probably underestimates today's cover. Field data will replace it; `INV_INIT_COVER_DEFAULT` is only used
for a land patch with no value.

## M2 Native canopy cover

**Background change (every year):** canopy changes by a fixed amount per year (net of growth,
regeneration, and mortality), reduced where invasives are dense (English ivy loads and kills
trees; privet suppresses tree seedlings).

    C[t+1] = C[t] + CANOPY_BASE_CHANGE_<group> − CANOPY_LOSS_PER_10PCT_INVASIVE × ((I[t] − I[0]) / 10)

where <group> is FOREST for oak, oak-beech, mixed and floodplain forest patches and OPEN for the other
land patches (Jack, 2026-11-16). Both rates are measured at Lullwater from the USFS Tree Canopy Cover
series 2011–2021 (`scripts/canopy_trend.py`). Because those rates already include the invasives present
at the start, only the change in invasive cover since year 0 is penalized (re-centred, Jack 2026-11-16):
spread beyond the starting cover lowers canopy, removal below it raises canopy.
Removal only raises canopy once `PLANT_YEARS_TO_CANOPY` years have passed since the patch was first cleared
(Jack, 2026-11-17): the Oconee removal study found the extra basal area came mostly from new stems, which take
years to reach canopy height. Until then the canopy rule uses the starting cover (no gain). Spread above the
starting cover still lowers canopy immediately.

**Canopy cover data:** share of 1 m lidar cells (USGS 3DEP, April 2019) whose tallest return is at least
**10 m** above ground (Jack, 2026-11-17; was 5 m). Floodplain privet forms a midstory up to about 10 m
(Ulyshen et al. 2022), and at 5 m floodplain patches had 8–26% of their area topped by 5–10 m vegetation
against 3–5% in upland forest, so privet was being counted as tree canopy. Floodplain canopy fell most
(P03 82 → 59%, P11 86 → 73%); upland forest by 3–5 points.
Starting invasive cover is first capped at the growth ceiling `INV_MAX_COVER` drawn for the run (Jack, 2026-11-16),
so a patch mapped above the ceiling (P11, 89.5%) holds steady with no action instead of falling to it.

clamped to 0–100%.

**Replanting (I2):** planted trees that survive add canopy once established.

    surviving share after y years = PLANT_SURVIVAL_Y1 × PLANT_SURVIVAL_ANNUAL^(y − 1)
    extra canopy per year (after PLANT_YEARS_TO_CANOPY) = CANOPY_GROWTH_PLANTED × surviving share

`PLANT_DENSITY` and costs per plant set the cost of planting.

Planting covers only the ground cleared of invasives that has no tall canopy overhead (Jack, 2026-11-17): the
plantable share of a patch = invasive cover removed at its first clearing ÷ 100 × (1 − canopy ÷ 100) at that time,
assuming invasives are spread evenly under and between trees (e.g. P11: 0.61 × 0.27 ≈ 0.17). The whole-patch gain above
is multiplied by that share, plantings can add at most share × 100 points in total, and plant and upkeep costs
are charged on that share of the patch's acres. A plan that plants an area not cleared in the same or an
earlier year is rejected. Clearing is applied before planting within a year.

## M3 Erosion risk (relative index, RUSLE-inspired)

RUSLE estimates soil loss as A = R × K × LS × C × P. For comparing patches and scenarios
within one preserve, rainfall erosivity R is the same everywhere, so it cancels out. The index is

    erosion_index = K × LS × Cfactor × trail_multiplier × bank_multiplier

rescaled to 0–1 across all patches in the baseline (no-action) year 0.

- `K` (soil erodibility): from SSURGO data (`kwfact`), no parameter needed.
- `LS` (slope length and steepness): RUSLE slope steepness S from the 1 m DEM, with a fixed slope
  length equal to the RUSLE unit plot (72.6 ft), so L = 1 (Jack, 2026-11-15). Stored per patch as `ls_factor`.
  `K` is stored as `k_factor`. Candler Lake Island (P14) has no K (SSURGO maps it as Water).
- `Cfactor` (cover): by habitat, `RUSLE_C_*` rows. In a removal year, the share of the patch cleared
  (invasive cover removed ÷ 100) has C = `RUSLE_C_AFTER_REMOVAL` (bare soil temporarily exposed) and the rest
  keeps its habitat C (Jack, 2026-11-17). A follow-up that removes little cover therefore exposes little soil.
- Trails: the part of a patch within `TRAIL_CORRIDOR_WIDTH` of an open trail is treated as bare soil,
  C = `RUSLE_C_BARE_TRAIL` (Jack, 2026-11-16). As a multiplier on the patch: 1 + share × (C_bare / C_patch − 1),
  so the effect is largest under forest. Closing a trail (I4) removes it.
- Streambanks (I3): in a patch whose streambank is stabilized, the whole patch index is multiplied
  by `bank_multiplier = 1 − BANK_EROSION_REDUCTION`; otherwise `bank_multiplier = 1` (Jack, 2026-11-16).
  This treats the stream-side patch's erosion as mostly bank erosion. Bank erosion is not reported
  as a separate sub-metric.

## M4 Tree canopy along the creek

Stream-side patches are the land patches the NHD creek line crosses (P01, P04, P08, P11; Jack,
2026-11-16). The measure is their tree canopy cover, averaged with each patch weighted by the length of
creek (NHD South Fork Peachtree Creek) inside it (Jack, 2026-11-17; length weighting: Claude). P11 holds
351 of the 418 m of creek, so it dominates.

This replaced a pass/fail connectivity share (creek length through patches with canopy ≥ 60%,
`CONNECT_CANOPY_THRESHOLD`), which only moved when a patch crossed 60% and, after the spread-rate fix,
was 1.0 in every plan. The threshold parameter is no longer used.

## M5 Visitor access

Length of open trail (from OSM) in metres. Closing a trail removes its length; rerouting adds the
new length. No parameters beyond the trail layout chosen in each scenario.

## Costs

Costs are summed per scenario over the time horizon, using the `COST_*` and `LABOR_*` rows,
discounted at 3% and at 7% (`DISCOUNT_RATE_3`, `DISCOUNT_RATE_7`; OMB Circular A-4, 2003), reported side by side. All costs in 2026 US dollars.

## Simulation (src/lullwater/simulate.py)

- Horizon: 20 years (Jack, 2026-11-16). Year 0 is the starting state; actions can happen in years 1–20.
- Order within each year: apply that year's actions (removal, planting, bank work, trail closure);
  canopy change (using invasive cover after any removal); invasive spread; record metrics.
- Open-water patches are left out of the invasive, canopy and erosion rules (no invasives in water, no
  RUSLE cover factor); the creek through Candler Lake is left out of the creek corridor.
- Preserve-wide metrics are area-weighted means over land patches (erosion: land patches with K and LS).
- Costs: removal = `COST_REMOVAL_INITIAL` per acre the first time a patch is treated, `COST_REMOVAL_FOLLOWUP`
  after; planting = `PLANT_DENSITY` × cleared acres × `COST_PLANTING_PER_PLANT`, plus `COST_PLANTING_MAINT` per cleared acre
  each year until `PLANT_YEARS_TO_CANOPY`; bank work = `COST_BANK_STABILIZATION` × creek length in the patch;
  trail closure = `COST_TRAIL_CLOSURE` × trail length. Year 1 is undiscounted. Volunteer labour
  (`LABOR_REMOVAL_INITIAL` × `VOLUNTEER_HOUR_VALUE`) is reported separately, not added to cost.
- Trail rerouting (part of I4) is not simulated yet: it needs the new trail's route.
- Scenarios: built in the dashboard (Jack, 2026-11-16); until then, Python objects in
  `src/lullwater/interventions.py`. Draft starter scenarios (Claude, pending Jack's review), from the 2002
  plan's recommendations: S1 floodplain privet removal (P01, P03, P11) in years 1–2; S2 the same plus
  follow-up every 3 years (5, 8, 11, 14, 17); S3 maintained removal on every land patch with starting
  invasive cover ≥ 30%; S4 = S2 + replanting the floodplain patches in year 2; S5 streambank stabilization
  on the creek patches (P01, P04, P08, P11) in year 1; S6 = S4 + S5. Trail closure (I4) is left out until
  its cost is known.

## Uncertainty

Each run samples every parameter once from a triangular distribution (low, mid, high), as set in
PROJECT_SPEC.md, and uses that draw for every patch, year and scenario (Jack, 2026-11-16), so scenarios
are compared under the same conditions. 1,000 runs per scenario by default. Runs that use placeholder parameters print a warning listing them; runs that need
a parameter with no values stop.

## Interventions added 2026-12-01

- **Planting (I2), revised:** seedlings go into open ground, the share of a patch with no canopy overhead and no
  invasive thicket: (1 - canopy/100) x (1 - invasive/100), minus ground already planted. No clearing is needed;
  clearing first frees more ground. Optional tree shelters (without: cheaper, first-year survival x 0.82).
- **Prescribed burn (I5):** chosen intensity class (low / medium-low / medium-high / high, Brose & Van Lear 1998)
  and season (winter / spring / summer). In the burn year: invasive cover x (1 - kill); fast regrowth only back to
  the pre-burn cover, then normal spread. Canopy trees are killed only if the plan marks the burn as meant to open
  the canopy. Erosion C for the burned share = max(habitat C, AH537 Table 10 C at the remaining litter cover x 0.7),
  with litter recovering to 75% over 4 years. Floodplain burns affect 63% of the area. Cost per acre plus firebreak
  on the outer edge of the areas burned together.
- **Larger nursery trees (I6):** a number of trees per area; survivors (2%/yr deaths years 1-5, 1% after) add crown
  area once past 10 m, growing linearly to full crown 20 years after planting, capped at the open ground at planting.
- **Turf to woodland (I7):** turf areas only; planting as I2 plus site preparation; the area is no longer mown, so
  mapped invasives spread at the normal rate.
- **Mulch (I8):** in a clearing year, the extra erosion from exposed soil is multiplied by the mulch factor.
- **Goat grazing (I9):** invasive cover x (1 - efficacy) in each grazed year; normal spread continues.
