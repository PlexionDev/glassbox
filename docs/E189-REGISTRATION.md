# E189-REGISTRATION.md: pre-registration of the 2026 year-to-date check (E-189)

**Status (2026-11-07, D-337).** Every rule below is fixed and committed before any E-189 code read a 2026 permit value. Nothing scored. Machine-readable twin: `validation/registrations/e189_registration.json` (checked by `pipeline/protocol_v2.py check`; experiment entry E-189 in `validation/experiments.json`; its SHA-256 is in the commit record, since the file changes once more). Protocol file `validation/protocol_v2.json`, SHA-256 `383561961faa1376d35610ca6eee51dd9023fdad13f0df8fde75a316dc99f002`. Where this memo and the JSON differ, the JSON governs.

**Draft until two fields are filled (Rules Gate R20, D-338).** The registration is a draft in the R20 sense until the `guards.G-E` table holds the D-336 build's development readings (origins 2005 to 2020, already seen). This uses no 2026 value. The dry run passed on commit 24d4d01d (`guards.G-F.dry_run_commit`; record `validation/accuracy/e189/dry_run.json`). Then the status becomes REGISTERED; the shared unlock refuses a draft, so nothing can be scored before.

**Ruling.** Paul (2026-11-07), verbatim: "Adopt register". He gave it in reply to the recommendation: "Register a test now of today's forecast against the 2026 county permits Census has already published, before anyone looks at them."

**Why.** E-188 (freeze-4) failed its confirmation, and the momentum term caused the failure (D-332). Production will adopt a ranges-only change (D-336, labelled "adopted after the confirmation result; not independently confirmed"). E-189 is a fresh, out-of-sample check of both forecasts on a year no fit has used.

---

## 1. Arms

| Arm | What | Frozen forecast |
|---|---|---|
| freeze3 (benchmark) | The production baseline, E-188 and every other candidate flag off, production settings and 5,000 draws, data through 2025 | `validation/accuracy/e189/forecast_freeze3.json`, SHA-256 `4a34307afc367b12701e44a5044611af3cbfdc822e989ccc08868b8e2c93e215`, built at commit 856490dc |
| d336 (candidate) | The D-336 ranges-only change on freeze-3 point forecasts: units fix C1; C2 two-level ranges (county residual by type and size band, shared state shock) with the ratio_1993 splice and the regime state shock; the trough guard where relevant. Medians unchanged | `validation/accuracy/e189/forecast_d336.json`, built by the D-336 build with the same command and its own flags, frozen in the ledger before the unlock |

**What "the 2026 forecast" is.** Production publishes the window 2027 to 2031 and simulates 2026 as an unreported bridge year (D-019), so no 2026 figure was ever published. The 2026 forecast here is freeze-3's code and settings with the window starting in 2026 (`node cli/run.ts --state S --e189-forecast FILE`): year 1 of that run, its draws calibrated as production calibrates a window. The flag is reporting only and production runs never pass it. This is stated wherever E-189 is reported.

Each file holds, per county and state, the draw quantiles p05 to p95 of 2026 and 2027, the county type and the as-of five-year total (2021 to 2025). State quantiles are per-draw sums over the state's counties.

## 2. Outcome data

- **Product.** The BPS County year-to-date file `https://www2.census.gov/econ/bps/County/co26{MM}y.txt` and the State year-to-date file `https://www2.census.gov/econ/bps/State/st26{MM}y.txt` (layout: `Documentation/cntyasc.pdf` and `stateasc.pdf`, dated 2022-02-09). Units authorized, all building sizes summed.
- **Why the year-to-date file.** It carries late reports, so it is more complete than a sum of current-month files. From January 2022 county monthly files cover every place, with non-reporters imputed (docs/G1-DESIGN.md section 1).
- **Months.** January to M of 2026. M is the latest month m with both `co26{mm}y.txt` and `st26{mm}y.txt` on the directory listings when the scorer runs (file names and posting times only). M, both posting times and both SHA-256 values are recorded.
- **Months not yet released.** Not used and not imputed. The forecast is scaled to January to M. If M is below 6 the scorer refuses. The 2026 annual county file is never used by E-189.
- **Imputed counts.** The primary outcome is the "estimates with imputation" block, the concept the annual forecasts are built on. The "reported only" block feeds only the reported share and one sensitivity subset. From January 2025 BPS imputes by division plus CA, FL and TX (before, by region); disclosed beside the result.
- **Revisions and refusals.** Files below the regional level are not revised; the file as posted at scoring is used. A server refusal page stops the run.
- **Access check (robots and terms only).** `validation/accuracy/e189/source_check.json`, 2026-11-07 23:22 UTC: 58 of 58 BPS URLs allowed by www2.census.gov/robots.txt for the project User-Agent through `pipeline/source_access.py`; terms basis public domain (`pipeline/sources.yaml` census_bps_county). Three requests in all: two robots files and the terms page. No data file, listing or page with a 2026 value was requested, and no email is in any request header.

