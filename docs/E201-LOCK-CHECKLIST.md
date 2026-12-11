# E-201 (Montana forward test): lock checklist for the product freeze

Internal working note for whoever runs the one-time lock. It is not a submission document. The registration (validation/registrations/e201_registration.json: forecast.commands, forecast.lock_rules, forecast.latest_lock_date) is binding; where this list and the registration differ, the registration wins.

The lock is made once, at the freeze tag, on or before 2026-12-31. `lock` refuses after that date, and a refused or missed lock cannot be redone later. **Lock by 2026-12-30, local time.** The scorer checks the lock commit's date in UTC: a lock committed on the evening of 2026-12-31 in the US is dated 2027-01-01 UTC and would be refused at scoring for good.

1. The independent reviewer's re-check of the pre-lock fixes is recorded before the freeze tag.
2. The freeze tag exists, HEAD is the tag's commit and the tree is clean (`git status --porcelain` prints nothing).
3. Run the two `cli/run.ts` commands from forecast.commands (production and duplex) with `GLASSBOX_ARCHIVE=0`.
4. **Run file size (R4).** Before the lock command, check the size of both run files: `ls -l outputs/e201/production/run_30.json outputs/e201/duplex/run_30.json`. The lock commits copies of both under validation/accuracy/e201/runs/, and the Rules Gate R4 refuses any committed file over 5,000,000 bytes (tools/rules/config.yaml max_file_bytes). If either file is over the limit, stop before `lock` and report to the coordinator: the lock must not be run until the way the run copies are stored is decided and the registration is amended for it. Do not raise the limit or skip the hook (D-496). **Expect this to trigger:** in the pairing rehearsal on New Hampshire (real `cli/run.ts` output at the current code, D-498), each run file was about 6.6 MB, already over the limit, so the storage of the run copies has to be settled (and the scorer, G-F and the registration changed for it) before the freeze tag, not at it.
5. **The pinned code is the dry-run code.** `lock` itself refuses unless the eight pinned scoring files (registration forecast.lock_rules) have, at the freeze tag, the SHA-256 values in the G-F dry-run record (validation/accuracy/e201/dry_run.json), and that record's commit is the registration's G-F dry_run_commit. As a second, independent check, run

   `git diff --quiet <G-F dry_run_commit> <freeze commit> -- pipeline/montana_score.py pipeline/montana_dry_run.py pipeline/scoring_unlock.py tools/prereg_lint.py pipeline/http.py pipeline/source_access.py pipeline/release_archive.py pipeline/bandwidth.py; echo $?`

   It must print 0. Write the command and its result into the lock commit message and the pre-registration email. If it prints 1, stop: rerun G-F and amend the registration before cutting a new freeze tag.
6. Run the one lock command (forecast.commands step 3) with `--freeze-tag <tag>`. It writes the forecast, the run copies, the data manifest and the lock record, rebuilds the test record bundle and stages them together.
   **If the lock command fails after writing files** (for example the bundle rebuild or `git add` fails): nothing has reached history, so recover by hand. Run `git status`, delete the uncommitted lock files it shows (the forecast, the two run copies, the data manifest, and the lock record restored with `git checkout -- validation/accuracy/e201/forecast_lock.json`), restore the bundle with `git checkout -- app/public/bundles/scorecard.json`, confirm `git status --porcelain` prints nothing, fix the cause and run the lock command again. Never do this once the lock commit exists.
7. Commit through the hooks (no skipped checks), push, then create and push montana-score at the lock commit (scoring.branch_creation).
8. **Push the freeze tag**: `git push origin <freeze tag>`. The 2032 score needs the tag in its checkout; without it the score refuses for good. Record the tag name and its commit in the pre-registration email.
9. Run `uv run --frozen python -m pipeline.montana_score check` and confirm it reports no problems.

Never open any path on the guards' sealed list while doing this; the lint and the scorer refuse them.
