# Live goldens at freeze-5: every change traced, accepted (D-424)

The seven live goldens (`make golden`, cli/golden.ts, 300 draws, seed fixed) were last accepted at D-363 (freeze-3.3)
and not re-accepted after freeze-5's code changes, so all seven failed by run hash at the freeze-5 validation (V4).
Every difference is traced below to its decision row. Nothing was tuned; no difference was left untraced.

**Status: traced, not committed (held).** `make golden ACCEPT=D-424` was run and passed (then `make golden`: 7 of 7
match), but accepting moves the stored golden medians that validation/external_benchmarks.json records at build time
(tests/python/test_external_benchmarks.py, test_panel_is_current_with_the_golden_runs), so `make test` then needs
`pipeline.external_benchmarks` rerun. That rewrites published figures in docs/EXTERNAL-BENCHMARKS.md, which still
cites the freeze-3.3 runs (for example PA ADU 3,907 to 3,912, missing middle 5,604 to 5,608, fee 7,392 to 7,393, HB
2185 6,043 to 6,051, every run ID). A change to published numbers waits for the coordinator, so neither is committed.

## Method

- Before: the D-363 golden outputs kept in <projects folder>/permit-parcels/outputs/golden/live/ (2026-11-08). Each one's
  canonical hash (cli/golden-lib.ts canon, report-only blocks out) equals the committed validation/golden/live/
  run_<fips>.json sha256 for all seven states, so they are exactly what was accepted.
- After: `make golden` on this branch (model code = freeze-5).
- Every differing JSON pointer of the canonical form was listed, per state. Washington (53, a no-inspection state in
  the golden tool) was compared by pointer only, never by value.
- Pennsylvania was also rerun at freeze-5 with Westmoreland's partial-map flood share switched off (cli/hazard-profiles.ts
  PARTIAL_FLOOD_MAPS empty; restored at once with git checkout; diagnostic only).

## What changed, and why

| Change | States | Pointers | Decision row |
|---|---|---|---|
| Hazard method text names the partial-map flood rule (Westmoreland, about 2% of its land) | all 7 | /hazards/method | D-405 (E-195) |
| Parking and TOD results carry the evidence label and limit ("disagrees with published evidence: see limits") | all 7 | /scenarios/2 and /scenarios/3 evidence_label, evidence_limit (added) | D-387 revision (5463cf30a) |
| Every run records its lever settings (all at official values) | all 7 | /lever_settings (added) | D-387 (70e08bc48, 5463cf30a) |
| Westmoreland County (42129, county row 64) flood share taken over its land: its hazard add-ons, flood insurance, cost floor and value gap, its county increments, and the statewide sums they enter | PA only | 1,678 pointers in hazards, scenarios, adu_types_variant, value_gap, district_increments and sensitivity; the report-only blocks | D-405 (E-195) |

No headline summary field moved in CA, TX, FL, OH, NH or WA. In Pennsylvania the three summary fields that moved are
all Westmoreland's flood share:

| Summary field | D-363 | Freeze-5 | Decision row |
|---|---|---|---|
| ADU benchmark, five-year median | 3,764 | 3,770 | D-405 (E-195): Westmoreland's ADU increment median 23 to 29 |
| Missing middle benchmark, five-year median | 5,720 | 5,726 | D-405 (E-195): Westmoreland's median 63 to 71 |
| Fee benchmark, five-year median | 7,338 | 7,340 | D-405 (E-195): Westmoreland's fee increment range 38 to 167 becomes 39 to 169 |

The check: with the flood share switched off, Pennsylvania's freeze-5 golden run differs from D-363 only in the three
all-state rows above (6 pointers), exactly as the other six states do, and its report-only hash returns to the D-363
value (f4d0fdcc...9cad). So every Pennsylvania figure change, report-only blocks included, is E-195, and the rest of the
hash change everywhere is text and records from D-387 and D-405. These match the reasons the freeze-5 figure diff
gives for the published files (validation/freeze5/figure_diff.md: "Westmoreland's flood share over
its land", "Pennsylvania runs regenerated (Westmoreland's flood share moves statewide sums)", D-405 (E-195)).

The golden fixtures (CI, `make golden-ci`) were already accepted at freeze-5 as E-195 and pass; they are not changed.

## Accepted (coordinator's approval, D-424 round 2)

Accepted with `make golden ACCEPT=D-424` on the trace above only (D-387, D-405, E-195); `make golden` then matches 7 of 7.
The external benchmark panel was rebuilt on the freeze-5 runs (pipeline.external_benchmarks): every row now cites a
freeze-5 run ID, and HB 2185's row is the bill's own section 602(d) reading (the published brief run, byte for byte:
4,758, 80% range 2,698 to 7,694), with HB 2185 applied in every municipality kept beside it as a labelled what-if
(6,051, 3,365 to 9,887). Scorecard after both: 15 meets, 3 misses, 24 reported, 5 not yet measured (golden runs 10 of 10).
No validation result was used to justify any of it.
