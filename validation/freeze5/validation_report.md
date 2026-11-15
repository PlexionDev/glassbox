# Freeze-5 full validation: the report

Branch f5/validation, from tag freeze-5 (bc172f6a1). Run 2026-11-15 on this worktree, with git-ignored data linked
read-only from ~/Projects/permit-f5build (data/processed, data/raw, data/archive, data/cache, data/law, node_modules,
.venv; the four fiscal raw folders from ~/Projects/permit-f5fiscal2). data/asof and data/partc_parcels were not linked.
The plan, written before anything ran: validation/freeze5/validation_plan.md. Every rerun record:
validation/freeze5/rerun/<item>/ (the committed records are unchanged); exit codes and timings:
validation/freeze5/rerun/status_run1.tsv and status_run2.tsv.

"Freeze-3.3" below means the committed record, last written at D-363 (2026-11-08), which freeze-5 did not regenerate.
Nothing was tuned or changed to make a check pass. No seen result was used to justify any change.

## Summary in plain words

- Most checks pass on freeze-5, and most component checks reproduce their freeze-3.3 records exactly.
- Five checks fail as their tools define them: the live golden runs, the regeneration record's tag field, the law
  corpus replication, the freeze regeneration rehearsal, and the scorecard's golden row that follows from the first. One reproducibility weakness was found:
  the Pennsylvania run gives different numbers when the sensitivity cache has not been built first.
- Eleven items were not run, because their tools read a sealed path, need files this machine does not have, or install
  packages outside the lockfile.
- Every one-shot test already scored is SEEN and was not rescored.
- One fresh held-out check (E-197, October 2026 permits) is registered and pushed, and is not scored.

## A. Gates and internal consistency

