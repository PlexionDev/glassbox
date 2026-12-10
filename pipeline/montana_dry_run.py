"""E-201 guard G-F: the dry run of the Montana scoring path on synthetic data (D-4xx (Montana lane); docs/TEST-GUARDS.md).

Registration: validation/registrations/e201_registration.json (guards.G-F). Where this file and the registration differ,
the registration governs. The scorer itself (pipeline/montana_score.py) is not changed by the dry run.

What:   dry-run     clones HEAD three times into throwaway folders, each sparse (the sealed paths are never checked out)
                    with its own bare remote and the branch montana-score tracking origin/montana-score (the
                    registration's scoring.branches). In each clone the whole scoring path runs on synthetic inputs:
                    check; score refused with no unlock; a dry-run copy of the registration (G-F filled, not a draft);
                    forecast on two synthetic run files and a local freeze tag; the test record bundle rebuilt;
                    commit through the hooks (Rules Gate with gitleaks, the R20 lint, R11) and push; score refused before the unlock exists; a placeholder
                    review record and the unlock committed and pushed; the shared unlock valid, and refused on an
                    untracked file; the real score refused before 2032-06-01; then stub-score; the result committed and
                    pushed; a second score refused. The three clones end PASS, FAIL and INSUFFICIENT EVIDENCE on three
                    synthetic outcomes. Writes validation/accuracy/e201/dry_run.json and the synthetic inputs file.
        stub-score  dry run only (refused outside a dry-run clone): montana_score.score() with the date set to
                    2032-06-01 and the five annual state files served from memory, synthetic, in the Building Permits
                    Survey layout: every row but the synthetic Montana row carries poison (a parse of it would raise).
                    The source check is recorded, not called, so no network is touched.
Why:    Guard G-F: the full scoring path runs end to end on dummy data before the real run, and the registration
        records the dry-run commit (E-188: a scoring path never run end to end stopped twice at plumbing).
Never:  reads a Montana outcome, a sealed path or an as-of data folder. No value here comes from any real file.
Usage:  uv run --frozen python -m pipeline.montana_dry_run dry-run [--keep]
        uv run --frozen python -m pipeline.montana_dry_run stub-score --case NAME   (inside a dry-run clone only)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from pipeline import montana_score as M

ROOT = Path(__file__).resolve().parent.parent
DRY_RUN = "validation/accuracy/e201/dry_run.json"
SYNTHETIC = "validation/accuracy/e201/dry_run/synthetic_inputs.json"
DRY_BRANCH = "montana-score"
PREFIX = "e201-dry-run-"
COPY_STATUS = "DRY RUN COPY in a throwaway clone (never in the repository): G-F filled for the dry run only"
FREEZE_TAG = "e201-dry-run-freeze"  # a local tag in the throwaway clone only; never pushed
RUN_DIR = "outputs/e201/dry_run"  # git-ignored
SCORECARD, SCORECARD_BUILD = "app/public/bundles/scorecard.json", "app/scripts/build-scorecard.ts"  # cites the registration and lock
# never checked out in the clone (sparse); none is read, listed or hashed
SPARSE = ("/*", "!/validation/retrocasts/", "!/validation/locked_test_set.json", "!/validation/sealed_county_years.json",
          "!/validation/fresh_adu/", "!/data/asof/", "!/data/raw_asof/", "!/data/partc_parcels/")
CODE = ("pipeline/montana_score.py", "pipeline/montana_dry_run.py", "pipeline/scoring_unlock.py", "tools/prereg_lint.py")
COAUTHOR = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"

# Synthetic outcome per case: the Montana row's 1-unit units each year (2-unit 4, 3 and 4: 3, 5 or more: 10 every year,
# so a year's total is units_1 + 17). The synthetic forecast below has the with-SB 323 range 4,800 to 6,100, the
# no-law median 5,000, the ADU arm's added-homes P90 20 (so U = 6,120) and the published no-law range 4,500 to 6,000.
CASES = {
    "pass": {"units_1": 1003, "total": 5100, "M1": "PASS", "M2": "PASS",
             "why": "inside the with-law range and above the no-law median"},
    "fail": {"units_1": 883, "total": 4500, "M1": "FAIL", "M2": "PASS",
             "why": "below the with-law range; inside the published no-law range (inclusive at P10)"},
    "insufficient": {"units_1": 1206, "total": 6115, "M1": "INSUFFICIENT EVIDENCE", "M2": "FAIL",
                     "why": "above the with-law range but within U = W90 + A90; above the published no-law range"},
}
OTHER = 17  # units a year outside the 1-unit class in the synthetic Montana row


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _git(root: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)


# -------------------------------------------------------------------------------------------------- synthetic inputs

def synthetic_run(duplex: bool) -> dict:
    """A SYNTHETIC run file shaped like cli/run.ts output for state 30 (the fields montana_score reads). Not a
    measurement: every number is made up so the bars fall where the cases need them."""
    by = [{"p10": 900, "p50": 1000, "p90": 1200}] * 5
    flags = [["state", "30"]] + ([["set", ["middle_max_units=2"]]] if duplex else [])

    def arm(add: int) -> dict:
        return {"with_reform_by_year": [{"p10": 900 + add, "p50": 1000 + add, "p90": 1200 + add}] * 5,
                "with_reform_five_year_from_years": {"p10": 4600 + 5 * add, "p50": 5000 + 5 * add, "p90": 5900 + 5 * add}}
    mm = 40 if duplex else 60
    return {
        "SYNTHETIC": "dry-run run file; no value comes from any real file",
        "run_id": "synthetic-duplex" if duplex else "synthetic-production", "state_fips": "30",
        "forecast_years": list(M.YEARS),
        "reproduce": {"command": "node cli/run.ts --state 30" + (" --set middle_max_units=2" if duplex else ""),
                      "model_code_sha256": "SYNTHETIC", "panel_flags": json.dumps(flags)},
        "baseline": {"five_year_total": {"p10": 4500, "p50": 5000, "p90": 6000}},
        "scenarios": [
            {"scenario": "adu_benchmark", "increment_vs_baseline": {"five_year_total": {"p10": 5, "p50": 10, "p90": 20}, "by_year": []}},
            {"scenario": "missing_middle_benchmark",
             "increment_vs_baseline": {"five_year_total": {"p10": 0, "p50": 5 * mm, "p90": 10 * mm}, "by_year": []}}],
        "yearly_outputs": {"state": {"current_law": {"by_year": by, "five_year_from_years": {"p10": 4600, "p50": 5000, "p90": 5900}},
                                     "scenarios": {"adu_benchmark": arm(2), "missing_middle_benchmark": arm(mm)}}},
    }


def _row(state: str, year: int, units_1: int | None) -> str:
    """One annual state row (date, FIPS state, region, division, name, 12 imputed and 12 reported-only measures). A row
    with units_1 None is poison: its measures are not numbers, so a parse of it raises."""
    if units_1 is None:
        return f"{year}99,{state},9,9,POISON,{','.join(['POISON'] * 24)}"
    imp = [units_1, units_1, 1, 2, 4, 1, 1, 3, 1, 1, 10, 1]
    return f"{year}99,{state},4,8,SYNTHETIC MONTANA,{','.join(map(str, imp + imp))}"


def state_file(year: int, units_1: int) -> bytes:
    """A SYNTHETIC annual state file: header lines, poison rows for other states around the synthetic Montana row."""
    rows = ["Survey,FIPS,Region,Division,State,1-unit,,,2-units,,,3-4 units,,,5+ units", "Date,State,,,Name,Bldgs,Units,Value"]
    rows += [_row(s, year, None) for s in ("01", "16", "29")] + [_row("30", year, units_1)] + [_row(s, year, None) for s in ("31", "56")]
    return ("\n".join(rows) + "\n").encode("latin-1")


def synthetic() -> dict:
    return {"what": "SYNTHETIC inputs for the E-201 dry run (G-F); no value comes from any real file",
            "production_run": synthetic_run(False), "duplex_run": synthetic_run(True),
            "cases": {k: {"montana_row_units_1_each_year": v["units_1"], "other_units_each_year": OTHER,
                          "five_year_total": v["total"], "expected_M1": v["M1"], "expected_M2": v["M2"], "why": v["why"]}
                      for k, v in CASES.items()},
            "other_rows": "states 01, 16, 29, 31 and 56 carry POISON in every measure (a parse of them raises)"}


# ------------------------------------------------------------------------------------------------------- stub-score

def dry_clone_problem(root: Path) -> str | None:
    """None only inside a dry-run clone: origin is <tmp>/e201-dry-run-*/<case>/remote.git and the registration is the
    dry-run copy."""
    url = _git(root, "remote", "get-url", "origin").stdout.strip()
    p = Path(url).resolve() if url else None
    tmp = Path(tempfile.gettempdir()).resolve()
    if p is None or p.name != "remote.git" or not any(q.name.startswith(PREFIX) for q in p.parents) or tmp not in p.parents:
        return f"origin {url or 'none'} is not a dry run's bare repository"
    try:
        reg = json.loads((root / M.REGISTRATION).read_text())
    except (OSError, ValueError):
        return "no registration here"
    if reg.get("status") != COPY_STATUS:
        return "the registration here is not the dry-run copy"
    return None


def stub_score(root: Path, case: str) -> dict:
    """Dry run only: the real score() with the date at 2032-06-01 and synthetic files served from memory."""
    if why := dry_clone_problem(root):
        raise SystemExit(f"e201 stub-score refused: runs only inside a dry-run clone ({why})")
    from pipeline import source_access
    checked: list[str] = []
    source_access.check = lambda url: checked.append(url) or "dry run: recorded, not called (no network)"
    fetched: list[str] = []

    def fetch(url: str) -> bytes:
        fetched.append(url)
        return state_file(int(url[-9:-5]), CASES[case]["units_1"])
    res = M.score(root, today=M.SCORABLE_FROM, fetch=fetch)
    return {"result": res["readings"]["result"], "M2": res["readings"]["M2_state_baseline"]["result"],
            "actual": res["readings"]["actual"], "fetched": fetched, "checked": checked}


# --------------------------------------------------------------------------------------------------------- dry-run

def _one(root: Path, head: str, tmp: Path, case: str, reg_text: str) -> list[dict]:
    steps: list[dict] = []
    base, clone = tmp / case, tmp / case / "clone"
    bare = base / "remote.git"
    env = {**os.environ, "GLASSBOX_ARCHIVE": "0"}
    if email := _git(root, "config", "user.email").stdout.strip():  # the operator's identity, as in the repository
        env |= {"GIT_AUTHOR_EMAIL": email, "GIT_COMMITTER_EMAIL": email}

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": bool(ok), **({"detail": detail[-400:]} if detail else {})})
        if not ok:
            raise SystemExit(f"e201 dry-run ({case}): step failed: {name}\n{detail[-3000:]}")

    def run(mod: str, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["uv", "run", "--frozen", "python", "-m", mod, *args], cwd=clone, capture_output=True, text=True, env=env)

    def clean() -> bool:
        return not _git(clone, "status", "--porcelain").stdout.strip()

    def log_row(what: str) -> None:
        with (clone / "docs/AI-USE-LOG.md").open("a") as f:
            f.write(f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-201 dry run, throwaway clone only: {what} | dry run |\n")

    def commit(files: list[str], msg: str) -> subprocess.CompletedProcess:
        _git(clone, "add", "--", *files)
        return subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m",
                              f"{msg}\n\n{COAUTHOR}\n"], capture_output=True, text=True, env=env)

    def push() -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(clone), "push", "-q"], capture_output=True, text=True, env=env)

    base.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "clone", "-q", "--no-checkout", str(root), str(clone)], check=True, capture_output=True)
    _git(clone, "sparse-checkout", "set", "--no-cone", *SPARSE)
    _git(clone, "checkout", "-q", "-B", DRY_BRANCH, head)
    if (root / ".venv").exists():
        os.symlink((root / ".venv").resolve(), clone / ".venv")
        with (clone / ".git/info/exclude").open("a") as f:  # a linked .venv is a symlink, which ".venv/" misses
            f.write(".venv\n")
    _git(clone, "remote", "set-url", "origin", str(bare))
    _git(clone, "config", "core.hooksPath", ".githooks")
    ok = all(_git(clone, *a).returncode == 0 for a in (("push", "-q", "origin", f"{head}:refs/heads/{DRY_BRANCH}"), ("fetch", "-q", "origin"),
                                                       ("branch", "-q", f"--set-upstream-to=origin/{DRY_BRANCH}", DRY_BRANCH)))
    sealed_absent = not any((clone / s.lstrip("!/").rstrip("/")).exists() for s in SPARSE[1:])
    step("sparse clone of the dry-run commit without the sealed paths; bare remote; montana-score tracks origin/montana-score",
         ok and sealed_absent and clean() and _git(clone, "rev-parse", "HEAD").stdout.strip() == head)

    c = run("pipeline.montana_score", "check")
    step("check: the plan and the scorable date; the lock waits for the product freeze; nothing written",
         c.returncode == 0 and "scorable from 2032-06-01" in c.stdout and "not locked yet" in c.stdout and clean(), c.stdout + c.stderr)

    s = run("pipeline.montana_score", "score")
    step("score refused with no unlock and a draft registration; nothing read, nothing written",
         s.returncode == 1 and "does not exist" in s.stdout and not (clone / M.RESULT).exists() and clean(), s.stdout + s.stderr)

    # the dry-run copy of the registration: G-F filled with the dry-run commit, not a draft (the real file is not edited)
    reg = json.loads(reg_text)
    reg["status"] = COPY_STATUS
    reg["guards"]["G-F"]["dry_run_commit"] = head
    (clone / M.REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
    (clone / M.REGISTRATION_SHA).write_text(f"{sha_bytes((clone / M.REGISTRATION).read_bytes())}  {M.REGISTRATION}\n")
    (clone / RUN_DIR).mkdir(parents=True)
    (clone / RUN_DIR / "production_run_30.json").write_text(json.dumps(synthetic_run(False), indent=1) + "\n")
    (clone / RUN_DIR / "duplex_run_30.json").write_text(json.dumps(synthetic_run(True), indent=1) + "\n")
    _git(clone, "tag", FREEZE_TAG, head)
    f = run("pipeline.montana_score", "forecast", "--production", f"{RUN_DIR}/production_run_30.json",
            "--duplex", f"{RUN_DIR}/duplex_run_30.json", "--freeze-tag", FREEZE_TAG)
    lock = json.loads((clone / M.LOCK).read_text()) if (clone / M.LOCK).is_file() else {}
    fsha = sha_bytes((clone / M.FORECAST).read_bytes()) if (clone / M.FORECAST).is_file() else ""
    step("forecast on the two synthetic run files: the forecast file and the lock record, binding the copy's SHA-256",
         f.returncode == 0 and fsha and f.stdout.startswith(fsha) and lock.get("forecast_sha256") == fsha
         and lock.get("registration_sha256") == M.recorded_registration_sha(clone) and lock.get("freeze", {}).get("commit") == head,
         f.stdout + f.stderr)

    b = subprocess.run(["node", SCORECARD_BUILD], cwd=clone, capture_output=True, text=True, env=env)
    rebuilt = [x for x in _git(clone, "diff", "--name-only").stdout.split() if x not in (M.REGISTRATION, M.REGISTRATION_SHA, M.LOCK)]
    step("the test record bundle rebuilt on the copy and the lock record (the R14 number check binds their SHA-256)",
         b.returncode == 0 and rebuilt == [SCORECARD], b.stdout + b.stderr + " changed=" + ",".join(rebuilt))

    log_row("registration copy, synthetic forecast and lock")
    c = commit([M.REGISTRATION, M.REGISTRATION_SHA, M.FORECAST, M.LOCK, SCORECARD, "docs/AI-USE-LOG.md"],
               "E-201 dry run: registration copy, synthetic forecast and lock record")
    out = c.stdout + c.stderr
    step("commit through the hooks: Rules Gate with gitleaks (R1), the R20 lint of the non-draft copy, R11",
         c.returncode == 0 and "R20" in out and "No secrets" in out and clean(), out)
    p = push()
    scoring = _git(clone, "rev-parse", "HEAD").stdout.strip()
    step("push to the bare remote through the pre-push hook; the scoring commit is on origin/montana-score",
         p.returncode == 0 and _git(clone, "rev-parse", f"origin/{DRY_BRANCH}").stdout.strip() == scoring, p.stdout + p.stderr)

    s = run("pipeline.montana_score", "score")
    step("score refused before the unlock and review record exist; nothing read",
         s.returncode == 1 and "e201_scoring_unlock.json does not exist" in s.stdout and not (clone / M.RESULT).exists(), s.stdout + s.stderr)

    review = {"commit": scoring, "reviewer": "dry-run placeholder (synthetic; not a G-G review)", "date": dt.date.today().isoformat(),
              "findings": ["placeholder written by the dry run in a throwaway clone; never in the repository"], "verdict": "cleared for scoring"}
    rp = f"validation/reviews/{scoring}.json"
    (clone / rp).write_text(json.dumps(review, indent=1) + "\n")
    unlock = {"experiment": M.EXPERIMENT, "decision": "D-000", "note": "dry-run placeholder (D-000): throwaway clone only",
              "scoring_commit": scoring, "dry_run_commit": head, "registration": M.REGISTRATION,
              "registration_sha256": M.recorded_registration_sha(clone)}
    (clone / M.UNLOCK).write_text(json.dumps(unlock, indent=1) + "\n")
    log_row("placeholder review record and scoring unlock")
    c = commit([rp, M.UNLOCK, "docs/AI-USE-LOG.md"], "E-201 dry run: placeholder review record and scoring unlock")
    p = push()
    step("placeholder review record and the unlock commit through the hooks and push",
         c.returncode == 0 and p.returncode == 0 and clean(), c.stdout + c.stderr + p.stdout + p.stderr)

    u = run("pipeline.scoring_unlock", "check", M.UNLOCK, "--experiment", M.EXPERIMENT, *[x for a in M.ALLOWED_AFTER for x in ("--allow", a)])
    step("the shared unlock is valid: not a draft, R20 lint, review record, G-F commit, montana-score tracking origin/montana-score, clean tree",
         u.returncode == 0 and u.stdout.strip() == "valid", u.stdout + u.stderr)
    (clone / "e201_dry_run_fault.txt").write_text("fault\n")
    u = run("pipeline.scoring_unlock", "check", M.UNLOCK, "--experiment", M.EXPERIMENT)
    (clone / "e201_dry_run_fault.txt").unlink()
    step("the unlock refuses an untracked file (tree not clean)", u.returncode == 1 and "tree is not clean" in u.stdout and clean(), u.stdout)

    s = run("pipeline.montana_score", "score")
    step("the real score passes the unlock and the bindings, then refuses before 2032-06-01; nothing fetched or written",
         s.returncode == 1 and "not scorable before 2032-06-01" in s.stdout and "scoring refused" not in s.stdout
         and not (clone / M.RESULT).exists() and clean(), s.stdout + s.stderr)

    z = run("pipeline.montana_dry_run", "stub-score", "--case", case)
    try:
        got = json.loads(z.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        got = {}
    want = CASES[case]
    urls = [M.BPS_STATE.format(year=y) for y in M.YEARS]
    step(f"stub-score: the unlock, the bindings, the five synthetic files from memory (poison rows never parsed), the bars: "
         f"M1 {want['M1']}, M2 {want['M2']}",
         z.returncode == 0 and got.get("result") == want["M1"] and got.get("M2") == want["M2"] and got.get("actual") == want["total"]
         and got.get("fetched") == urls == got.get("checked") and (clone / M.RESULT).is_file(), z.stdout[-600:] + z.stderr[-1500:])
    res = json.loads((clone / M.RESULT).read_text())

    log_row(f"synthetic result ({want['M1']})")
    c = commit([M.RESULT, "docs/AI-USE-LOG.md"], f"E-201 dry run: synthetic result, {want['M1']}")
    p = push()
    heads = sorted(ln.split("refs/heads/")[-1] for ln in _git(clone, "ls-remote", "--heads", "origin").stdout.splitlines())
    step("the result commits through the hooks and pushes; origin has montana-score only (no main, no phase3/cross-validation)",
         c.returncode == 0 and p.returncode == 0 and heads == [DRY_BRANCH] and clean()
         and _git(clone, "rev-parse", "HEAD").stdout.strip() == _git(clone, "rev-parse", f"origin/{DRY_BRANCH}").stdout.strip(),
         c.stdout + c.stderr + p.stdout + p.stderr + " heads=" + ",".join(heads))

    z2 = run("pipeline.montana_dry_run", "stub-score", "--case", case)
    step("a second score is refused (scored once, never rerun)", z2.returncode != 0 and "scored once" in z2.stdout + z2.stderr,
         (z2.stdout + z2.stderr)[-400:])
    steps.append({"readings": {"result": res["readings"]["result"], "M2": res["readings"]["M2_state_baseline"]["result"],
                               "actual": res["readings"]["actual"], "upper_bound": res["readings"]["M1_primary"]["upper_bound"],
                               "why": res["readings"]["M1_primary"]["why"]},
                  "unlock_bound": {k: res["unlock"][k] == v for k, v in (("dry_run_commit", head), ("scoring_commit", scoring))}})
    return steps


def dry_run(root: Path, keep: bool = False) -> dict:
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise SystemExit("e201 dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    reg_text = _git(root, "show", f"{head}:{M.REGISTRATION}").stdout
    tmp = Path(tempfile.mkdtemp(prefix=PREFIX))
    try:
        cases = {k: _one(root, head, tmp, k, reg_text) for k in CASES}
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)
    syn = (json.dumps(synthetic(), indent=1) + "\n").encode()
    return {
        "experiment": M.EXPERIMENT, "decision": "D-4xx (Montana lane)", "result": "pass", "commit": head,
        "ran_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "what": "pipeline/montana_dry_run.py dry-run (guard G-F): the E-201 scoring path end to end in three sparse throwaway "
                "clones of this commit, each with its own bare remote and montana-score tracking origin/montana-score: "
                "check, forecast, commit and push through the hooks (gitleaks, R20, R11), the shared unlock, the date "
                "refusal, the score on synthetic annual state files, the result committed and pushed, a second score refused",
        "registration_sha256_at_commit": sha_bytes(reg_text.encode()),
        "synthetic_inputs": SYNTHETIC, "synthetic_sha256": sha_bytes(syn),
        "code_sha256": {rel: sha_bytes(_git(root, "show", f"{head}:{rel}").stdout.encode()) for rel in CODE},
        "verdicts": {k: {"expected": {"M1": CASES[k]["M1"], "M2": CASES[k]["M2"]}, "got": v[-1]["readings"]} for k, v in cases.items()},
        "outcomes_read": "synthetic only: five in-memory annual state files per case, every row but the synthetic Montana "
                         "row poisoned; no network (the source check recorded, not called); no Montana figure exists here",
        "sealed_material_read": "none: the sealed paths were never checked out in the clones; nothing was listed, hashed or searched",
        "not_done_here": "G-G: the independent review record of the scoring commit (docs/E201-GG-REVIEWER-BRIEF.md)",
        "cases": cases,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pipeline.montana_dry_run", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dry-run")
    d.add_argument("--keep", action="store_true")
    s = sub.add_parser("stub-score")
    s.add_argument("--case", required=True, choices=sorted(CASES))
    a = ap.parse_args(argv)
    if a.cmd == "stub-score":
        try:
            out = stub_score(ROOT, a.case)
        except PermissionError as e:
            print(e)
            return 1
        print(json.dumps(out))
        return 0
    rec = dry_run(ROOT, a.keep)
    (ROOT / SYNTHETIC).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / SYNTHETIC).write_text(json.dumps(synthetic(), indent=1) + "\n")
    (ROOT / DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
    print(DRY_RUN, rec["result"], rec["commit"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
