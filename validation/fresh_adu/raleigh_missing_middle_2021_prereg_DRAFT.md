# Raleigh missing middle 2021: pre-registration DRAFT (D-257)

**Status: DRAFT, not a pre-registration.** Under docs/MODEL-V2-SPEC.md P9 the blind tests are pre-registered, timestamped and scored only after `model-freeze-3`. This draft is not pushed as a registration, not timestamped, and unseals nothing. No outcome, fresh_cases outcome value, sealed note or North Carolina output was read in writing it.

**Every model setting comes from production** (D-253, D-255): rates, ramps, costs, spreads, uptake, σ, anchors and elasticities, including the single-family-only share (production's standard value: with no North Carolina sibling zoning rows, every single-family lot counts as restricted). The overlay sets case facts only.

**Case facts (overlay and case file).**
- Pre-reform parking minimum: 2 spaces per home (Raleigh UDO Sec. 7.1.2.C, 6th supplement, two-unit living; D-210). In the overlay.
- Unit cap: 2 homes (TC-5-20); the case file's `middle_max_units` pin, a scenario definition (D-252).
- Reform and dates as in the case file (TC-5-20 adopted 2021-07-06, effective 2021-08-05, with TC-17A-20, TC-11-21 and TC-20-21, scored as one bundle); as of 2020-12-31.

**ADU component: omitted.** Production computes the pre-cutoff ADU rate with its existing calibration rule from California HCD APR permits; HCD keeps one current vintage, and the as-published 2018-2019 files were sought once from the Internet Archive (D-257). That attempt stopped at the terms step: the Archive's terms page is served to a script as a JavaScript-only shell, so its terms could not be checked, and no data query was sent (validation/fresh_adu/wayback_attempt.json). So, per Paul's ruling, the forecast is made without the ADU component.
- **Did the reform include ADUs?** The case's reform record (TC-5-20 bundle) does not list an ADU change; whether TC-5-20 or its companions changed ADU rules is not checked here (the ordinance text was not reopened). Raleigh's earlier ADU rules are current law, not part of the reform.
- **Bias:** omitting the ADU response would likely bias the forecast low, to the extent the reform's ADUs would be counted in the scored measure (units in 2-4 unit buildings).
- **Harness change needed before pre-registration:** an as-of run cannot yet skip the ADU block (cli/run.ts stops when there is no California ADU calibration, and refuses a revised-history ADU table for a fresh case, D-255); an option to run a fresh case without the ADU component must be added, disclosed and reviewed first.

**Parking:** Raleigh's own pre-reform minimum (2) replaces production's default; TC-11-21 removed the minimums (in the reform bundle).
