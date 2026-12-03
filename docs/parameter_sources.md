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

## INV_SPREAD_RATE (logistic r, per year, untreated patches)

Ward (2002, *Southeastern Geographer* 42(1):29–48) mapped privet-invaded extent on 1,327 ha of the Upper
Oconee River floodplain from historical aerial photographs: 51% invaded in 1951, 59% in 1999 (abstract; the
same figures are cited by Hanula, Horn & Taylor 2009). This is spread of invaded **area**, the same kind of
measure as the Map 8 starting values. Logistic r over t = 48 years with K = 62 (`INV_MAX_COVER` mid):

| | Value | Basis |
|---|---|---|
| low | 0.024 | 51.5% → 58.5% (rounding of reported values) |
| mid | 0.030 | 51% → 59% |
| high | 0.035 | 50.5% → 59.5% |

With K = 62.3, r = 0.029; the result is sensitive to K because 59% is close to the ceiling. Only the abstract
was available (Project MUSE blocked automated access), so the rate is derived from the two reported extents,
not from Ward's own dispersal-rate figures. Floodplain; used for all untreated land except upland forest and turf.
Derivation by Claude (2026-11-17).

## INV_SPREAD_RATE_UPLAND (logistic r, per year, untreated upland forest)

0.019 / 0.024 / 0.028 = `INV_SPREAD_RATE` × 0.8. Jack's expert estimate (2026-11-17): upland spread is
"slightly less" than floodplain, 20% less. No published upland rate was found. Supporting context: privet prefers
low, wet sites but invades uplands (USDA APHIS weed risk assessment; Wang, Grant et al. 2012 FIA determinants:
invasion more likely within 300 m of water); Merriam & Feil (2002, *Biological Invasions* 4:369–373) report
privet advancing ~30 m under the canopy of a western North Carolina mixed hardwood forest over 20 years, but
give no cover rate. No rate was found for English ivy.

## INV_GROWTH_RATE: now regrowth after clearing only

Since 2026-11-17 this rate applies only to patches that have been cleared (I1). It was measured on cleared
plots next to dense privet, which is what it describes.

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

## INV_INIT_COVER_DEFAULT and starting invasive cover

Every patch now gets `invasive_cover_pct` from Map 8 (Invasive Plants Plan) of the 2002 Lullwater
Comprehensive Management Plan (Jack, 2026-11-16), so the default is not used. Method: Map 8 is georeferenced
like Map 7 (boundary fit median 4.2 m); invasive fills are found by their yellow/tan tint, (R+G)/2 − B,
averaged over a 7-pixel (~15 m) window with drawn lines ignored; tint ≥ 20 counts as invasive. Legend
swatch tints: privet 47.6, English ivy 34.5, Japanese honeysuckle 85.1, mimosa 39.2, elaeagnus 47.2, kudzu
10.3, multiple invasive 12.7; paper −1 to 6. So kudzu and "multiple invasive" zones (pale hatching, e.g.
around the central and southeast hills) are mostly missed. Check image: `data/processed/map8_invasives_check.png`.
Results: 0–89% by patch; land area-weighted mean 28.5%; P11 (floodplain forest) 89%. Limitations: extent,
not density; 2002, 24 years old; hatched classes missed. A field survey would replace it.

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

## RUSLE_C_BARE_TRAIL (replaces TRAIL_EROSION_MULT)

Jack chose to base trail erosion on bare soil (2026-11-16), after no study comparing hiking-trail erosion
with untrampled ground could be found and opened. Source: Wischmeier & Smith (1978), AH 537, Table 10, 0%
ground cover: trees without low brush (drop height 13 ft) at 75% canopy C = 0.36 (low), 50% canopy 0.39
(mid), no appreciable canopy 0.45 (high). The trail-corridor multiplier is C_bare / C_patch, about 90–4,500×
under forest, 30–150× on turf and wetland, 3–10× on disturbed ground. This likely overstates erosion from
compacted, well-used tread (bare-soil C assumes loose bare soil).

## TRAIL_CORRIDOR_WIDTH

