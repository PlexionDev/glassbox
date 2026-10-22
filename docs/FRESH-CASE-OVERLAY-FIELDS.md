# FRESH-CASE-OVERLAY-FIELDS.md: Raleigh and Grand Rapids overlay fields, fact or setting (D-253, final under D-255)

**Final classification (D-255), for Paul before any pre-registration; nothing is left ambiguous.** Paul (2026-10-21): "Raleigh and Grand Rapids overlays: facts allowed, settings blocked. Overlays may set case facts only (reform dates, ordinance rule values, geographic exposure); every model setting (rates, ramps, costs, spreads, uptake) comes from production." Then (D-255): the single-family-only share is a setting with production's value unless production can take a covered-zone list as for any place; Grand Rapids parking is recorded as its two ordinance facts with the pre-weighted 1.51 removed; the ADU rate before each cutoff comes from production's existing calibration rule using only data published before the cutoff.

**How this was made.** The classification comes from each overlay's field names and their documentation (label, units, source, rationale) and the D-210 record. The D-255 checks come from reading the production code (cited by file and line), the vintage register and the release-archive metadata. No as-of build was run, and no outcome, permit result, fresh_cases outcome value, sealed note or Raleigh (NC) or Grand Rapids (MI) output was read (D-157).

**What changed.** The 11 model settings (D-253) and the single-family-only share (D-255) are removed from both overlays, so production supplies them; Grand Rapids' 1.51 parking value is removed. Raleigh's overlay keeps one fact (its parking minimum, 2); Grand Rapids' overlay is empty. Each overlay carries `status: pending ...`, which keeps `make prereg-fresh` refusing. Both cases' refits are now stale (their overlay SHA-256 changed); `make asof-fresh` cannot complete for either case until item 3 below is resolved.

**Classes.** *Fact*: a reform date, an ordinance rule value, or geographic exposure (which areas or parcels the rule reaches). *Setting*: a rate, ramp, cost, spread, uptake, σ, anchor, elasticity or projection mode. *Pending*: ambiguous, for Paul. The machine-readable list is `validation/overlay_field_classes.json`.

## Raleigh missing middle 2021 (`raleigh_missing_middle_2021`)

| Field | Class | Source | Production sets it? |
| --- | --- | --- | --- |
| `mm_portland_rate_per_1000` | setting (removed) | Johnson Economics 2018 projection for Portland; judgment mode | yes |
| `mm_share_penciling_portland` | setting (removed) | judgment, widened | yes |
| `mm_ramp_years` | setting (removed) | pre-2017 ADU analogues (Portland, Santa Cruz), widened | yes |
| `mm_hard_cost_per_unit_portland` | setting (removed) | Johnson Economics prototypes (Nov 2018) | yes |
| `soft_cost_share` | setting (removed) | judgment, widened | yes |
| `fees_per_unit_portland` | setting (removed) | judgment, widened | yes |
| `parking_share_dropped` | setting (removed) | Manville 2013; Manville and Shoup 2010 | yes |
| `parking_cost_per_space` | setting (removed) | Johnson Economics 2018; Shoup (secondary) | yes |
| `yield_dispersion` | setting (removed) | pre-calibration judgment (assumptions at 2ec036e) | yes |
| `adu_prior_mature_rate_urban` | setting (removed) | Portland, Seattle and Santa Cruz ADU rates before 2017 | no (production calibrates on California) |
| `adu_prior_mature_rate_not_urban` | setting (removed) | judgment | no |
| `parking_spaces_required_per_unit` | **fact (kept)** | UDO Sec. 7.1.2.C, 6th supplement: two-unit living, 2 spaces per unit (D-210) | yes (1.5 default, set for Pennsylvania); the case's 2 replaces it |
| `place_sf_only_share` | setting (removed, D-255) | blind derivation from TC-5-20 (D-210 approval) | production's standard value: North Carolina has no sibling zoning data, so every single-family lot counts as restricted (cli/run.ts:1263, model/src/benchmarks.ts:691) |
| `middle_max_units` (case-file pin, not overlay) | fact | TC-5-20: 2-home cap | scenario definition (benchmarks.yaml) |

**Final counts:** facts 2 (parking minimum 2 in the overlay; the 2-home cap as a case-file pin); settings 12 (the 11 of D-253 plus the single-family-only share), all from production.

## Grand Rapids Housing NOW! 2018 (`grand_rapids_housing_now_2018`)

| Field | Class | Source | Production sets it? |
| --- | --- | --- | --- |
| `mm_portland_rate_per_1000` | setting (removed) | as Raleigh | yes |
| `mm_share_penciling_portland` | setting (removed) | as Raleigh | yes |
| `mm_ramp_years` | setting (removed) | as Raleigh | yes |
| `mm_hard_cost_per_unit_portland` | setting (removed) | as Raleigh | yes |
| `soft_cost_share` | setting (removed) | as Raleigh | yes |
| `fees_per_unit_portland` | setting (removed) | as Raleigh | yes |
| `parking_share_dropped` | setting (removed) | as Raleigh | yes |
| `parking_cost_per_space` | setting (removed) | as Raleigh | yes |
| `yield_dispersion` | setting (removed) | as Raleigh | yes |
| `adu_prior_mature_rate_urban` | setting (removed) | as Raleigh | no |
| `adu_prior_mature_rate_not_urban` | setting (removed) | as Raleigh | no |
| `parking_spaces_required_per_unit` (the pre-weighted 1.51) | removed (D-255): a weighting of two facts by the model's building mix | D-210 amendment | yes (1.5 default, uniform 1.0-2.0) |
| parking, two-family dwelling: 2.0 per home | **fact (recorded, not consumed)** | Chapter 61 Zoning Ordinance, Table 5.10.04.C, edition last amended 2018-10-23, All Other Zone Districts (D-210) | no per-building-type requirement in production (see below) |
| parking, multiple-family dwelling: 1.5 per home | **fact (recorded, not consumed)** | Chapter 61 Zoning Ordinance, Table 5.10.04.C, same edition and column (D-210) | as above |
| `place_sf_only_share` | setting (removed, D-255) | blind re-derivation (D-088, D-210) | production's standard value: Michigan has no sibling zoning data, so every single-family lot counts as restricted (cli/run.ts:1263, model/src/benchmarks.ts:691) |
| `middle_max_units` (case-file pin, not overlay) | fact | Housing NOW! bundle: 4-unit cap | scenario definition (benchmarks.yaml) |