## 3. Converting the annual forecast to a year-to-date comparison

- **Rule.** For county c in state j and quantile level t: F_ytd(c, t) = s_j(M) x F_2026(c, t). States the same, with the state quantiles. The year-to-date 80% range is [s q10, s q90]; the 50% range [s q25, s q75]. No partial-year widening in the primary reading.
- **Share.** s_j(m) = median over 2015 to 2024 of YTD_j,y(m) / Annual_j,y, the state year-to-date file as first posted over the state annual file (estimates with imputation). At least 7 valid years, else the national share. Counties take their state's share. Table: `validation/accuracy/e189/shares.json` (SHA-256 `8a95d290cb5f506eeca08acbb5a42f6b0489eb4b66b9f3f748206b0e1c9c7005`), from 129 state files of the G1 fetch, each checked against `validation/g1/provenance.json`. `st1509y.txt` is a server refusal page in that fetch and counts as missing; no refetch. Sealed state-years are skipped at parse, so Michigan, North Carolina and Washington take the national share.
- **Why this rule.**
  - State, not county: before 2022 county monthly files tally only monthly reporters, so county shares would rest on three years.
  - The ratio carries both the seasonal pattern and the gap between year-to-date files and annual reports, which is the gap between the forecast and the outcome.
  - A median over ten years is not moved by one unusual year.
  - No hand-set widening (guard G-D). The partial-year uncertainty is read from the share's own estimated spread instead.
- **Sensitivities (reported only).** Shares from 2022 to 2024 only. The envelope: 80% range [q10 x p10, q90 x p90] and 50% range [q25 x p25, q75 x p75], with the percentiles of the state's 2015 to 2024 share ratios.

## 4. Metrics

Scale log(units + 1), as scoreboard A. Per arm, at county and state level:

- 80% and 50% range coverage (ends included);
- median bias, the median of log((A + 1) / (F50 + 1));
- WIS from the median and the nine central ranges p05-p95 to p45-p55;
- the paired comparison D-336 minus freeze-3: the distance of 80% county coverage from 80%, in points, and the WIS ratio minus 1;
- zeros, the imputed share of the county units, and the largest relative 2026 p50 difference between the arms.

Intervals: 2,000 state-cluster bootstrap draws (every county of a resampled state carried), seed 189, percentile 95%; the no-worse test uses the one-sided 5th percentile. State level resamples states.

## 5. Pass bar

