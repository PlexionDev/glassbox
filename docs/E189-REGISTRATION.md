# E189-REGISTRATION.md: pre-registration of the 2026 year-to-date check (E-189)

**Status (2026-11-07, D-337).** Every rule below is fixed and committed before any E-189 code read a 2026 permit value. Nothing scored. Machine-readable twin: `validation/registrations/e189_registration.json` (checked by `pipeline/protocol_v2.py check`; experiment entry E-189 in `validation/experiments.json`; its SHA-256 is in the commit record, since the file changes once more). Protocol file `validation/protocol_v2.json`, SHA-256 `383561961faa1376d35610ca6eee51dd9023fdad13f0df8fde75a316dc99f002`. Where this memo and the JSON differ, the JSON governs.

**Registered (2026-11-07).** The D-336 arm is built and frozen (D-341: counties only), the `guards.G-E` table holds its development readings (origins 2005 to 2020, already seen; `validation/accuracy/e189/component_audit.json`) and the dry run passed again after the D-342 merge, on commit b8d02f35, with both real frozen arms and synthetic outcome files only (`guards.G-F`; record `validation/accuracy/e189/dry_run.json`). After D-342 the D-336 arm was rebuilt into a scratch file: every county and state is identical to the frozen file (only the build commit and time differ). No 2026 value was used. The registration's SHA-256 is in `validation/experiments.json` (E-189) and the registering commit message.

**Amendment 1 (2026-11-08, D-343; machinery only).** [validation/registrations/e189_registration_amendment_1.json](../validation/registrations/e189_registration_amendment_1.json), SHA-256 `35153dda8de874d5f826b8edc8fd22f9688f2076e09dab8a794e5d312c07ab5a`. After the G-G review of 13eb64f5 returned BLOCK, the scoring path was fixed: the release archive is off in the scoring run, with every fetch's URL, UTC time, bytes and SHA-256 in the result; the listings, M >= 6 and the terms, robots and bandwidth checks run before the marker, so only the two downloads and the parse follow it; the code manifest is the scorer's import closure; the dry run goes through pipeline.http with a stubbed open_url and passed 10 of 10 on bea60b83. The pass bar, the arms, every threshold and the fallback are unchanged, and no 2026 value has been read. A network failure or refusal on the two downloads after the marker is a recovery case under a recorded decision, with any file that landed recorded as exposure. Registration SHA-256 now `1d39f1b3867a0854853733497ea85c7bce12a7e22700d6fe88036f19ddd1db87` (was `27930b0693adbae38f9f9c2d40c0a6dc68f59d8608466b3a4756113865a0a655`).

**Amendment 2 (2026-11-08, D-344; machinery only).** [validation/registrations/e189_registration_amendment_2.json](../validation/registrations/e189_registration_amendment_2.json), SHA-256 `9892a9c02ed13178854f1fa9b0265cc135a0ac924cb9b38d24792b1bd0fa9e91`. Rules Gate R11 makes every AI co-authored commit append a row to docs/AI-USE-LOG.md, and the unlock refused any change after the reviewed commit but the review record, the unlock and the start marker, so an honest review and unlock commit could not pass both. The unlock now also allows table rows appended at the end of the AI-USE-LOG (no existing line changed or removed; the log is not in the code manifest). The dry run proves the co-authored review and unlock commit passes the real hooks and the unlock, and that a non-append edit is refused (12 of 12 on b76c00c9). Zero parsed county rows now read INSUFFICIENT EVIDENCE. If the result commit's hook or push fails, the existing result is committed or re-pushed as it is under a recorded decision; E-189 is never rescored. The pass bar, the arms, every threshold and the fallback are unchanged, and no 2026 value has been read. Registration SHA-256 now `3872d3d6b4eb345ab35510a3fb2a3ee090d3a1234f3344d54f140a54bec9db18` (was `1d39f1b3867a0854853733497ea85c7bce12a7e22700d6fe88036f19ddd1db87`).

**Not fully blind.** The D-336 county ranges were adopted after the E-188 result was known and after the D-336 diagnostic on the spent E-188 rows. E-189 is therefore a check of ranges chosen with that knowledge, not an independent confirmation. The scorer writes this label into the result and prints it. State-level readings are also not fully blind (D-339).

**Ruling.** Paul (2026-11-07), verbatim: "Adopt register". He gave it in reply to the recommendation: "Register a test now of today's forecast against the 2026 county permits Census has already published, before anyone looks at them."

**Why.** E-188 (freeze-4) failed its confirmation, and the momentum term caused the failure (D-332). Production will adopt a ranges-only change (D-336, labelled "adopted after the confirmation result; not independently confirmed"). E-189 checks both forecasts on a year no fit has used; for the D-336 arm it is a check, not an independent confirmation (see "Not fully blind" above).

---

## 1. Arms

| Arm | What | Frozen forecast |
|---|---|---|
| freeze3 (benchmark) | The production baseline, E-188 and every other candidate flag off, production settings and 5,000 draws, data through 2025 | `validation/accuracy/e189/forecast_freeze3.json`, SHA-256 `4a34307afc367b12701e44a5044611af3cbfdc822e989ccc08868b8e2c93e215`, built at commit 856490dc |
| d336 (candidate) | The D-336 county range layer as production adopted it under D-341 (Paul, 2026-11-07: "Yes counties only"): freeze-3 point forecasts with the D-336 county ranges (units fix C1; C2 county residual by type and size band and a shared state shock, with the ratio_1993 splice and the regime pick). County quantiles are the D-336 draws' with freeze-3's P50 in the middle, as production publishes them; state ranges stay freeze-3's, byte for byte. Medians unchanged | `validation/accuracy/e189/forecast_d336.json`, SHA-256 `d8a9dfbd198ac8f452a584ef57cfe0a9367f89bad48afdc8cc854669187ef179`, built at commit ea5716ff with `--baseline-ranges d336`, frozen in the ledger |

