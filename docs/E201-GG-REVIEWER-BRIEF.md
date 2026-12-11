# E-201 (Montana forward test): brief for the independent G-G reviewer

Internal working note for the guard G-G review (docs/TEST-GUARDS.md). It is not a submission document.

**Update after the pre-lock review (amendment 2, D-495).** The first review asked for fixes before any lock. They are in pipeline/montana_score.py (D-494) and the registration's amendment 2, and the dry run was redone on the fixed scorer (seven cases, validation/accuracy/e201/dry_run.json). For the re-check, read the registration's measures.M1_primary.check_order, window.not_posted_rule, forecast.latest_lock_date and lock_rules, and the scorer's `lock` and `score` commands. The separate `forecast` command described below no longer exists; `lock` builds the forecast, writes the lock and rebuilds the scorecard bundle in one step. Where this brief and the registration differ, the registration wins.

## Who reviews

G-G needs a review from someone who did not write the E-201 registration, the scorer or the dry run. The Montana lane wrote all three, so it cannot review them. The coordinator writes the review record after that independent review.

## Do not open

Never open, read, list, hash or search any of these:

- validation/locked_test_set.json, validation/sealed_county_years.json, validation/retrocasts/, validation/fresh_adu/
- data/asof/, data/raw_asof/, data/partc_parcels/
- ~/Projects/permit-private/sealed-cases/
- past versions of assumptions/scenarios.yaml
- any Montana permit figure

Every published Building Permits Survey annual state file has a Montana row, so do not open any real `stYYYYa.txt` file, not even an old one. To check the file layout, use the Census Bureau's layout notes or the synthetic files the tests build.

## State at handoff

| Item | Where | State |
|---|---|---|
| Registration | `validation/registrations/e201_registration.json` | Amendment 1. DRAFT under R20 until G-G. Its SHA-256 is in `e201_registration.sha256`, `validation/experiments.json` and `docs/DECISIONS.md` |
| First registration commit | `1f79ab503` | SHA-256 `ca81913e...`, superseded by amendment 1 |
| Scorer | `pipeline/montana_score.py` | Commands: `forecast`, `score`, `check`. Unchanged since `1f79ab503` |
| Shared unlock | `pipeline/scoring_unlock.py` | Unchanged |
| Dry-run harness | `pipeline/montana_dry_run.py` | Guard G-F |
| G-F dry run | `validation/accuracy/e201/dry_run.json` (synthetic inputs in `validation/accuracy/e201/dry_run/`) | Ran on commit `d16c63cf25283d44d511c399a3026dcca4376233` and passed |
| Tests | `tests/python/test_montana_score.py`, `tests/python/test_montana_dry_run.py` | Synthetic data only |
| Lock record | `validation/accuracy/e201/forecast_lock.json` | Empty. The forecast is locked at the product freeze (phase 2) |

## What to check

### 1. The registration

- `git diff 1f79ab503 -- validation/registrations/e201_registration.json` should change only `status` and `guards.G-F`. Amendment 1 is allowed to change nothing else.
- The recorded SHA-256 should match the file: `shasum -a 256 validation/registrations/e201_registration.json`.
- Lint only this one file: `uv run --frozen python tools/prereg_lint.py validation/registrations/e201_registration.json`. It should print DRAFT. `lint_record` on the file should return no problems, even though its scope is still "draft". This is checked in `tests/python/test_montana_score.py`.
- **Always pass the path.** Without one, `prereg_lint.py` reads every registration in the checkout, including files under sealed folders.
- The measures should be fixed before any outcome exists. Check M1 (PASS, FAIL and INSUFFICIENT EVIDENCE, with U = W90 + A90), M2 (a separate verdict), the window 2027 to 2031, the scorable date 2032-06-01, the data source and the not-posted rule.

### 2. The scorer matches the registration

In `pipeline/montana_score.py`:

- `score()` calls `require_scoring_unlock` before any other check, read or fetch.
- The binding checks run next: the registration's SHA-256 equals the recorded one, and the lock binds both the registration and the forecast file. Then the date check, then the scored-once check.
- Fetching goes only through `pipeline.source_access` and `pipeline.http`, with the release archive off. Only the row with FIPS 30 is parsed.
- `m1()` and `m2()` should apply exactly the registered bars:
  - comparisons are inclusive at P10 and P90;
  - "above the no-law median" is strict;
  - U = W90 + A90;
  - INSUFFICIENT EVIDENCE when the SB 323 lever's added-homes median is zero;
  - M2 is never combined with M1.
