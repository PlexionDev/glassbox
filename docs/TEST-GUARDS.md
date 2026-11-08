# Test guards G-A to G-G (D-338)

Paul, 2026-11-07: "Make sure we put in guards to not make the same mistake."

E-188, the freeze-4 confirmation test, failed (D-332), and production stays at freeze-3. An internal review (2026-11-07) traced the failure to one change and to five gaps in how we test. This page sets out seven guards that close those gaps. Each guard says what it prevents, what E-188 showed, and how the repository enforces it. Every registration from E-189 on must carry them. Older registrations are grandfathered: they are listed in `tools/rules/config.yaml` (`prereg_lint.grandfathered`), or they name an earlier experiment, or they were registered before 2026-11-07.

## How the guards are enforced

| Where | What it checks |
|---|---|
| `tools/prereg_lint.py`, run as Rules Gate check **R20** (`make rules-check`, the pre-commit hook and CI) | Every registration file (`validation/registrations/*.json`, `validation/*registration*.json`, `validation/*prereg*.json`) has a `guards` block covering G-A to G-G with the required fields and cross-checks. A file that fails blocks the commit. Drafts are reported, not linted. |
| `pipeline/scoring_unlock.py` (shared by every scorer from E-189 on) | Refuses to score unless the scored commit has a review record, the dry run is recorded, the branch tracks `phase3/cross-validation`, the tree is clean and the registration passes the lint (a draft is refused). |
| `pipeline/per_phase.py` (called by any gate evaluator) | Reports each gating metric pooled, by origin or period, and by cycle phase, raises the G-A flag, and lists any raised flag the result has not answered. |

The registration block has this shape (all fields required unless marked optional):

```json
"guards": {
  "G-A": {"per_phase": {"metrics": ["N2", "N11"], "unit": "origin", "units": [2005, 2006],
                        "phases": {"onset": [2005], "in_bust": [2006]}, "margins": {"N2": 0.048, "N11": 0.05}}},
  "G-B": {"arms": [{"id": "incumbent", "changes": []}, {"id": "ranges", "changes": ["C1"]}],
          "change_gates": {"C9": "its own gate (optional; for a change with no single-change arm)"}},
  "G-C": {"primary_arm": "ranges", "fallback_arm": "incumbent"},
  "G-D": {"coefficients": [{"name": "k", "source": "estimated_capped", "cap": 0.5,
                            "horizons": ["1-5"], "tested_horizons": ["1-5"]}],
          "none_reason": "only when the list is empty"},
  "G-E": {"component_audit": [{"component": "C1", "phase": "onset", "readings": {"N2": 0.0, "N11": -0.01}}]},
  "G-F": {"dry_run_commit": "<40-hex commit>", "dataset": "<the dummy data>",
          "steps": ["commit", "push", "gitleaks", "branch_tracking", "unlock"]},
  "G-G": {"review_record": "validation/reviews/<commit>.json", "required": true}
}
```

`tests/fixtures/prereg_lint/valid_registration.json` is a complete example; `tests/python/test_prereg_lint.py` removes each guard and each required field in turn and checks that the lint fails.

## G-A. Per-phase readings

**Rule.** Every gating metric is also reported per origin (or period) and per cycle phase. A pooled pass in which any single origin or phase fails beyond its margin raises a flag, and the result must answer that flag in writing.

**What it prevents.** A pooled average that hides a failure concentrated in one part of the cycle.

**E-188 evidence.** The momentum change already did worse than freeze-3 at development origin 2005, the one origin where a boom ran into the bust. At origins 2006 to 2008, deep in the bust, it helped a great deal, so the pooled bust reading looked like a large gain. The phase label was set by the years inside each window, not by where the origin sat in the cycle, and nothing showed results origin by origin. Both confirmation bust origins were onsets, and the check failed there.

**Enforced by.** R20 requires `per_phase` with the metrics, the unit, every origin or period, a phase for each one (exactly one), and a margin for each metric. `pipeline/per_phase.py` computes the readings and the flag; `unaddressed_flags()` lists raised flags with no response under `guards.G-A.<metric>.response` in the result. A result committed unedited (E-189 on) is answered in a file beside it, `<result>_ga_response.json` with the same keys (`validation/accuracy/e189_ga_response.json`, D-345), passed to `unaddressed_flags()` in place of the result.

## G-B. No bundling

**Rule.** Each independent change is its own arm, or has its own gate. What is adopted is the set of changes that pass both on their own and together.

**What it prevents.** One risky change sinking several sound ones because they pass or fail as a single package.

**E-188 evidence.** Five changes were scored as one champion. The momentum change alone caused every failed check; the review found that removing it cleared them all, and that the new ranges lifted state 80% coverage from 64% to 84%. Because the ranges had no gate of their own, they could not be adopted.

**Enforced by.** R20 requires an `arms` list; every change named in any arm must have a single-change arm or an entry in `change_gates`.

## G-C. Pre-declared fallback

**Rule.** The arm production uses if the primary fails is named before scoring.

**What it prevents.** Choosing a fallback after seeing the result, which turns a confirmation test into a search.

**E-188 evidence.** No arm without momentum was declared in advance. After the failure, picking that ablation would have been a choice made on the confirmation data, so production had to stay at freeze-3.

**Enforced by.** R20 requires `primary_arm` and `fallback_arm`, both arms declared under G-B, and different from each other.