**What "the 2026 forecast" is.** Production publishes the window 2027 to 2031 and simulates 2026 as an unreported bridge year (D-019), so no 2026 figure was ever published. The 2026 forecast here is freeze-3's code and settings with the window starting in 2026 (`node cli/run.ts --state S --e189-forecast FILE`): year 1 of that run, its draws calibrated as production calibrates a window. The flag is reporting only and production runs never pass it. This is stated wherever E-189 is reported. Since D-336 the production default is the D-336 layer, so the freeze-3 arm is reproduced with `--baseline-ranges freeze3`; at ea5716ff that gives every county and state of the frozen freeze-3 file exactly.

**Year 1 of the D-336 arm.** In 2026 the D-336 draws sit lower than freeze-3's year-1 median: for 1,471 of 2,995 counties freeze-3's P50 is above the D-336 P55 (every other quantile is in order). The 80% and 50% ranges do not use the P50, so P1 and P2 are unaffected; the WIS and the median bias read the published P50 and are secondary. Under D-341 the two arms' state blocks are identical, so state-level readings describe freeze-3 only.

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
- zeros, the imputed share of the county units, and the largest relative 2026 p50 difference between the arms (0 by construction under D-341).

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

Both arms' 2026 and 2027 forecasts are frozen in `validation/forecast_ledger.jsonl` (append-only, `pipeline/forecast_ledger.py`): `e189-freeze3-origin2025-years2026-2027` (commit 20914eb8) and `e189-d336-origin2025-years2026-2027` (the D-341 arm). The 2027 rows are for a later check, which needs its own registration.

## 8. Scoring once

- **Command.** `make e189-score` (release archive off; amendment 1 sets the order: listings, M and the URL checks before the marker, then the two downloads and the parse).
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
| G-C pre-declared fallback | `primary_arm` d336, `fallback_arm` freeze3: if the primary reading is inconsistent, production uses the freeze-3 county ranges (state ranges are freeze-3's in both arms, D-341) |
| G-D no fixed strengths | One coefficient, the seasonal share: estimated (median of 2015 to 2024 ratios), capped at 1.25 in the scorer, applied at months 6 to 12 and estimated for months 1 to 12, with the 2022 to 2024 and envelope sensitivities. Nothing is fitted on 2026. Stated beside it: both arms' range pools are estimated on five-year windows and E-189 is the first test of their year-1 marginal |
| G-E audit what passes | A row for `D336_ranges` and for each of its components in the expansion phase, with a development reading on both gating metrics (`pipeline/e189_component_audit.py`; record `validation/accuracy/e189/component_audit.json`): the whole layer, then the layer with one component taken out at a time, on the E-188 development rows only. Years 1 to 5, expansion origins 2011 to 2020: D-336 80% county coverage 84.99% against freeze-3's 78.18%, so distance 4.99 and no-worse 3.17 points, beyond P2's 3-point margin (years 2 to 6: 0.66). Without C1 coverage is 81.17%; without the state shock 74.25%. Five-year totals, not the year-1 marginal E-189 scores. Recorded before the unlock; nothing changed because of them. Coordinator ruling (D-342 era, Paul: 'You use your own judgment but make sure we don't break the rules'): the pass bar was not changed after the development reading; the risk of a P2 fail is disclosed in advance, and the pre-declared fallback (freeze-3 county ranges, G-C) applies if E-189 reads inconsistent. |
| G-F dry run | `make e189-dry-run`: the full scoring path on a dummy dataset in a throwaway clone with its own bare remote: commit, push, gitleaks (with the R20 lint), branch tracking, unlock, then the second-run refusal. Record `validation/accuracy/e189/dry_run.json`; `guards.G-F.dry_run_commit` names the commit it ran on; the unlock refuses if any code-manifest file changed since |
| G-G reviewed commit only | `review_record` `validation/reviews/<commit>.json`, required. The coordinator writes it after an independent review; the shared unlock (`pipeline/scoring_unlock.py`) refuses without it and if anything but the review record, the unlock and the start marker changed after the scoring commit |

## 10. Exposure disclosure

E-189 code reads no 2026 value before the unlock. Earlier work did read some:

- E-137 and E-141 (2026-10-18) read the April 2026 state year-to-date files as a momentum signal, and a committed E-141 record quotes one state's January to April 2026 total.
- G1 (E-155, 2026-10-19) downloaded the January to August 2026 county and state monthly files into a local folder outside this checkout.
- While this registration was prepared, a search of committed documents displayed that one state total (the E-141 record). No 2026 file was opened.

Neither arm's forecast reads any 2026 value: the data end in 2025, freeze-3 was tagged on 2026-10-23 with no momentum term, and the D-336 components were chosen on origins 2005 to 2020. The exposure cannot move the frozen forecasts. It is disclosed because the 2026 year to date is not untouched.

**Ruling D-339 (Paul, 2026-11-07, verbatim: "accept approve").** The exposure is accepted: E-189 counts as fresh with the reads above disclosed. State-level readings are labelled "not fully blind"; county-level readings are the main test. Freeze-3's 2026 forecast is the `--e189-forecast` run with the window starting in 2026 (section 1).
