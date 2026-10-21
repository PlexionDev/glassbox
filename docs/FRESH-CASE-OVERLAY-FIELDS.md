# FRESH-CASE-OVERLAY-FIELDS.md: Raleigh and Grand Rapids overlay fields, fact or setting (D-253)

**For Paul's review before any pre-registration.** Paul (2026-10-21): "Raleigh and Grand Rapids overlays: facts allowed, settings blocked. Overlays may set case facts only (reform dates, ordinance rule values, geographic exposure); every model setting (rates, ramps, costs, spreads, uptake) comes from production."

**How this was made.** From each overlay's field names and their documentation (label, units, source, rationale) and the D-210 approval record only. No as-of build was run; no outcome, permit result, fresh_cases outcome value or sealed note was read; no Raleigh (NC) or Grand Rapids (MI) output was read (D-157).

**What changed.** The 11 model settings are removed from both overlays, so production supplies them. The remaining fields are facts or pending. Each overlay carries `status: pending ...`, which keeps `make prereg-fresh` refusing until Paul rules on the pending fields and the status is removed. Both cases' refits are now stale (their overlay SHA-256 changed); `make asof-fresh` must run again after the ruling, and cannot complete until item 3 below is decided.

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
| `parking_spaces_required_per_unit` | **fact** | UDO Sec. 7.1.2.C, 6th supplement: two-unit living, 2 spaces per unit (D-210) | yes (1.5 default, set for Pennsylvania) |
| `place_sf_only_share` | **pending** | blind derivation from TC-5-20 (blind_overlay_derivation.md; D-210 approval) | no |
| `middle_max_units` (case-file pin, not overlay) | fact | TC-5-20: 2-home cap | scenario definition (benchmarks.yaml) |

**Counts:** 1 fact, 11 settings, 1 pending (plus the case-file unit cap, a fact).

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
| `parking_spaces_required_per_unit` | **pending** | Chapter 61 Table 5.10.04.C (edition last amended 2018-10-23): 2.0 two-family, 1.5 multiple-family; weighted to 1.51 (D-210 amendment) | yes (1.5 default) |
| `place_sf_only_share` | **pending** | blind re-derivation (blind_share_derivation.md; D-088, D-210) | no |
| `middle_max_units` (case-file pin, not overlay) | fact | Housing NOW! bundle: 4-unit cap | scenario definition (benchmarks.yaml) |

**Counts:** 0 facts, 11 settings, 2 pending (plus the case-file unit cap, a fact).

## Pending fields (for Paul)

1. **`place_sf_only_share` (both cases).** It measures geographic exposure: the share of single-family lots the reform newly opens. The ruling allows that as a fact. But each value multiplies judged factors, so part of it is a setting. Grand Rapids: the LDR share of lots, the corner share and the share of corners meeting two-family lot standards are all judged. Raleigh: a blind judgment derivation from the ordinance text, with judgments on private covenants and on how Census counts side-by-side duplexes. Production has no such field; it uses its own zoning-share model. Options: keep it as an exposure fact, or drop it and use production's zoning share.
2. **`parking_spaces_required_per_unit` (Grand Rapids).** The two ordinance values (2.0 for two-family, 1.5 for multiple-family) are facts. The 1.51 weights them by the model's own building mix (`mm_units_per_project`), which is a model setting. Options: keep 1.51, take one ordinance value (2.0 or 1.5), or record both and let production's building mix weight them. Raleigh's 2 is a single ordinance value, so it is a fact.

3. **The fresh cases cannot run on production settings as things stand (a decision, not a field).** Production has no pre-cutoff ADU rate. As of a past date, cli/run.ts takes California's ADU level either from the as-of build's California permit rows or from the overlay's two ADU prior rates. The fresh cases' as-of builds hold no such rows, which is why their overlays carried the priors. With the priors removed as settings, an as-of run stops with "the refit overlay needs adu_prior_mature_rate_urban and _not_urban" (from reading the code; no fresh run was made). Options: production gains a dated, pre-cutoff ADU prior path (a P2 model change); a missing-middle-only case skips the ADU block; or the priors are ruled case inputs. Until then `make asof-fresh` cannot complete for either case.

## Enforcement

- `cli/override-settings.ts` (`factsFor`, `settingsFor`) and `cli/run.ts`: overlay fields listed as facts, less those pending for the case, and set as a rule value with a fixed distribution, are not overrides; they are recorded as `case_facts` in the run's `reproduce.settings`. Any other field is a model setting and stops the run. The case is the `--refit` folder's name and must match the as-of build's case. `--override-settings` is never allowed for a fresh case (`validation/retrocasts/fresh_cases.json` ids).
- Tests: `tests/python/test_overlay_facts.py` fails if any overlay sets a model setting (fresh cases and every future retrocast). The six cases scored before D-252, which are labelled "override settings, not production", and the smoke case are the exceptions. The same file checks that the two fresh overlays pass as classified, with their pending fields marked. `tests/model/override-settings.test.ts` covers the run-time rule.
