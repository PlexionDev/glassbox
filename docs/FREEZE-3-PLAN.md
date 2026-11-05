# FREEZE-3-PLAN.md — model-freeze-3: checklist, blockers, rehearsal and the ordered path to the blind tests

> **Note (2026-10-25, D-298):** dated plan, kept as written. Done since: model-freeze-3 approved and cut (D-280), blind tests scored once (D-281), locked set scored once (D-282), no-inspection lift for WA, NC, MI and MT (D-284), calibration card approved (D-285); current state in docs/DECISIONS.md.

Prepared 2026-10-22 under D-270 (P9 started, Paul 2026-10-22). Nothing in this file has been run against real data except the rehearsal in section 3. **No tag was created, nothing was pre-registered, pushed as a registration, timestamped or unsealed, and no WA, NC, MI or MT output, sealed or locked content was read.** Paul is unavailable on 29 October; every ruling below is batched to reach him by the evening of 27 October.

## 1. Freeze checklist for model-freeze-3

The checklist is docs/TUNING-PROGRAM.md ("Freeze criteria updated", 2026-10-17); the machine-readable copy is validation/freeze_checklist.json (statuses change only with Paul's sign-off, so none was changed here; each item now has a `freeze3_review` note).

| Item | Status for freeze-3 | Why |
|---|---|---|
| 1 Stage D closed | Holds | Baseline bias still disclosed (limit 23; D-202 figures). Nothing since D-225 reopens Stage D. |
| 2 E-056 decided | Holds | Unchanged. |
| 3 Tuning cases scored | Holds | Verdicts stand; D-252 only labelled the earlier retrocasts and added the production-settings guard. |
| 4 County Business Patterns test | Holds | Unchanged (E-070, D-097). |
| 5 Lever library and limits register | Holds | Limits 47–51 added since (D-252, D-266, D-268) keep the register complete. |
| 6 P1 levers 1–5 | Holds | D-239 (commercial land marks counties without ACS) and D-247 (TOD frequent-bus provenance) are disclosed fixes; golden-checked when made, re-checked under item 9. |
| 7 Missing-middle re-tune | Holds | E-074 held (D-113); the cost fix went to P6 (D-251), now disclosed future work (D-266). |
| 8 Weakness fixes W1, W2, W4, W6 | Holds | D-256 (mortgage spread re-derived from FHFA's National Mortgage Database) is a disclosed source fix within W1; W2, W4 and W6 unchanged. |
| 9 Golden re-run on the freeze candidate | **Open** | Reopened by D-235 for the developer-choice layer. That layer is shelved as disclosed future work (P5 and P6, D-266), so it never entered production, but production has changed since candidate-1 (D-239, D-245, D-247, D-252, D-256, E-181/D-269). The re-run must be made on the final freeze-3 candidate commit (after the last code commit, including the as-of record refresh) and signed off; rehearsal results in section 3. |
| 10 Raleigh and Grand Rapids pre-registered | **Open** | See blockers B1–B5. Protocol v2 fields: done on this branch (D-270), subject to rulings. |
| 11 Locked test set scored once | **Open** | `make final-accuracy` refuses before the tag (rehearsed). Held for Paul's separate go-ahead (D-233); it also scores the locked ADU set (D-082, D-229); then E-106 (Stage G) and the calibration card. |

Items 1–8 were signed off on 2026-10-19 (D-225), before the changes listed above; none reopens an item, but Paul's re-confirmation is the first ruling (A1).

## 2. Blockers (each must clear before the tag unless marked)

- **B1 — The as-of run cannot skip the ADU block.** cli/run.ts stops a fresh case whose California ADU table is not as published before the cutoff (D-255; both as-of records list `ca_adu_county_year` as truncated_current) and stops any as-of run with no California ADU calibration rows. The drafts (D-257, D-261) require an option to run a fresh case without the ADU component, added, disclosed and reviewed before pre-registration. It is scoring-neutral (the scored 2–4 unit total has no ADU term), and it is not built. Without it `make prereg-fresh` fails at the first model run, after the tag.
- **B2 — Both overlays are still marked pending.** Each overlay.yaml carries `status: pending: pre-registration only after model-freeze-3 ...`; `make prereg-fresh` refuses until Paul approves them and the status line is removed.
- **B3 — D-270 rulings:** experiment ids E-182 and E-183 (unassigned on every branch as of today), label historical_forecast, vintage label revised-history diagnostic. The verdict is settled: D-083's rule decides and v2 is shown beside it (Paul, 2026-10-22, recorded as D-273); the fields carry gate `report_only`, `gating` [] and the command refuses a gating v2 block. The effect specification and its difference-in-differences gate stay as registered.
- **B4 — As-of refit records are stale.** The case files or overlays and the refit code paths changed since the recorded refit (6497c37c). After B1 and B2 and the last code commit, run `make asof-fresh CASE=raleigh_missing_middle_2021` and `CASE=grand_rapids_housing_now_2018` on the candidate (outputs to logs, hashes compared) and commit the refreshed records. Not rehearsed: the refit loads sealed-year files in memory (D-102), which this preparation did not trigger. If a refit file no longer reproduces byte for byte, it needs a ruling (`--replace-refit ... --ruling D-NNN`).
- **B5 — Item 9 sign-off** on the final candidate commit (status `done` with evidence in validation/freeze_checklist.json; `make prereg-fresh` checks items 5–9).
- **B6 — Red-team review of all changes** since model-freeze-2 (MODEL-V2-SPEC P9: red-team review, golden re-run, then the tag). Not started.
- **B7 — Items 1–8 re-confirmation (A1)**, and confirmation that P5/P6 are shelved for freeze-3 so the D-259 cutoff (13 November) does not hold the freeze, and that P2.5 is disclosed future work (D-268).
- **B8 — Rehearsal findings to fix before the tag:** the R16 page-limit failure of six printed documents (Policy Scenario Comparison 5 pages against 4) and the freeze-regenerate / pre-registration sequencing (section 3). The district-bundle failure is fixed.

## 3. Rehearsal (2026-10-22, HEAD of stageF/freeze3-prep, no tag)

Commits 47872050 and 75b8027c; logs in outputs/rehearsal/ (git-ignored). Masked states appear only as hashes or pass/fail.

| Step | Result |
|---|---|
| `make prereg-fresh MODEL=model-freeze-2`, `make final-accuracy`, `make freeze-regenerate` | Each **refused** before reading anything (no freeze tag on HEAD), as designed. No tag on HEAD before or after. |
| `make prereg-fresh-dry-run` | Pass: byte-identical twice; both synthetic pre-registrations carry `registration_v2` and pass P7's check. |
| `make prereg-fresh-status` | Ready: effect specification (D-229), pass/fail rule, as-of inputs (restored from archives matching the records), v2 fields for both cases. Missing: item 9; both overlays pending (B2); both refits stale (B4); the tag. |
| `make freeze-regenerate-dry-run`, attempt 1 | **FAIL**: 4 published files not remade: app/public/bundles/{pa,nh}/districts/{shapes,districts}.json. They are copied from outputs/app-districts, which no step wrote, so a fresh freeze worktree could not remake them. **Fixed** (75b8027c): `districts.app_shapes` for PA and NH now runs before the bundles; output byte-identical to the committed files. |
| `make freeze-regenerate-dry-run`, attempt 2 | Pass (24 min): 16 code hashes match model/src (d986c6a7b92e24af); every published file remade; 86 tracked files changed, all run IDs (commit-bound), no model hash change. |
| PDF page limits (R16) on the dry run's prints | **FAIL**: five one-page briefs print on 2 pages (nh-current-law, pa-current-law, pa-hb2185, pa-hb2186, pa-sb1346) and the Policy Scenario Comparison on 5 pages (limit 4). freeze-regenerate's own check (tools/brief_check.py) does not count pages, so the step passed; `make rules-check` fails R16 whenever these PDFs are present. Must be fixed before the tag (B8). |
| Sequencing | **Finding**: freeze-regenerate leaves the tree changed, while `make prereg-fresh` needs a clean tree with the tag on HEAD, and freeze-regenerate needs the tag on HEAD. Run freeze-regenerate in a second worktree at the tag and commit its output after the pre-registration commits (section 4). |
| `make golden` (live) | Pass: CA, FL, NH, OH, PA, TX, WA match (WA by hash and pass/fail only). |
| `make golden-ci` | Pass. |
| `make eval-recompute` | Pass: 112 of 112 contract numbers, 4 of 4 others, masked-state checks 4 of 4. |
| `make test`, `npm test`, `make rules-check` | Pass on 75b8027c (make test after an environment fix below); npm test 482 pass. |
| Environment (not machinery) | The first attempt lacked data/processed/frequent_bus_stops.parquet, data/eval and data/law in this worktree, so `make sensitivity`, golden live and eval-recompute stopped; fixed by linking the same folders the E-181 worktree used. A symlinked data/bandwidth fails test_bandwidth's ignore check; a copied folder passes. A freeze worktree needs the same data set-up. |
| Not rehearsed | The as-of refit (it loads sealed-year files in memory), a real pre-registration run (it would make the forecasts), OpenTimestamps stamping, scoring, the locked set. |


## 4. The ordered path (commands and Paul's approvals)

Every step runs on the private repository only (D-258); nothing is published. Pushes are fast-forward only (D-262).

**Phase 0 — before the tag (rulings A1–A5 by 27 October evening).**
1. A1: re-confirm items 1–8; P5/P6 shelved for freeze-3 (D-259 cutoff superseded); P2.5 future work (D-268).
2. A2: rule on D-270 (E-182, E-183; historical_forecast; revised-history diagnostic). The verdict rule is already settled (D-273).
3. A3: approve building the fresh-case "without ADU component" run option (B1) and its disclosure; build, review, merge.
4. A4: approve both overlays as they stand (remove the `status` line; content unchanged).
5. A5: approve the red-team panel on the candidate and the before-freeze fixes it finds (B6); fix rehearsal findings (B8).
6. `make asof-fresh CASE=raleigh_missing_middle_2021`, `make asof-fresh CASE=grand_rapids_housing_now_2018`; commit the records (B4). A6 (only if a refit file differs): a ruling for `--replace-refit`.
7. On the candidate commit: `make test`, `npm test`, `make rules-check`, `make golden`, `make golden-ci`, `make eval-recompute`, `make freeze-regenerate-dry-run` (then restore the published folders), `make prereg-fresh-status` (everything ready except the tag), `make prereg-fresh-dry-run`.
8. A7: sign off item 9 (golden re-run on that commit); commit `"status": "done"` with the evidence. This is the freeze commit.

**Phase 1 — tag.** A8: go-ahead to cut the freeze. `git tag -a model-freeze-3 -m "model-freeze-3 (D-NNN)"` on the freeze commit (no push yet; `make prereg-fresh` pushes the tag atomically with the pre-registration). In a second worktree checked out at the tag: `make freeze-regenerate` (about an hour; it leaves the published folders changed, which is why it does not run in the pre-registration worktree, see section 3).

**Phase 2 — pre-register and push.** A9: go-ahead for `make prereg-fresh MODEL=model-freeze-3` in the freeze worktree (clean, on the branch, at the tag). It refuses before any model run unless every gate passes, including the v2 check; pre-registers both cases from one commit, pushes the branch and the tag, writes the copy-ready email for Paul (commit hash, branch, push time, path, P10/P50/P90, SHA-256) to outputs/prereg_fresh/model-freeze-3/email.txt, stamps both files and pushes the pending proofs. Then commit the freeze-regenerate output (published runs, briefs, bundles, validation/freeze_regeneration.json) on the branch. After a few hours: `uv run python -m pipeline.retrocast timestamp-verify <case>` for each case; commit and push the upgraded proofs (D-229: scoring refuses a pending proof).

**Phase 3 — unseal and score once.** A10: go-ahead to score. `GLASSBOX_NO_INSPECT_OVERRIDE=<reason> uv run python -m pipeline.retrocast score raleigh_missing_middle_2021`, then `... score grand_rapids_housing_now_2018` (outcomes download only after the committed, pushed, upgraded pre-registration; one score each; D-083 verdict with the v2 scores beside it). Commit the results.

**Phase 4 — locked set.** A11: go-ahead for item 11 (D-233). `make final-accuracy` (the locked ~20% set and the locked ADU set, once; refuses unless model-freeze-3 is on HEAD with a clean tree, so run it in a worktree at the tag). Then E-106 on the locked 2024–2025 county-years (`GLASSBOX_ADU_TRANSFER_DIR=... node cli/adu-transfer.ts --e106-locked-test validation/experiments/e106/locked_test.json`; never changes the frozen model). A12: approve the calibration card for publication in the repository (validation/calibration_card.json and its documents).

**Phase 5 — unmask WA, NC, MI, MT.** A13: lift the no-inspection rule (D-157 says "until the fresh cases are scored"): update validation/no_inspection.json and the scan with a decision; the Spokane and Montana seals are separate and stay unless Paul rules otherwise.

**Phase 6 — all-states rebuild and sweep.** `make all-states`, `make lenses-all-states`, the judge sweep (`uv run --frozen python tools/judge_sweep.py run`, then `judge`), `make humming`. A14: review the sweep; after the tag only genuine bug fixes change the model (D-233), each logged with its golden diff; everything else goes on the post-freeze list.

## 5. Approvals Paul must give, in order

| # | Approval | When | Blocks |
|---|---|---|---|
| A1 | Items 1–8 re-confirmed; P5/P6 shelved for freeze-3 (D-259 cutoff superseded); P2.5 future work | by 27 Oct | everything |
| A2 | D-270: E-182/E-183, historical_forecast, revised-history diagnostic (verdict settled by D-273) | by 27 Oct | B3, prereg |
| A3 | Build the fresh-case run option without the ADU component (scoring-neutral) and its disclosure | by 27 Oct | B1, prereg |
| A4 | Approve both overlays as they stand (status line removed) | by 27 Oct | B2, refit refresh |
| A5 | Red-team panel on the candidate; before-freeze fixes, including the R16 page-limit fix (B8) | by 27 Oct | B6, B8 |
| A6 | Only if a refit no longer reproduces: replace it under a ruling | at step 6 | B4 |
| A7 | Item 9 signed off on the candidate commit | before the tag | freeze commit |
| A8 | Cut model-freeze-3 | after A7 | tag |
| A9 | Pre-register and push both cases (`make prereg-fresh`) | after the tag | blind tests |
| A10 | Unseal and score Raleigh and Grand Rapids once | after upgraded proofs | unmasking |
| A11 | Score the locked set once (item 11) | after A10 or with it | calibration card |
| A12 | Calibration card | after A11 | P9 done |
| A13 | Lift the no-inspection rule for WA, NC, MI, MT | after A10 | rebuild |
| A14 | Accept the all-states rebuild and sweep (bug fixes only) | after A13 | release work |

A1–A5 can be given in one reply. A6–A8 can be pre-authorised conditionally (for example "cut the tag when items 9 and B1–B8 are green") if Paul wants the freeze to proceed on 29 October without him; A9–A14 each change something that cannot be undone and are listed separately.

Post-freeze bug list: validation/freeze3/post_freeze_bugs.md (D-280).