## G-D. No hand-fixed strengths

**Rule.** Every coefficient is either estimated with a cap, or is a declared reasoned value with a sensitivity reading. No coefficient is applied at a horizon where it was not estimated or tested.

**What it prevents.** A strength set by rule of thumb, and the same strength carried further than any test supports.

**E-188 evidence.** Momentum strength was fixed at k = 2 with no estimate behind it, and set to 2.5 for years 2 to 6, a horizon it was never tested on. Years 2 to 6 is where the overall score gain stopped being significant and the bust check failed worst.

**Enforced by.** R20 requires a `coefficients` list (or, when empty, a `none_reason`). Each coefficient's `source` is `estimated_capped` (with a numeric `cap`) or `reasoned_with_sensitivity` (with `value`, `reason` and a `sensitivity` reading), and its `horizons` must all appear in its `tested_horizons`.

## G-E. Audit what passes

**Rule.** Before scoring, list every component with its per-phase development reading on every gating metric, including components that look fine.

**What it prevents.** Review effort going only to failing checks while a passing component carries the real risk.

**E-188 evidence.** Every amendment chased a check that was failing in development. Momentum failed nothing in the pooled development reading, so nobody challenged its strength, including the reviewers who proposed it.

**Enforced by.** R20 requires a `component_audit` table with a row for every change of G-B in every phase of G-A, each with a numeric reading for every G-A metric.

## G-F. Dry run

**Rule.** The full scoring path (commit, push, gitleaks, branch tracking, unlock) runs end to end on a dummy dataset before the real run, and the registration records the dry-run commit.

**What it prevents.** A real scoring run stopped halfway by plumbing, with the pressure to recover that follows.

**E-188 evidence.** The scoring path was never dry-run. The first start stopped when gitleaks misread SHA-256 manifests as keys (D-333); the second stopped at the push because the branch tracked `main` instead of `phase3/cross-validation` (D-335). Nothing was computed either time, but each needed a recovery decision.

**Enforced by.** R20 requires `dry_run_commit` (a commit that exists in this repository), the dummy `dataset`, and all five `steps`. `pipeline/scoring_unlock.py` refuses unless the unlock names the same dry-run commit as the registration.

## G-G. Reviewed commit only

**Rule.** The scoring unlock names a commit that has a review record at `validation/reviews/<commit>.json` holding the reviewer, the date, the findings and the verdict "cleared for scoring". The coordinator writes that record after an independent review.

**What it prevents.** Scoring code that nobody reviewed.

**E-188 evidence.** The last review covered an earlier commit. A later commit added a sixth bound field and other changes, was merged and was scored with no record of a review. It did not cause the failure, but it should never have been possible.

**Enforced by.** R20 requires `review_record` set to `validation/reviews/<commit>.json` and `required: true`. `pipeline/scoring_unlock.py` refuses unless that record exists for the scoring commit, is complete, and says "cleared for scoring", and unless every change after the reviewed commit is only the review record, the unlock, or a path the scorer names (its start marker, say).

Review record shape (`python -m pipeline.scoring_unlock review-fields <commit>` prints it):

```json
{"commit": "<40-hex>", "reviewer": "<name>", "date": "YYYY-MM-DD", "findings": [], "verdict": "cleared for scoring"}
```

## Interface for scorers (E-189 on)

```python
from pipeline.scoring_unlock import require_scoring_unlock, ScoringRefused

info = require_scoring_unlock(
    "validation/accuracy/e189_scoring_unlock.json",   # the scorer's unlock file
    experiment="E-189",
    allowed_after=("validation/accuracy/e189_scoring_started.json",),  # paths the scorer may add after the reviewed commit
)
# raises ScoringRefused (a PermissionError) listing every reason; record `info` in the result
```

The unlock file holds `experiment`, `decision` (D-nnn), `scoring_commit` (the reviewed commit), `dry_run_commit`, `registration` (its path) and `registration_sha256`. The helper checks, in one pass, and reports every failure:

1. the unlock is complete and names the experiment the scorer scores;
2. the registration matches its SHA-256, registers that experiment, is not a draft, and passes the G-A to G-G lint;
3. the review record of `scoring_commit` exists and is cleared (G-G);
4. `dry_run_commit` is a commit here and equals the registration's G-F `dry_run_commit`;
5. the current branch tracks `phase3/cross-validation`;
6. the tree is clean (no modified, staged or untracked file; git-ignored outputs excepted);
7. HEAD is `scoring_commit`, or descends from it with only the review record, the unlock and `allowed_after` changed.

The helper writes nothing, commits nothing and pushes nothing. The CLI gives the same answer: `uv run --frozen python -m pipeline.scoring_unlock check <unlock> --experiment E-189 [--allow <path>]`.

Gate evaluators call the per-phase helper:

```python
from pipeline.per_phase import per_phase_report, phase_of, unaddressed_flags

phases = phase_of(registration["guards"]["G-A"]["per_phase"]["phases"])
rep = per_phase_report(rows, metric="N2", margin=0.048, phases=phases)  # rows: [{"unit": 2005, "d": 0.04}, ...]
rep["flag"]["raised"]          # True: a pooled pass with a failing origin or phase
unaddressed_flags([rep], result)  # metrics whose raised flag has no response in result["guards"]["G-A"]
```

Nothing already scored was retrofitted: E-188 and earlier keep their own readers.
