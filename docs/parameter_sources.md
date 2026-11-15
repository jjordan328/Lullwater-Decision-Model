# Parameter sources and derivations

How each sourced value in `data/parameters.csv` was obtained. Values found by Claude are
entered with `verified_by` blank; Jack checks each source and fills in `verified_by`.

## Sources

- **Hanula, J.L., Horn, S., Taylor, J.W. (2009).** Chinese privet (*Ligustrum sinense*) removal and
  its effect on native plant communities of riparian forests. *Invasive Plant Science and
  Management* 2:292–300. https://research.fs.usda.gov/treesearch/34542
  Four riparian forests, Oconee National Forest area, Georgia Piedmont (Greene and Oglethorpe
  counties). Privet removed Oct 2005 by mulching machine or hand-felling; foliar 2% glyphosate on
  remaining privet in Dec 2006.
- **Hudson, J.R., Hanula, J.L., Horn, S. (2014).** Impacts of removing Chinese privet from riparian
  forests on plant communities and tree growth five years later. *Forest Ecology and Management*
  324:101–108. https://doi.org/10.1016/j.foreco.2014.04.013
  Same plots, resampled 2012.
- **Ulyshen, M.D., Horn, S., Hanula, J.L. (2022).** Decadal patterns of forest and pollinator recovery
  following the eradication of an invasive shrub. *Frontiers in Ecology and Evolution* 10:832268.
  https://doi.org/10.3389/fevo.2022.832268
  Same plots. No privet cover numbers; reports that herbicide was reapplied in 2017.
- **Turner, T.N., Dean, T.J., Kuehny, J.S. (2022).** Long-term suppression of hardwood regeneration
  by Chinese privet (*Ligustrum sinense*). *Frontiers in Forests and Global Change* 4:725582.
  https://doi.org/10.3389/ffgc.2021.725582
  Baton Rouge, Louisiana; Mississippi River floodplain terrace. Visual crown-cover estimates.
- **Ward, R.W. (2002).** Extent and dispersal rates of Chinese privet (*Ligustrum sinense*) invasion
  on the Upper Oconee River floodplain, north Georgia. Cited via Hanula et al. 2009 (secondary;
  the original could not be opened: Project MUSE verification page).

## INV_MAX_COVER (maximum invasive cover, % of patch area)

| | Value | Basis |
|---|---|---|
| low | 59 | Ward 2002 (via Hanula 2009): privet covered 59% of the Upper Oconee floodplain in 1999. Turner et al. 2022: mean 59.3% in 2009. |
| mid | 62 | Hudson et al. 2014: about 62% privet shrub cover on heavily infested untreated control plots. |
| high | 62.3 | Turner et al. 2022: mean 62.3% in 2019, no significant change from 2009 (i.e. cover had levelled off). |

Caveats: privet only, in floodplain/riparian forest. The range is narrow because two independent
systems agree, but there is no source for upland forest or for English ivy.

## INV_GROWTH_RATE (logistic r, per year)

Derived from regrowth after removal on the Hanula/Hudson plots. After removal plus the Dec 2006
herbicide follow-up, privet cover in the herbaceous layer was below 1% in June 2007 (Hanula et al.
2009). By 2012 it was about 3% on hand-felled plots and 7% on mulched plots (Hudson et al. 2014).

Solving the logistic equation for r over t = 5 growing seasons, with K = 62:

    r = (1/t) × ln[ I_t × (K − I_0) / (I_0 × (K − I_t)) ]

