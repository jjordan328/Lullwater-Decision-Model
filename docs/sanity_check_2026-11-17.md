# Sanity check and back-tests (2026-11-17)

Checks of the model's internals, its assumptions against data it was not fitted to, and its results.
Scripts: `scripts/backtest_invasives.py`, `scripts/backtest_canopy.py` (rerun any time). Model state: commit
08312fd (10 m canopy, habitat-specific spread, recovery delay, planting limited to cleared ground).

## Summary

| # | Check | Result | Verdict |
|---|---|---|---|
| 1 | Internal invariants (cover 0–100%, no-action cost 0, PV 7% ≤ PV 3% ≤ undiscounted) | All 7 plans pass | OK |
| 2 | Monte Carlo convergence (250 / 1,000 / 2,000 runs, 3 seeds) | Year-20 medians stable to ~0.1 points, except creek canopy for replanting plans (76.8–84.7%) | **Problem** (see 2) |
| 3 | Map 8 starting invasives vs iNaturalist sightings 2015–2026 | Invasive sightings 1.7× more likely inside Map 8 zones than other plant sightings (95% CI 1.06–2.75); 47% fall outside the zones | Weak but real skill |
| 4 | "Invasives only where mapped" vs iNaturalist | 0 invasive sightings among 45 plant sightings in the 4 land patches mapped at 0% | Supported (small sample) |
| 5 | Starting canopy (lidar ≥ 10 m) vs satellite TCC 2019, by patch | Correlation 0.70; lidar 3.8 points higher on average (5 m: 0.77, 8.9 points higher) | OK; supports 10 m |
| 6 | Forest canopy trend: hold-out (fit 2011–16, predict 2021) | Flat 2011–2017 (~84%), ~3-point drop in 2018, partial recovery; 2011–16 slope +0.03/yr vs −0.28 from the full series | **Problem** (see 6) |
| 7 | Open-land canopy trend hold-out | Predicted 2021 74.9%, actual 76.5% | OK |
| 8 | Canopy penalty for invasives vs satellite trends across forest patches | −0.014 pp/yr per 10% cover (SE 0.023; unweighted −0.027, SE 0.029) vs model −0.206 (−0.102 to −0.321) | **Problem** (see 8) |
| 9 | Cost arithmetic | Reproduces by hand (e.g. 14.3 acres × ($1,256 + $236) = $21.4k; 418 m × $1,108 = $462k) | OK |
| 10 | What drives the erosion index | 54% of the baseline index is bare trail tread; two small "disturbed" patches (P24, P28; 1.1 ha) another ~25% | Note |

## Details

**2. Replanting results are two-humped.** Creek-side canopy gain from replanting, 1,000 runs: 45% of runs gain
< 5 points, 34% gain 25–35 points, few in between (5th–95th percentile 0.1–30.7, median 9.4, mean 13.2).
Cause: `PLANT_YEARS_TO_CANOPY` is triangular 6.0 / 12.7 / 35.7 years, so P(delay > ~18 yr) ≈ 46%; in those
runs plantings never reach 10 m within the 20-year horizon. The median sits in the gap and moves with the
seed. The 35.7 comes from linearly extrapolating planted oak at 1.4 m after 5 years (Stanturf et al. 2009).
Options: replace the oak value with a sourced height-growth curve; or report replanting outcomes as
"chance of adding canopy by year 20" plus the mean, instead of the median.

**3–4. Map 8.** Sightings cluster along trails, so all other plant sightings are used as the effort baseline.
Invasive taxa on Map 8's legend (privet, ivy, Japanese honeysuckle, mimosa, elaeagnus, kudzu; n = 70, all
2017–2026) fall inside zones 53% of the time vs 40% for other plants. Implied invasive density inside zones
is only ~1.7× outside, while the model treats outside-zone land as invasive-free. Rank correlation between
mapped patch cover and the invasive share of sightings: 0.23 (17 patches). Elaeagnus is mostly outside zones
(1 of 10 inside). Field survey of current cover remains the most valuable data to collect.

**6. Forest canopy base rate.** `CANOPY_BASE_CHANGE_FOREST` (−0.276/yr) comes from a single step between
2017 and 2018 (consistent with storm damage, e.g. Tropical Storm Irma, Sept 2017), not a steady decline.
Projected as a straight line it assumes such losses recur about once a decade. Options: keep (storms do
recur); widen the range to include ~0; or model storm losses as occasional events.

**8. Invasive canopy penalty.** If `CANOPY_LOSS_PER_10PCT_INVASIVE` held for canopy cover, a forest patch at
50% invasive cover would trend ~1 point/yr below one at 0%; the satellite data show ~0.1. This agrees with the
Oconee study measuring basal area (mostly new small stems), not canopy cover. Caveats: cross-sectional, 13
patches, Map 8 is a 2002 extent proxy, and TCC may count evergreen privet as canopy. Options: refit the
penalty from TCC (≈ 0.01–0.03); keep the Oconee value as an upper bound; or ask faculty.

**10. Erosion.** Bare trail tread (C 0.39 vs forest 0.001) dominates, so invasive and planting plans barely
move the erosion index except in clearing years; bank stabilization moves it because it scales the whole
patch index. No erosion data exist to back-test the index.

## Not yet back-tested

- **Canopy change from lidar 2010 → 2019 (done in limited form, `scripts/backtest_lidar_2010.py`).** The 2010
  DeKalb survey was flown leaf-off at low density (53% of 1 m cells have a return vs 84% in 2019), so canopy
  cover cannot be compared. Coarse check instead: share of 5 m cells with any return ≥ 10 m, all 29 patches.
  Land overall 90.2% (2010) → 94.7% (2019). Forest patches stable or rising; only P01 (−7.6) and P09 (turf, −18.7)
  lost tall-tree cells. Open patches rose 15–39 points (oldfield, disturbed, wetland, turf with trees). Because
  leaf-off data undercount trees, increases are inflated and only losses are reliable. Verdict: no sign of
  widespread tall-tree loss 2010–2019, consistent with the widened forest rate; open-land canopy gain direction
  confirmed. The last tile (000963) did not finish downloading (USGS stalled) and was not needed.
- **Invasive spread rate.** No repeat survey of Lullwater invasives exists; Map 8 (2002) vs a new field survey
  would test `INV_SPREAD_RATE` directly.
- **Erosion, costs, removal efficacy at Lullwater.** No local data.

## Follow-up

- 2026-11-17: item 8 acted on. Jack set `CANOPY_LOSS_PER_10PCT_INVASIVE` to 0 / 0.014 / 0.206 (satellite estimate as best guess, Oconee value as upper bound).
- 2026-11-17: item 6 acted on. `CANOPY_BASE_CHANGE_FOREST` widened to −0.480 / −0.276 / +0.027 (pre-storm trend as the high end).
- 2026-11-17: item 2 acted on. `PLANT_YEARS_TO_CANOPY` 6.0 / 14.6 / 21.9 (Frey et al. 2018 synthesis replaces the 35.7-yr oak extrapolation); `CANOPY_GROWTH_PLANTED` re-derived for 10 m (16.31 / 58.89 / 58.89, crown closure by year 20).