Source: **Marion, J.L., Olive, N. (2006).** *Assessing and Understanding Trail Degradation: Results from
Big South Fork National River and Recreational Area.* National Park Service Final Research Report
(USGS). https://pubs.usgs.gov/unnumbered/5200309/research_feb2006.pdf

Table 6 (point sampling, n = 827): mean tread width bike 23.8 in (0.60 m), hiking 32.1 in (0.82 m,
95% CI 30.0–34.2 in), horse 81.3 in, ATV 104.3 in, all trails 59.6 in (1.51 m). Low/mid/high =
0.60 / 0.82 / 1.51 m. Lullwater's OSM trails are footways and paths (4,647 m) plus 34 m of cycleway,
so the hiking mean is the mid value. A tread-width survey at Lullwater would replace this.

## Planting (I2)

Sources:
- **Steele, K.L., Kabrick, J.M., Dey, D.C., Jensen, R.G. (2013).** Restoring riparian forests in the
  Missouri Ozarks. *Northern Journal of Applied Forestry* 30(3):109–117.
  https://www.fs.usda.gov/nrs/pubs/jrnl/2013/nrs_2013_steele_001.pdf
  4,501 seedlings of 13 bottomland species on old-field riparian sites, herbicide or cover-crop
  weed control, ~3 m × 3 m spacing. First-year survival 93% overall, 84% after year 2; oaks 81–92%
  after 2 years.
- **Hilbert, D.R., Roman, L.A., Koeser, A.K., Vogt, J., van Doorn, N.S. (2019).** Urban tree
  mortality: a literature review. *Arboriculture & Urban Forestry* 45(5):167–200.
  https://www.fs.usda.gov/nrs/pubs/jrnl/2019/nrs_2019_hilbert_001.pdf
  Planted cohorts, annual mortality: establishment phase (first 5 years) median 6.6–7.0%
  (quartiles about 4–10%); post-establishment median 2.8–3.8%. Urban streets, yards and parks,
  not forest restoration.
