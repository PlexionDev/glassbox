# Grand Rapids Housing NOW! 2018: pre-registration DRAFT (D-257)

**Status: DRAFT, not a pre-registration.** Under docs/MODEL-V2-SPEC.md P9 the blind tests are pre-registered, timestamped and scored only after `model-freeze-3`. This draft is not pushed as a registration, not timestamped, and unseals nothing. No outcome, fresh_cases outcome value, sealed note or Michigan output was read in writing it.

**Every model setting comes from production** (D-253, D-255): rates, ramps, costs, spreads, uptake, σ, anchors and elasticities, including the single-family-only share (production's standard value: with no Michigan sibling zoning rows, every single-family lot counts as restricted). The overlay sets case facts only.

**Case facts.**
- Unit cap: 4 homes (Housing NOW! bundle); the case file's `middle_max_units` pin, a scenario definition (D-252).
- Reform and dates as in the case file (Ordinances 2018-69, 2019-09, 2019-10, 2019-11, scored as one bundle); as of 2018-12-17.
- Parking, recorded as ordinance facts and **not used**: two-family dwelling 2.0 per home and multiple-family dwelling 1.5 per home (Chapter 61 Zoning Ordinance, Table 5.10.04.C, edition last amended 2018-10-23, All Other Zone Districts; D-210).

**Parking disclosure.** Production prices one parking requirement per home for every building size, so it cannot apply 2.0 and 1.5 by building type (model/src/benchmarks.ts). Per Paul's ruling the forecast uses production's default requirement (1.5 per home, uniform 1.0-2.0, set for Pennsylvania), which is the ordinance's multiple-family value at its centre but not its two-family value. The two ordinance values are recorded as unused facts (validation/overlay_field_classes.json). A per-building-type requirement is listed as its own registered experiment (docs/P2-CONTRACTS.md).

**ADU component: omitted.** No California ADU permit data was published before 2018-12-17 (HCD's first APR report year is 2018), so production's calibration rule has no pre-cutoff rows; per Paul's ruling the forecast is made without the ADU component.
- **Did the reform include ADUs?** Yes: Ordinance 2018-69 allows ADUs on any lot meeting the district minimum (up to 40% of the house), and 2019-11 allows ADUs by administrative Qualified Review.
- **Bias:** omitting the ADU response would likely bias the forecast low, to the extent the reform's ADUs would be counted in the scored measure (units in 2-4 unit buildings).
- **Harness change needed before pre-registration:** as for Raleigh, an as-of run cannot yet skip the ADU block; an option to run a fresh case without the ADU component must be added, disclosed and reviewed first.