| Id | Item | Freeze-5 result | Compared with freeze-3.3 | Pass or fail |
|---|---|---|---|---|
| V1 | `make test` | pytest 2,000 passed, 2 failed on the first run: both failures were the E-197 draft registration (written during that run) missing protocol v2 fields; fixed in the registration before it was registered. The final run on the committed tree is in section F | D-415 at freeze-5: pytest 1,999, node 853, law 149, lenses 78 | see section F |
| V2 | `make rules-check` | all applicable checks pass, R20 included | same | pass |
| V3 | `make golden-ci` | 3 of 3 match | freeze-5 had accepted them as E-195 | pass |
| V4 | `make golden` (live) | 0 of 7 match: every state's run hash differs. In all 7 the headline summary fields are unchanged; the differences are the model code (the live goldens were last accepted at freeze-3.3, D-363, and never re-accepted after freeze-5's code changes) and three Pennsylvania report-only figures: ADU benchmark 3,764 to 3,770, missing middle 5,720 to 5,726, fees 7,338 to 7,340 | 7 of 7 accepted at D-363 | fail (not accepted here: accepting needs an experiment that explains the change) |
| V5 | regeneration record `--check` | fails: the record does not name the freeze-5 tag ("the record says None"; the tag points at bc172f6a1) | at freeze-3.3 the tag was filled in after the cut (D-365) | fail (record left as is) |
| V6 | lever grid record (291 runs) `--check-only` | pass | matches D-415 | pass |
| V7 | number check R14 | 1,280,797 anchored numbers in 156 files, 0 problems | D-417: 1,280,797 | pass |
| V8 | input medians `--check` | current | same | pass |
| V9a | `make law-replicate` | 52 differences in 51 jurisdictions: the linked law corpus holds 2026-10-23 snapshots while the committed manifests are dated 2026-10-18 and 2026-10-19 ("re-run the manifest after a re-pull") | not recorded at freeze-3.3 | fail (a data setup mismatch between the corpus on disk and the committed manifests; not changed) |
| V9b | `make law-health` | PASS, 51 jurisdictions; AZ and NE not acquired (refused by the source guard) | same | pass |
| V10 | PA and NH runs reproduce the published freeze-5 runs | NH: byte for byte. PA: byte for byte only after `make sensitivity` has built the sensitivity cache. Run first without it, the same command gives the same run ID (cefc59635355) but different numbers: five-year baseline 120,494 / 138,036 / 168,397 against the published 120,694 / 138,620 / 169,533 | at freeze-3.3 the published runs were also made after `make sensitivity` (freeze-regenerate step 1) | pass with the cache; a reproducibility weakness without it: the published reproduce command does not include `make sensitivity`, yet the result depends on it |
| V11 | `make profile` (PA build) | 50.3 s | 48.5 s; target under 2 min | pass |
| V12 | `make sensitivity` (PA, NH) | ran | | pass |
| V13 | Sobol indices | values within 0.0001 of the record; one pair of very small indices swaps rank (a hazard input, after E-195) | freeze-3.3 record | pass |
| V14 | stress tests | 14 of 14 | 14 of 14; the stressed figures moved with freeze-5's scenario changes (for example NH missing middle at live draws 1,025 to 686) | pass |
| V15 | all-states health | 51 of 51 | 51 of 51 | pass |
| V16 | freeze regeneration rehearsal (`make freeze-regenerate-dry-run`) | stopped after 22 minutes at the step `pipeline.briefs --extract` (KeyError '42' in the brief-run keys); the sensitivity cache, brief runs, durability report, law reach and lens publish steps before it ran. The published folders were restored afterwards (git checkout and clean, as the tool's header says) | at freeze-3.3 the same tool could not run end to end either; D-363 ran its steps by hand. Freeze-5's own regeneration (D-406, D-415) was recorded byte for byte and V6 and V7 confirm it | fail (the rehearsal tool does not complete on the freeze-5 tree; not changed) |

## B. Component accuracy

| Id | Item | Freeze-5 result | Compared with freeze-3.3 | Pass or fail |
|---|---|---|---|---|
| V17 | eligible lots and lot room (hide-one-county and hide-one-state) | reproduces the record exactly: lots typical error 0.04 (target 6% or less), 80% coverage 0.800; lot room 0.773 | identical | pass (meets) |
| V18 | sibling zoning share | reproduces exactly: typical hide-one-state error 0.211 | identical | reported (no target) |
| V19 | fee prior | reproduces exactly: typical hide-one-county error $3,956 | identical | reported |
| V20 | ADU uptake σ calibration | reproduces exactly: miss factor 1.67 (target 1.8 or less); bias 0.268 (target within ±10%) | identical | miss factor meets; bias misses, as at freeze-3.3 |
| V21 | miss maps | reproduce exactly | identical | pass |
| V22 | `pipeline.crossval lock` | not run: it writes the lock file, it is not a check | | not run |
| V23 | demand layer (E-029) and decennial target | reproduce exactly | identical | as recorded |
| V24 | older-owner releases back-test (PA and NH tuning rows) | median log error 0.088 (was 0.117) for owners 55-64 to 65-74; share of counties inside the model range 0.013 (was 0.0) | moved with freeze-5's run code; nothing tuned | reported (tuning rows); the eight held-out-state rows were not rerun (the E-145 fresh table is not on this machine), so the scorecard keeps 0.774 and 0.838 from the record |
| V25 | cost floor check | not run: needs pandas and xlrd outside the lockfile (uv would install them at run time) | | not run |
| V26 | labour cost term | baseline error 0.1708 (was 0.1716); no candidate beats it by the rule | small move | as recorded |
| V27 | value gap calibration | hide-one tuning error 0.681 (was 0.675); 1,111 tuning counties (was 1,108) | small move with freeze-5 inputs | reported |
| V28 | external benchmarks | PA baseline unchanged (ratios 1.046 and 0.616 to the two published figures); ADU 3,912 (was 3,907), missing middle 5,608 (was 5,604) | moved with freeze-5 | reported |
| V29 | Five Lenses validation | 5,490 results; recompute identical; no green with a red check | first rerun failed for want of the brief runs on disk; passed with the build's verified brief runs (PA and NH byte for byte, V10) | pass |

## C. Baseline back-tests and summary reports

| Id | Item | Freeze-5 result | Pass or fail |
|---|---|---|---|
| V30 | outside replication of the E-058 table from public data (`make replicate`, fresh clone, about 0.47 GB downloaded through the pipeline) | every headline number within tolerance: 23,732 counties, 50 states, model mean absolute log error 0.533, county 80% coverage 0.727, state 0.749, every benchmark verdict the same (beats avg5, ties last3, beats last1, drift and trend10). Input bytes differ from the reference run (fresh downloads) | pass |
| V31 | rolling-origin back-test (`make scoring-v4`) | not run: reads data/asof (sealed) | not run |
| V32 | D-207 breakdowns | not run: reads data/asof (sealed) | not run |
| V33 | cycle bias | not run: reads data/asof (sealed) | not run |
| V34 | evaluation contract recompute | not run: data/eval is not on this machine and its retrocast part reads validation/retrocasts (sealed) | not run |
| V35 | judge sweep | not run: reads data/asof (sealed) | not run |
| V36 | humming report | not run: pipeline/humming.py reads validation/retrocasts/* and the locked set's content (sealed). The committed report (freeze-3.3): 2 met (skill, levers), 5 not met (calibration, sharpness, bias, blind tests, robustness), 1 not yet measurable (reform effects). Freeze-5's 2026 baseline forecast equals freeze-3's quantile for quantile (E-197 forecast check), so criteria 1 to 4 rest on the same baseline; this is an inference, not a rerun | not run |
| V37 | scorecard (`--label freeze5`, on the rerun records) | 14 meets, 4 misses, 24 reported, 5 not yet measured. The one row that moved: golden runs 3 of 10 (misses), from V4 | freeze-3.3: 15 meets, 3 misses | the golden row fails; every other row as at freeze-3.3 |
| V38 | fresh-case pre-registration rehearsal | not run: reads the fresh-case records under validation/retrocasts (sealed) | not run |
| V39 | lenses for every state | not run (time); V29 covers the lens checks | not run |

## D. Tests already scored once (SEEN)

Every result here is **seen, informational, not a fresh test**. None was rescored; the scorers refuse a second score.
Values are restated from the original records.

| Id | Test | Original result (record) | Freeze-5 |
|---|---|---|---|
| S1 | Raleigh blind test E-182 | FAIL: 301 against 616 to 2,146 (D-281) | seen, informational, not a fresh test; not rerun (sealed records) |
| S2 | Grand Rapids blind test E-183 | FAIL: 117 against 103 to 443, interval score against the no-reform baseline fails (D-281) | seen, informational, not a fresh test; not rerun |
| S3 | locked test set and locked ADU set | ADU set within its band (observed over estimated 0.688; band 0.5 to 2.0); other families reported (D-282) | seen, informational, not a fresh test; `make final-accuracy` refuses |
| S4 | E-106 | not run (D-283) | not run |
| S5 | E-181 district allocation | PASS (D-269) | seen, informational, not a fresh test; not rerun (its tool reads a sealed path) |
| S6 | T3 and T3b (E-174, E-178) | reject | seen; not rerun |
| S7 | E-188 freeze-4 confirmation | FAIL (D-332) | seen; refuses |
| S8 | E-189 2026 January to September | inconsistent; freeze-3 ranges restored (D-345); freeze-3 arm: county 80% coverage 0.910, state 0.809 | seen, informational, not a fresh test. Freeze-5's 2026 forecast equals that arm exactly, so this reading applies to freeze-5 unchanged |
| S9 | E-192 lot room on fresh Minnesota counties | PASS (D-398) | seen; refuses |
| S10 | E-194 Market five-year balance | FAIL (van Elteren p 0.69) | seen; refuses |
| S11 | E-184, E-185, E-186, E-193 | retired, closed or registered and unscored | not scored here |
| S12 | Spokane | sealed reserve | not run (f5/spokane lane) |
| S13 | Montana | sealed | not run |

## E. Fresh held-out check

**E-197**: freeze-5's 2026 county and state forecasts against the October 2026 month of the Building Permits Survey
(January-October less January-September year to date). Census had not posted October 2026 when it was registered
(listing read 2026-11-15: latest files co2609y.txt and st2609y.txt, posted 2026-10-27). Primary reading: state 80%
coverage in 70 to 90%; county reported. Registered with G-A to G-G (R20 PASS), G-F dry run passed on
244765beb49e5254de964235781acae9453c7551. Registration validation/registrations/e197_registration.json, SHA-256
ab44a0e544096e3c875d53e9c834f62d4c480fdb5b28cdc77361f9833cdb5558, commit 64d6d3c438f59b640c9c35099e15208f5c3a6513,
pushed 2026-11-15 08:19:09 UTC (03:19:09 ET). **Not scored.** It waits for Paul's pre-registration email, the
coordinator's G-G review record and Census's October posting. Limits stated in the registration: one month after nine
months E-189 already scored on the same forecast, so it is not independent of E-189, and protocol v2 reads it as
INSUFFICIENT EVIDENCE by construction.

Why no other fresh check: annual county permits run through 2025 (the vintage register's latest release), and freeze-5
fits on them; January to September 2026 is spent by E-189; no unseen held-out state remains (WA, NC and MI spent,
Montana sealed, Spokane in another lane).

**Amendment 1 (D-422, 2026-11-15):** the G-G review returned FIX FIRST, so registration ab44a0e5 is superseded and
its email was never sent. The amended registration (same path) has SHA-256
b34a5442b651875f3c4fa63cccdfac4625c71001944d91dd515639b581a4f62a, a new G-F dry run on
de02bc132683fbdf354fdcbd740ac2eccf3c1a8b, the flag rule coded as registered, a branch guard (scoring branch
f5/e197-score), the month-share caveat with a reported envelope reading, and stated power cut-offs (47 states:
inconsistent at 25 or fewer or 46 or more covered, inconclusive 26 to 32 and 43 to 45, consistent 33 to 42).

**Amendment 2 (D-422, 2026-11-15):** after the second G-G review, b34a5442 is superseded too. Registration SHA-256
74d01e6c0fd036d348ae971d454ccbf0826b99ea74aa04601dd93a7915195ba5, G-F dry run on
40a2ff4122de33b447145515910d7e35f1bbbdf5. The envelope reading is a loose outer bound, reported only, and no longer part
of the inconsistent effect; the branch guard accepts only f5/e197-score; resume refuses any marker that reached a remote.

## F. Final runs

- `make test` on the final tree: pytest passes (exit 0; the run just before the allowlist fix: 2,016 passed, 1 failed, 22 skipped, 1 xfailed); TypeScript and app typecheck pass; node tests 852 pass, 0 fail (861
  listed); law 149 of 149; lenses 76 pass, 0 fail (78 listed). On the way, the outbound guard test flagged the E-197 dry run's
  local `git clone` and its variable command; both were added to the test's allowlist with their reason, as for E-189,
  E-193 and E-194 (no network call is added).
- Rules Gate (`make rules-check`, V2, and the hooks on every commit of this lane): all applicable checks pass, R20 included
  (E-197 PASS).

## G. Disclosures

- No sealed path was opened, read, listed, hashed, searched or looked up in git history by this lane. One command was
  refused by the session's permission check before it ran: a `git diff --stat` between freeze-3.3 and freeze-5 over
  validation/ without the sealed-path exclusions; it ran nothing. The diffs that ran used the exclusions.
- The production code read the sealed county-year list and the locked-unit lists only through its guard modules.
- The PA run in V10 (without the sensitivity cache) was the run the first external benchmark rerun used; V28 and the
  scorecard were rerun on the reproducing PA run, and only that rerun is reported.
- The fiscal raw folders were linked from ~/Projects/permit-f5fiscal2 (the build worktree lacks them).