- **NRCS Alabama Conservation Practice Standard 612, Tree/Shrub Establishment (January 2018).**
  https://efotg.sc.egov.usda.gov/api/CPSFile/24950/612_AL_CPS_Tree-Shrub_Establishment_2018
  Hardwoods at 300–700 trees per acre; 65% survival at the end of the first growing season is
  acceptable. (Georgia's version could not be found online.)

| Parameter | low / mid / high | Basis |
|---|---|---|
| PLANT_DENSITY (plants/acre) | 300 / 450 / 700 | AL 612 range; Steele spacing (1,111/ha) |
| PLANT_SURVIVAL_Y1 | 0.65 / 0.93 / 0.96 | AL 612 acceptable minimum; Steele 93%; Hilbert 1st quartile |
| PLANT_SURVIVAL_ANNUAL | 0.90 / 0.93 / 0.97 | Steele year 2 (84/93); Hilbert establishment median; Hilbert post-establishment median |

Caveats: Steele et al. is Missouri old-field riparian ground with active weed control; Lullwater
plantings would go into cleared privet ground under existing canopy (shadier, with deer browse
not accounted for). An earlier Maryland study (Sweeney & Czapka 2004) reportedly found much lower
survival without protection, but its PDF could not be retrieved, so it is not used.

## Canopy (not yet sourced)

- **CANOPY_BASE_CHANGE_FOREST / _OPEN** (Jack chose separate rates, 2026-11-16): measured at Lullwater
  from the USDA Forest Service / NLCD Tree Canopy Cover series, v2021-4, annual 2011–2021, 30 m (MRLC,
  `scripts/download_tree_canopy.py`; trend from `scripts/canopy_trend.py`). Least-squares slope of the yearly
  mean canopy of cells inside each group's patches; low/high = 95% confidence interval (t, 9 df).
  Forest: −0.276 %-points/yr (−0.480 to −0.072). Open land: +0.481 (+0.289 to +0.673). All land: −0.171
  (−0.365 to +0.024). The forest series is flat at ~84% through 2017, drops ~3 points in 2018 and partly
  recovers by 2021, so the forest slope rests largely on that one step (cause not checked; a storm is one
  possibility). These are net changes under current conditions, including today's invasives, so they overlap
  with the invasive penalty. The 2010 vs 2019 lidar comparison was rejected (leaf-off vs leaf-on).
- **CANOPY_LOSS_PER_10PCT_INVASIVE = 0 / 0.014 / 0.206 %-points per year per 10% invasive cover** (revised
  2026-11-17, Jack: best guess from Lullwater's satellite canopy trends, Oconee study as the upper bound; see
  docs/sanity_check_2026-11-17.md item 8. Across 13 forest patches, the 2011–2021 TCC canopy slope falls by
  0.014 points/yr per 10% Map 8 invasive cover (SE 0.023). The Oconee-derived value below is now the high end.)
  Earlier derivation, now the high value: (re-derived 2026-11-17 with Lullwater forest canopy 86.5% at the 10 m threshold, was 91.2% at 5 m; previously 0.108 / 0.218 / 0.339)
  (Jack chose the Oconee study, 2026-11-16; derivation by Claude). Basal area 13 years after privet removal:
  restored 34.73 ± 0.76, still-invaded 28.05 ± 2.66 m²/ha, a 19.2% deficit (9.6–28.5% using ± values).
  Assumes canopy cover scales with basal area. Penalty = deficit × 91.2% (Lullwater forest lidar canopy,
  area-weighted) / 13 years / (privet cover / 10), with privet cover 62.3 / 62 / 59% (INV_MAX_COVER sources).
  Privet in floodplain only; English ivy is not covered. Because the canopy trends were measured with today's
  invasives present, this penalty double-counts their current effect.
- **PLANT_YEARS_TO_CANOPY = 6.0 / 14.6 / 21.9 years** (revised 2026-11-17, Jack): low = sycamore on SC farmland
  (Davis & Trettin 2006, 11.6 m at 7 yr); best guess = typical planted red oaks, sweetgum and sycamore, ~45 ft at
  age 20; high = swamp chestnut oak, ~30 ft at age 20 (both Frey et al. 2018, USDA FS e-GTR SRS-234:175–183,
  a synthesis of published Lower Mississippi Alluvial Valley plantation heights; linear trends, fig. 4). On good
  silt loams sweetgum reached 60 ft by 18 (≈ 9.8 yr to 10 m). Superseded values, kept for the record: 6.0 / 12.7 / 35.7 years (re-derived 2026-11-17 for the 10 m canopy threshold;
  was 3.0 / 6.4 / 17.9 years to 5 m): years until planted trees pass 10 m, assuming steady height growth
  (sycamore 7 × 10/11.6; sweetgum 7 × 10/5.5; oak 5 × 10/1.4). Also the delay before canopy recovers after
  invasive clearing (Jack, 2026-11-17). The oak value is a long linear extrapolation. Original derivation: Davis & Trettin (2006),
  *Biomass and Bioenergy* 30:769–777, planted on former farmland in South Carolina: sycamore 11.6 m and
  sweetgum 5.5 m at 7 years (→ 3.0 and 6.4 years to 5 m). Stanturf et al. (2009), *Forest Ecology and
  Management* 257:1803–1814, Mississippi bottomland: planted oak 1.4 m at 5 years (→ 17.9; a linear
  extrapolation from the slow first years, so probably too long).
- **CANOPY_GROWTH_PLANTED = 16.31 / 58.89 / 58.89 %-points per year at full survival** (re-derived 2026-11-17;
  Jack chose crown closure by year 20, when planted bottomland stands reach crown closure per USDA FS
  stand-development work): rate = 100 / Σ(t = start..20) 0.93^t with start = year 6 (low delay) or 15 (best-guess
  delay); the high delay (21.9 yr) gives no gain within 20 years, so high = mid. Applies to the cleared share only.
  Superseded derivation (5 m threshold, gain from year 7), kept for the record:
  Vermont NRCS Specification Guide Sheet for Riparian Forest Buffer (391), 2009: buffers are "expected to
  reach crown closure at 10-20 years" when stocked with at least 200 tall trees per acre (a Maryland
  Piedmont monitoring study reports most buffers closed by year 15). The rate is calibrated so the model's
  rule reaches 100% at 20 / 15 / 10 years (15 = midpoint of the stated range), with gain starting at year 7
  and mid survival (0.93 first year, 0.93 per year after): rate = 100 / Σ(t = 7..T) 0.93 × 0.93^(t−1).
  The rate is high because few planted trees are alive by year 7–20 under these survival rates.
  Rejected: USFS Urban Tree Database (McPherson et al. 2016) Piedmont growth equations. They describe
  nursery-stock street trees, which reach 5 m by age 1–5 and would close canopy in 2–5 years.