- **P1.** D-336 80% county coverage within 70% to 90%. Consistent if the point estimate is in the band; inconsistent if it is outside and the 95% interval lies wholly outside; inconclusive otherwise.
- **P2.** D-336 no worse than freeze-3 by more than 3 points: x = |cov80(D-336) - 80| - |cov80(freeze-3) - 80|. Consistent if x <= 3; inconsistent if the one-sided 95% lower bound of x is above 3; inconclusive otherwise.
- **Primary reading.** Inconsistent if P1 or P2 is inconsistent. Consistent if both are consistent and no group is flagged; "consistent, flagged" if a group is (guard G-A). Inconclusive otherwise.
- **INSUFFICIENT EVIDENCE.** The primary reading is INSUFFICIENT EVIDENCE below 100 county rows or 10 states, or without the D-336 arm (the protocol's calibration-group minimum rows and clusters). State-level readings are INSUFFICIENT EVIDENCE below 10 states. The protocol v2.3 result is INSUFFICIENT EVIDENCE by construction: one origin and one partial year give 1 independent period, below the 4 a time-series result needs and the 3 a calibration group needs.
- **Honest scope.** One partial year, one period. "Consistent with" is not a confirmation; "inconsistent with" is one year's evidence against.
- **Secondary.** Everything else is reported beside and never decides.
- **Fallback (guard G-C).** Inconsistent: production returns to the freeze-3 ranges. Consistent: D-336 stays with its label. Flagged or inconclusive: D-336 stays labelled "not independently confirmed" and Paul decides. Insufficient: no change.

## 6. Exclusions

- Sealed county-years for 2026 are dropped before their measures are read (`pipeline/g1_data.py` parse_county through `pipeline/sealed.py` is_sealed). A state holding a sealed county-year in 2026 has no state-level row. This covers the Spokane and Montana reserve seals, which stay closed; their contents are never opened. The protocol's sealed counties (Kent, Durham, Wake) are listed in the registration.
- `validation/no_inspection.json` lists no masked state now (D-284 lifted the rule for WA, NC, MI and MT on 2026-10-24). The scorer reads `pipeline/no_inspection.py` when it runs and drops any state listed then.
- No locked family is a BPS series; the locked set is never read.
- Counties missing from either arm or from the 2026 county file are dropped and counted.

## 7. Prospective ledger

Both arms' 2026 and 2027 forecasts are frozen in `validation/forecast_ledger.jsonl` (append-only, `pipeline/forecast_ledger.py`): `e189-freeze3-origin2025-years2026-2027` in this commit, `e189-d336-origin2025-years2026-2027` by the D-336 build before the unlock. The 2027 rows are for a later check, which needs its own registration.

## 8. Scoring once

- **Command.** `make e189-score`.
- **Unlock.** `validation/accuracy/e189_scoring_unlock.json`, written only at the scoring commit. The shared `pipeline/scoring_unlock.py` checks experiment, decision, scoring_commit (with its review record), dry_run_commit, registration and its SHA-256, the R20 lint, branch tracking, a clean tree and that nothing unreviewed changed. `pipeline/e189_unlock.py` adds the mode, both arms' forecasts (each frozen in the ledger) and the passing dry-run record on unchanged code. Every reader re-checks it when it runs.
- **Once.** The scorer refuses if the result or the start marker exists or the marker is in any commit. The marker is committed and pushed before any 2026 value is read.
- **Branch.** A named branch tracking origin/phase3/cross-validation, pushed with an explicit refspec; a dry-run push must succeed before the marker (the D-335 lesson).
- **Result.** `validation/accuracy/e189_result.json`, committed and pushed by the scorer.

## 9. Guards (lessons from E-188; D-338, Rules Gate R20)

The registration's `guards` block follows docs/TEST-GUARDS.md; `tools/prereg_lint.py` checks it.

| Guard | How E-189 meets it |
|---|---|
| G-A per-phase readings | Gating metrics `county_coverage80_distance_points` (margin 10, the 70 to 90% band) and `county_coverage80_no_worse_points` (margin 3). One period, `2026-ytd`, labelled expansion by the E-188 phase rule. Because there is one period, the scorer also passes every group (county type, census region, as-of size band; at least 30 rows in 5 states) to `pipeline/per_phase.py` as a unit, with the gate's pooled reading as `pooled_pass`. A raised flag turns "consistent" into "consistent, flagged" and must be answered in writing in the result |
| G-B one change per arm | Arms `freeze3` (no change) and `d336` (one change, `D336_ranges`). The D-336 arm is the change as production adopted it; its components are audited under G-E, so E-189 says nothing about one component alone |
| G-C pre-declared fallback | `primary_arm` d336, `fallback_arm` freeze3: if the primary reading is inconsistent, production uses the freeze-3 ranges |
| G-D no fixed strengths | One coefficient, the seasonal share: estimated (median of 2015 to 2024 ratios), capped at 1.25 in the scorer, applied at months 6 to 12 and estimated for months 1 to 12, with the 2022 to 2024 and envelope sensitivities. Nothing is fitted on 2026. Stated beside it: both arms' range pools are estimated on five-year windows and E-189 is the first test of their year-1 marginal |
| G-E audit what passes | A row for `D336_ranges` and for each of its components in the expansion phase, with a development reading on both gating metrics. The D-336 build fills them; until then the registration is a draft |
| G-F dry run | `make e189-dry-run`: the full scoring path on a dummy dataset in a throwaway clone with its own bare remote: commit, push, gitleaks (with the R20 lint), branch tracking, unlock, then the second-run refusal. Record `validation/accuracy/e189/dry_run.json`; `guards.G-F.dry_run_commit` names the commit it ran on; the unlock refuses if any code-manifest file changed since |
| G-G reviewed commit only | `review_record` `validation/reviews/<commit>.json`, required. The coordinator writes it after an independent review; the shared unlock (`pipeline/scoring_unlock.py`) refuses without it and if anything but the review record, the unlock and the start marker changed after the scoring commit |

## 10. Exposure disclosure

E-189 code reads no 2026 value before the unlock. Earlier work did read some:

- E-137 and E-141 (2026-10-18) read the April 2026 state year-to-date files as a momentum signal, and a committed E-141 record quotes one state's January to April 2026 total.
- G1 (E-155, 2026-10-19) downloaded the January to August 2026 county and state monthly files into a local folder outside this checkout.
- While this registration was prepared, a search of committed documents displayed that one state total (the E-141 record). No 2026 file was opened.

Neither arm's forecast reads any 2026 value: the data end in 2025, freeze-3 was tagged on 2026-10-23 with no momentum term, and the D-336 components were chosen on origins 2005 to 2020. The exposure cannot move the frozen forecasts. It is disclosed because the 2026 year to date is not untouched.

**Ruling D-339 (Paul, 2026-11-07, verbatim: "accept approve").** The exposure is accepted: E-189 counts as fresh with the reads above disclosed. State-level readings are labelled "not fully blind"; county-level readings are the main test. Freeze-3's 2026 forecast is the `--e189-forecast` run with the window starting in 2026 (section 1).