| | Value | Basis |
|---|---|---|
| low | 0.23 | hand-felled: I_0 = 1, I_t = 3 |
| mid | 0.32 | midpoint of low and high (Claude's choice; no source gives a central value) |
| high | 0.41 | mulched: I_0 = 1, I_t = 7 |

r changes by less than 0.001 for K anywhere from 59 to 62.3.

Caveats: I_0 was reported as "less than 1%", so using 1% makes these values **underestimates**.
They describe regrowth inside 2 ha cleared plots bordered by dense privet (a seed source), which
resembles a Lullwater patch next to untreated ground. They measure seedling-layer cover, not total
cover. Privet only.

## REMOVAL_EFFICACY (fraction of invasive cover removed by one treatment)

Applies to the full treatment tested by Hanula et al. 2009: mechanical removal (hand-felling or
mulching) followed about one year later by a foliar 2% glyphosate application.

| | Value | Basis |
|---|---|---|
| low | 0.97 | Herbaceous privet went from about 34% (control-plot level, Hudson et al. 2014) to "less than 1%": 1 − 1/34 ≈ 0.97. |
| mid | 0.985 | midpoint of low and high (Claude's choice) |
| high | 1.00 | Shrub-layer privet was "completely removed" by both methods (Hanula et al. 2009). |

Caveat: mechanical removal alone did **not** reduce privet in the herbaceous layer; the herbicide
follow-up was needed. So this efficacy is for the two-step package, not a single cut.

## INV_INIT_COVER_DEFAULT

Not sourced. Needs a field survey: no public dataset reports invasive cover for Lullwater.

## Erosion cover factors (RUSLE C)

Source: **Wischmeier, W.H., Smith, D.D. (1978).** *Predicting Rainfall Erosion Losses: A Guide to
Conservation Planning.* USDA Agriculture Handbook 537.
https://ars.usda.gov/ARSUserFiles/60600505/RUSLE/AH_537%20Predicting%20Rainfall%20Soil%20Losses.pdf

- **Table 11** (undisturbed forest): 75–100% canopy with 90–100% duff → C = 0.0001–0.001;
  45–70% canopy with 75–85% duff → 0.002–0.004.
- **Table 10** (pasture, range, idle land): C by canopy type and height, and percent ground cover
  (G = grass/litter, W = broadleaf weeds).
- p.33: disturbed (grazed, burned, harvested) woodland uses Table 10, reduced by a factor of 0.7
  for the forest's residual organic-matter effect.

Which table row fits each Map 7 habitat is Claude's judgement, pending Jack's approval:

| Parameter | low / mid / high | Table row used |
|---|---|---|
| Forest classes (oak, oak-beech, mixed, floodplain) | 0.0001 / 0.001 / 0.004 | Table 11 rows 1–2 (mid = top of row 1) |
| Turf | 0.003 / 0.003 / 0.013 | Table 10, no canopy, grass 95%+ / 80% |
| Turf with mature hardwood | 0.003 / 0.003 / 0.012 | Table 10, trees, 75% canopy, grass 95%+ / 80% |
| Oldfield | 0.003 / 0.012 / 0.039 | Table 10, tall weeds/short brush 50% canopy: G 95%+, G 80%, W 80% |
| Disturbed | 0.042 / 0.10 / 0.15 | Table 10, no canopy: G 60%, G 40%, W 40% |
| Wetland | 0.003 / 0.003 / 0.011 | Table 10, no canopy, 95%+: G, W (table not designed for wetlands) |
| After removal (I1) | 0.0021 / 0.0084 / 0.027 | Table 10, trees 75% canopy, G 95%+ / 80% / 60%, × 0.7 |

Open water has no C factor (no soil erosion).

## BANK_EROSION_REDUCTION

**Simon, A., Bankhead, N.L., Mahacek, V., Langendoen, E.J. (2009).** Quantifying reductions of
mass-failure frequency and sediment loadings from streambanks using toe protection and other means:
Lake Tahoe, USA. *Journal of the American Water Resources Association* 45(1):1–17.

1 m rock toe protection at 6 eroding sites, modelled with BSTEM using field-measured bank strength:
mean 87% reduction in bank erosion (s.e. 4.2%); reduction in sediment added to the stream 69–100%.
Values: low 0.69, mid 0.87, high 1.0. Caveat: modelled, not measured, and not a Piedmont stream.
No Southeastern monitoring study was found.

## TRAIL_EROSION_MULT

Not sourced yet. Jack chose to keep the multiplier (2026-11-15) rather than a C factor for trail
tread. For reference, AH 537 Table 10 gives C = 0.36–0.45 for bare ground (0% cover), which is roughly
30–4,500 times the C of the surrounding habitats here, so no single multiplier follows from the
handbook. A source that measures soil loss on trails relative to adjacent untrampled ground is needed.

## TRAIL_CORRIDOR_WIDTH

Not sourced. Best measured directly on Lullwater trails (tread width at a sample of points).