- Evidence on privet: Ulyshen, Horn & Hanula (2022), *Front. Ecol. Evol.* 10:832268, Oconee River
  floodplains, Georgia Piedmont: 13 years after privet removal, native basal area was 24% higher than in
  still-invaded plots (34.7 vs 28.1 m²/ha) and regenerating stems ~4× more abundant, but growth of existing
  trees did not differ. So privet mainly suppresses regeneration rather than killing canopy trees; no canopy
  cover was measured. They also describe privet reaching ~10 m in these floodplains, above the 5 m lidar
  canopy threshold, so lidar canopy in privet-dominated floodplain may include privet.
  Candidates: candidates are Environmental Sciences faculty (expert estimate) or the lidar comparison.

## Costs

- **VOLUNTEER_HOUR_VALUE = $35.22** (low = mid = high). Independent Sector and the Do Good Institute
  (University of Maryland), Value of Volunteer Time, released 21 April 2026:
  https://dogood.umd.edu/node/14965 . Georgia's 2025 value (national $36.14), from BLS private
  non-managerial wages plus 15.3% for fringe benefits. A valuation convention, so no range.
- **DISCOUNT_RATE_3, DISCOUNT_RATE_7:** Jack chose both (2026-11-16). OMB Circular A-4 (2003),
  reinstated in 2025 after the 2023 revision (2%) was rescinded. Each run uses one fixed rate;
  results are reported at both.