**Final counts:** facts 3 (the two parking values, recorded but not consumed; the 4-unit cap as a case-file pin); settings 12, all from production.

## What production can and cannot consume (D-255 checks)

1. **Covered-zone list: no generic path.** Production's single-family-only share comes from a county's own zoning layer or same-state sibling layers (validation/zoning_siblings.json, read at cli/run.ts:1249-1253; `zoningShare`, model/src/eligibility.ts:186-204). With no layer for the state it treats every single-family lot as restricted (cli/run.ts:1263; the default in model/src/benchmarks.ts:691). There is no path that takes an ordinance's list of covered zones and computes the share, for any place. So neither zone list is recorded as an overlay fact; both cases use production's standard value (every single-family lot restricted), since neither North Carolina nor Michigan has sibling zoning rows. No new path is built.
2. **Grand Rapids parking: production cannot apply two values by building type.** The missing-middle pro forma prices one requirement per home (`parking_spaces_required_per_unit`, model/src/benchmarks.ts:638) for every building size: spaces = requirement × homes per project (lines 654 and 658), with homes per project drawn from `mm_units_per_project` (line 632). It draws the building mix but has no requirement by building type to weight. The two ordinance values are recorded as facts (validation/overlay_field_classes.json `recorded_case_facts_not_consumed`) and kept out of the overlay, so today production's default would apply (1.5, uniform 1.0-2.0, set for Pennsylvania), which is neither ordinance value. **Decision for Paul:** keep production's default, make a production change so the requirement varies by building type (a registered model change), or use one ordinance value as a fixed fact. No path was built.
3. **ADU rate before each cutoff: not computable strictly as published. Stopped; nothing substituted.** Production's existing rule in an as-of run uses every California ADU row in the as-of build except the hold-out counties (cli/run.ts:1272-1281, the `asOf ? true` year filter), from HCD's Annual Progress Report data. That source (`source:hcd_apr_adu_county` in validation/vintage_register.json) is a truncated-current series: one vintage, report years 2018-2025, resource last modified 2026-10-13. The release archive (validation/release_archive/hcd_apr_adu_county.json) holds only the 2026-10-15 and 2026-10-17 downloads. Missing: (a) for Grand Rapids (as of 2018-12-17), any HCD ADU data published before the cutoff (the first report year, 2018, was published in 2019), so the rule has no rows; (b) for Raleigh (as of 2020-12-31), the first-published vintages of report years 2018 and 2019 (as released in 2019 and 2020); today's file holds later revisions. No pre-registration draft was written. Grand Rapids' as-of run stops at cli/run.ts's "no California ADU permits before the cutoff" check (no rows). Raleigh's as-of build keeps today's revised 2018-2019 rows, so a new guard (cli/run.ts, D-255) refuses any fresh-case as-of run whose California ADU table is not real-time (truncated-current), rather than let it run on revised figures.

## Enforcement

- `cli/override-settings.ts` (`factsFor`, `settingsFor`) and `cli/run.ts`: overlay fields listed as facts, less those pending for the case, and set as a rule value with a fixed distribution, are not overrides; they are recorded as `case_facts` in the run's `reproduce.settings`. Any other field is a model setting and stops the run. The case is the `--refit` folder's name and must match the as-of build's case. `--override-settings` is never allowed for a fresh case (`validation/retrocasts/fresh_cases.json` ids).
- Tests: `tests/python/test_overlay_facts.py` fails if any overlay sets a model setting (fresh cases and every future retrocast). The six cases scored before D-252, which are labelled "override settings, not production", and the smoke case are the exceptions. The same file checks that the two fresh overlays pass as classified: final, nothing pending, and the unconsumed Grand Rapids facts recorded. `tests/model/override-settings.test.ts` covers the run-time rule.

## D-257 (Paul, 2026-10-21)

- **ADU rate:** Grand Rapids is forecast without the ADU component (no pre-cutoff data exists). For Raleigh, one attempt to obtain the as-published 2018-2019 files from the Internet Archive stopped at the terms step: the terms page is a JavaScript-only shell to a script, so the terms could not be checked and no data query was sent (validation/fresh_adu/wayback_attempt.json). Raleigh is therefore also forecast without the ADU component.
- **Grand Rapids parking:** production's default requirement; 2.0 and 1.5 recorded as unused ordinance facts and disclosed; a per-building-type requirement is its own registered experiment (docs/P2-CONTRACTS.md item 17).
- **Drafts:** validation/fresh_adu/raleigh_missing_middle_2021_prereg_DRAFT.md and grand_rapids_housing_now_2018_prereg_DRAFT.md. Not pre-registered, not timestamped; pre-registration only after model-freeze-3.