- `build_forecast()` should read exactly the run-file paths in `forecast.quantities`. The pairing check should match `forecast.pairing_check`.
- `parse_state_row()` should match the BPS annual state layout. Confirm this from documentation only (see "Do not open").

### 3. The dry run is real

- Compare `dry_run.json` `code_sha256` with `git show d16c63cf:<path> | shasum -a 256` for each listed file.
- Check every step is `ok`. The three verdicts should be:

  | Case | Total | M1 | M2 |
  |---|---|---|---|
  | pass | 5,100 | PASS | PASS |
  | fail | 4,500 | FAIL | PASS |
  | insufficient | 6,115 | INSUFFICIENT EVIDENCE | FAIL |

  The insufficient case falls between W90 = 6,100 and U = 6,120.
- Optional rerun, which takes about 3 minutes and needs no network:
  1. Make a clean, separate checkout of `d16c63cf`.
  2. Run `uv run --frozen python -m pipeline.montana_dry_run dry-run`.

  Do not run it in a working branch, because it rewrites the record files.
- The dry run used a placeholder review record and a placeholder D-000 unlock, but only inside its throwaway clones. Neither exists in the repository, and neither stands in for this review.

### 4. Findings for the reviewer to rule on

These came up while writing G-F:

- **The not-posted rule is not implemented.** The registration says the test ends INSUFFICIENT EVIDENCE (data not published) if all five files are not posted by 2033-06-01. The scorer defines `NOT_POSTED_BY` but never uses it. A missing file only refuses with "the score waits". The fix is a scorer change, which would need a new dry run.
- **Phase 2 ordering.** The lock record binds the registration's SHA-256, and the scorer refuses a draft. So the amendment that lifts DRAFT must be committed before the phase 2 lock. If it comes after, the lock no longer binds the registration and `score` refuses. The registration's sentence that it "is not edited at phase 2" still holds, but only if this amendment comes first.
- **The test record bundle at phase 2.** `app/public/bundles/scorecard.json` cites the SHA-256 of both the registration and the lock record. The phase 2 lock commit must therefore run `node app/scripts/build-scorecard.ts`, or the Rules Gate number check (R14) refuses the commit. The dry run hit this refusal and the harness now does the rebuild.
- **The order of checks in `m1()`.** The "lever adds nothing" case is tested only after the FAIL checks. With a zero lever, a total below W10 is therefore FAIL, not INSUFFICIENT EVIDENCE. The reviewer should confirm that this reading matches the registration's (c).

## What "cleared for scoring" requires

The final verdict is given on the scoring commit. That commit does not exist yet: it is made at the product freeze, after the forecast is locked.

The scoring commit must:

1. be on `montana-score` tracking `origin/montana-score`, never `main` or `phase3/cross-validation` (registration `scoring.branches`, D-419);
2. hold the registration with DRAFT lifted, the scorer as reviewed, the locked `validation/accuracy/e201/forecast.json` and `forecast_lock.json` (whose fingerprint matches the forecast file), and the rebuilt bundle.

The review record goes at `validation/reviews/<scoring_commit>.json`. Print its shape with `uv run --frozen python -m pipeline.scoring_unlock review-fields <commit>`. It needs:

- `commit`: the 40-hex scoring commit;
- `reviewer`: who reviewed;
- `date`: YYYY-MM-DD;
- `findings`: a list, empty if there were none;
- `verdict`: exactly `cleared for scoring`.

The verdict can be given only when all of these hold:

- every check above holds on the scoring commit;
- every finding that needs a fix is fixed (any scorer change needs a new dry run and a G-F amendment);
- `uv run --frozen python -m pipeline.scoring_unlock check validation/accuracy/e201_scoring_unlock.json --experiment E-201 --allow validation/accuracy/e201/result.json --allow validation/accuracy/e201/result_ga_response.json` reports `valid` once the unlock is written.

If any of these does not hold, the record is not written, or its verdict is anything other than `cleared for scoring`. The unlock then refuses.

After the reviewed commit, only these may change: the review record, the unlock, the result files and rows appended to the AI-use log.