- **Practice costs** (filled 2026-11-16; values by Claude from the sources below, pending Jack's review).
  All in 2026 US dollars.
  - **NRCS South Carolina EQIP Payment Schedule FY26** (Georgia's FY26 schedule could not be found online;
    SC is the neighbouring Piedmont state). EQIP pays 75% of the estimated practice cost (7 CFR
    1466.23(b)(1)(i)); SC's historically-underserved rates are exactly 1.2× the standard ones (90%), which
    confirms it. So cost = schedule rate ÷ 0.75.
  - **Klepac, Rummer, Hanula & Horn (2007)**, *Mechanical Removal of Chinese Privet*, USDA Forest Service
    Research Paper SRS-43: a time-and-cost study on the Oconee River privet plots in Athens, GA (the same
    plots as Hanula 2009 and Ulyshen 2022). Mulcher 0.19 acres per productive machine hour (6.43 h/acre;
    site means 5.72 and 6.97), plus a 2–3 person cut-stump herbicide crew. Cost $737/acre at 0.3 acres per
    hour ($317 mechanical + $420 chemical and labour); $949 at the observed 0.18 acres per hour. Prices are
    from 2005, converted with CPI-U (BLS series CUUR0000SA0): 2026 Jan–Oct mean 332.77 ÷ 2005 annual 195.3 = 1.704.

  | Parameter | low / mid / high | From |
  |---|---|---|
  | COST_REMOVAL_INITIAL ($/acre) | 262.92 / 1,255.77 / 1,616.99 | EQIP 314 mech + chem, small shrubs, medium infestation; SRS-43 $737; SRS-43 $949 |
  | COST_REMOVAL_FOLLOWUP ($/acre) | 91.16 / 235.59 / 715.63 | EQIP 314 ground chemical; EQIP 315 spot/hand chemical; SRS-43 herbicide crew $420 |
  | LABOR_REMOVAL_INITIAL (person-h/acre) | 17.2 / 19.3 / 27.9 | SRS-43 machine h/acre × (operator + 2- or 3-person crew) |
  | COST_PLANTING_PER_PLANT ($/plant) | 1.19 / 7.92 / 7.92 | EQIP 612 small seedlings without / with protection |
  | COST_PLANTING_MAINT ($/acre/yr) | 49.89 / 72.96 / 235.59 | EQIP 315 hand mechanical / mechanical / spot chemical |
  | COST_BANK_STABILIZATION ($/m) | 340.59 / 1,107.64 / 1,107.64 | EQIP 580 bioengineered / structural (the bank-erosion effect comes from rock toe, a structural practice) |

  Notes: the SRS-43 mid and high values describe dense floodplain privet removed by machine; ivy or light
  infestations in upland patches would cost nearer the low value. Labour hours are for mechanized
  contractor work, not volunteer hand removal. Larger nursery stock is not in the EQIP schedule.
  - **COST_TRAIL_CLOSURE, COST_TRAIL_REROUTE:** still open. The sources found were for 10-ft paved or
    crushed-stone paths (INDOT 2019 cost memo), an undated USFS Trails Unlimited page ($2,500–12,000 per mile
    for new construction), and one news report of a USFS decommissioning project (~$2/ft); none fits
    Lullwater's footpaths well enough. Emory Grounds or a local trail contractor would be the best source.

## CONNECT_CANOPY_THRESHOLD

Fixed at 60% (low = mid = high; Jack, 2026-11-16). US National Vegetation Classification definition of
Forest, "trees with their crowns overlapping (generally forming 60 to 100 percent cover)"; Woodland is
25–60%. Quoted from BLM Instruction Memorandum 2013-111, Attachment 2, *Glossary of Terms for United States
National Vegetation Classification*. https://blm.gov/sites/blm.gov/files/uploads/IM2013-111_att2.pdf


## New interventions (2026-12-01)

All values in `data/parameters.csv` (rows added 2026-12-01), approved by Jack except where noted.

**Prescribed burn (I5).**
- Intensity classes from Brose & Van Lear (1998), *Can. J. For. Res.* 28:331-339: low (fine fuels partly burned,
  <65 C, <75% top-kill of regeneration), medium-low (fine fuels fully burned, 65-135 C, 75-100% top-kill),
  medium-high (2.5-7.5 cm fuels reduced, 135-200 C, some midstory mortality, bark scorch), high (>7.5 cm fuels partly
  consumed, >200 C, frequent midstory and occasional overstory mortality). Seasons: winter, spring, summer.
- `BURN_INV_KILL_*`: red maple rootstock mortality, Table 7, mean +/- SE, as a proxy for privet (FEIS: fire top-kills
  privet, which resprouts vigorously; no privet kill data by intensity). Winter 13/30/34/67%, spring 23/34/52/74%,
  summer 41/52/52/69% for low/medium-low/medium-high/high.
- `BURN_CANOPY_LOSS_*` (used only when a plan marks the burn as meant to open the canopy): low 0; medium-low 5.21%
  dormant / 8.84% growing season (Southern Appalachian dormant vs early growing-season burn study); medium-high 5%
  (Yaussy & Waldrop, burn-only plots, 4-year mortality); high 20% (same study, trees heated to ~700 C).
- `BURN_GROUND_COVER_*`: 60 / 20 / 20 / 0% (Jack's estimate from Brose's 'partial' vs 'complete' litter consumption).
  Burned-woodland C = AH537 Table 10 (trees, 75% canopy, ground cover type G) x 0.7 (AH537 text after Table 11).
  Litter recovers linearly to 75% over 4 years (Dey & Schweitzer 2018, *Forests* 9:461).
- `BURN_FLOODPLAIN_SHARE` 0.63: Cash (2019), Auburn MS thesis, 22 burns in privet-invaded bottomland; 63% of slash
  transects were affected by fire.
- Costs: NRCS SC EQIP FY26 practice 338 ($39.11 understory, $46.95 level terrain woody fuel, $79.77 steep) and 394
  firebreak ($0.19 light equipment, $0.61 <=15% slope, $1.78 >15%), each / 0.75. Schedule downloaded 2026-12-01 from
  the NRCS mirror (nrcs-prod.azureedge.us; the nrcs.usda.gov link timed out).

**Larger nursery trees (I6).** Cost $220 (2.5-in public tree) to $500 (3-in yard tree), 2006 USD, McPherson et al.
2006, *Piedmont Community Tree Guide* (PSW-GTR-200), x CPI 1.651 -> $363 / $594 / $825. Mortality 2%/yr years 1-5,
1%/yr after (same guide). Height at planting 4.3 m (ANSI Z60.1-2004 Table 1: 2.5-3 in caliper = 12-16 ft); years to
10 m = (10 - 4.3) / Frey et al. 2018 growth rates = 5.6 / 8.3 / 12.5. Crown area at 20 years after planting
42.0 m2 (medium tree, 24 ft spread) / 74.7 m2 (large tree, 32 ft spread), same guide (new, pending Jack's review).

**Turf to native woodland (I7).** Site preparation $311.09/acre (EQIP 490 Manual Site Preparation $233.32 / 0.75)
on the plantable acres; seedlings and upkeep as for planting. Once unmown, mapped invasives spread as on open land.

**Tree shelters (option on planting).** Without shelters: $1.19/plant (EQIP 612 small seedlings without protection
$0.89 / 0.75) and first-year survival x 0.82 (Redick & Jacobs 2022, *Land* 11:966: 68% vs 83% after two seasons).

**Mulch (I8).** Mulch factor 0.02 / 0.05 / 0.08 (AH537 Table 9, wood chips 25 / 12 / 7 tons per acre) applied to the
extra erosion from clearing; $197.84/acre (EQIP 484 Natural Material, Partial Coverage $148.38 / 0.75).

**Goat grazing (I9).** Cover removed per grazed year 12 / 18 / 26%: Rathfon et al. 2021, *Restoration Ecology*
29(4), multiflora rose 60-70% -> 16-32% after 5 years, annualised. Cost $500 / $700 / $1,300 per acre-year (DOE Oak
Ridge kudzu pilot; Purdue Extension 2021). Weak evidence for privet.

## Carbon (2026-12-02)

Source: Nowak, Greenfield, Hoehn & Lapoint 2013, "Carbon storage and sequestration by trees in urban and community
areas of the United States", *Environmental Pollution* 178:229-236, Table 2
([USFS PDF](https://www.fs.usda.gov/nrs/pubs/jrnl/2013/nrs_2013_nowak_001.pdf)). Values are per square metre of
tree canopy, measured in Atlanta, GA.

| Parameter | Low | Mid | High | Basis |
| --- | --- | --- | --- | --- |
| `CARBON_STORED_PER_M2_CANOPY` (kg C/m2) | 5.55 | 6.63 | 7.71 | Atlanta 6.63, SE 0.54; low/high = mid -/+ 2 SE |
| `CARBON_NET_UPTAKE_PER_M2_CANOPY` (kg C/m2/yr) | 0.125 | 0.175 | 0.225 | Atlanta net 0.175, SE 0.025; low/high = mid -/+ 2 SE |

Other figures from the same paper, not used: national averages 7.69 kg C/m2 stored (SE 1.36) and 0.277 gross /
0.205 net kg C/m2/yr; Atlanta gross uptake 0.229 (SE 0.017); Georgia growing-season-adjusted gross rate 0.353 (Table
3); storage across cities 3.14-14.14. The paper notes forestland stores about 7.24 kg C/m2 (Heath et al. 2011).
Carbon is converted to CO2 by the molecular-weight ratio 44/12. Caveat: these are urban-tree figures applied to a
forest preserve, and carbon in the model scales with canopy area only (no tree age or size).
