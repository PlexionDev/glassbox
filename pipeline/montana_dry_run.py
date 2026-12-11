"""E-201 guard G-F: the dry run of the Montana scoring path on synthetic data (D-491, D-492, D-494; docs/TEST-GUARDS.md).

Registration: validation/registrations/e201_registration.json (guards.G-F). Where this file and the registration differ,
the registration governs.

What:   dry-run     clones HEAD once per case into throwaway folders, each sparse (the sealed paths are never checked
                    out) with its own bare remote and the branch montana-score tracking origin/montana-score (the
                    registration's scoring.branches). In each clone the whole path runs as phase 2 and the score will:
                    check; score refused with no unlock; a dry-run copy of the registration (not a draft) committed
                    through the hooks and pushed, then tagged as the freeze (a local tag, never pushed); the lock
                    refused on an untracked file; `lock` on two synthetic run files (forecast, run copies, data manifest,
                    lock record, test record bundle rebuilt and staged); the lock commit through the hooks (gitleaks,
                    R20, R14, R11) and push; a second lock refused; score refused before the unlock exists; a placeholder
                    review record and unlock committed and pushed; the shared unlock valid, and refused on an untracked
                    file; the real score refused before 2032-06-01; then stub-score; the result committed and pushed; a
                    second score refused. Seven cases cover every verdict branch: PASS at W90, FAIL below W10, FAIL above
                    U, INSUFFICIENT EVIDENCE above the range within U, at W10 without direction, with a lever of zero,
                    and not posted (a 404: the score waits before 2033-06-01 and ends as not published from that date).
                    Writes validation/accuracy/e201/dry_run.json and the synthetic inputs file.
        stub-score  dry run only (refused outside a dry-run clone): montana_score.score() at a given date with the five
                    annual state files served from memory, synthetic, in the Building Permits Survey layout: every row
                    but the synthetic Montana row carries poison (a parse of it would raise); a not-posted year raises
                    HTTP 404. The source check is recorded, not called, so no network is touched.
Why:    Guard G-F: the full scoring path runs end to end on dummy data before the real run, and the registration
        records the dry-run commit (E-188: a scoring path never run end to end stopped twice at plumbing).
Never:  reads a Montana outcome, a sealed path or an as-of data folder. No value here comes from any real file.
Usage:  uv run --frozen python -m pipeline.montana_dry_run dry-run [--keep]
        uv run --frozen python -m pipeline.montana_dry_run stub-score --case NAME --today YYYY-MM-DD   (dry-run clone only)
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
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
# never checked out in the clone (sparse); none is read, listed or hashed
SPARSE = ("/*", "!/validation/retrocasts/", "!/validation/locked_test_set.json", "!/validation/sealed_county_years.json",
          "!/validation/fresh_adu/", "!/data/asof/", "!/data/raw_asof/", "!/data/partc_parcels/")
COAUTHOR = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"

# Synthetic outcome per case: the Montana row's 1-unit units each year (2-unit 4, 3 and 4: 3, 5 or more: 10 every year,
# so a year's total is units_1 + 17). The synthetic forecast has the with-SB 323 range W 4,800 to 6,100 (lever median
# 200; with a lever of zero, 4,600 to 5,900), the no-law median 5,000, the ADU arm's added-homes P90 20 (U = 6,120) and
# the published no-law range 4,500 to 6,000.
CASES = {
    "pass_at_w90": {"units_1": 1203, "total": 6100, "M1": "PASS", "M2": "FAIL",
                    "why": "at W90 exactly (inclusive) and above the no-law median; above the published no-law range"},
    "fail_below_w10": {"units_1": 883, "total": 4500, "M1": "FAIL", "M2": "PASS",
                       "why": "below W10; at the published no-law P10 exactly (inclusive)"},
    "fail_above_u": {"units_1": 1208, "total": 6125, "M1": "FAIL", "M2": "FAIL", "why": "above U = W90 + A90"},
    "insufficient_above_range": {"units_1": 1206, "total": 6115, "M1": "INSUFFICIENT EVIDENCE", "M2": "FAIL",
                                 "why": "above W90 but within U (the ADU law not modelled together)"},
    "insufficient_no_direction": {"units_1": 943, "total": 4800, "M1": "INSUFFICIENT EVIDENCE", "M2": "PASS",
                                  "why": "at W10 exactly (inclusive) but not above the no-law median"},
    "insufficient_zero_lever": {"units_1": 1003, "total": 5100, "M1": "INSUFFICIENT EVIDENCE", "M2": "PASS", "lever": 0,
                                "why": "inside the range, the lever's added-homes median is 0 (no direction to test)"},
    "not_posted": {"units_1": 1003, "total": None, "M1": M.NOT_POSTED, "M2": M.NO_VERDICT, "missing": [2031],
                   "why": "the 2031 file answers 404: the score waits before 2033-06-01, then ends as not published"},
}
OTHER = 17  # units a year outside the 1-unit class in the synthetic Montana row
LEVER = 40  # the synthetic missing-middle lever's yearly added homes (five-year median 200)


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _git(root: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)


# -------------------------------------------------------------------------------------------------- synthetic inputs

def synthetic_run(duplex: bool, *, lever: int = LEVER, code: str = "SYNTHETIC") -> dict:
    """A SYNTHETIC run file shaped like cli/run.ts output for state 30 (the fields montana_score reads). Not a
    measurement: every number is made up so the bars fall where the cases need them. `code` is the model code hash the
    lock compares with the one computed at the freeze tag."""
    by = [{"p10": 900, "p50": 1000, "p90": 1200}] * 5
    flags = [["state", "30"]] + ([["set", ["middle_max_units=2"]]] if duplex else [])

    def arm(add: int) -> dict:
        return {"with_reform_by_year": [{"p10": 900 + add, "p50": 1000 + add, "p90": 1200 + add}] * 5,
                "with_reform_five_year_from_years": {"p10": 4600 + 5 * add, "p50": 5000 + 5 * add, "p90": 5900 + 5 * add}}
    mm = lever if duplex else 60
    return {
        "SYNTHETIC": "dry-run run file; no value comes from any real file",
        "run_id": "synthetic-duplex" if duplex else "synthetic-production", "state_fips": "30",
        "forecast_years": list(M.YEARS),
        "reproduce": {"command": "node cli/run.ts --state 30" + (" --set middle_max_units=2" if duplex else ""),
                      "model_code_sha256": code, "panel_flags": json.dumps(flags)},
        "baseline": {"five_year_total": {"p10": 4500, "p50": 5000, "p90": 6000}},
        "scenarios": [
            {"scenario": "adu_benchmark", "increment_vs_baseline": {"five_year_total": {"p10": 5, "p50": 10, "p90": 20}, "by_year": []}},
            {"scenario": "missing_middle_benchmark",
             "increment_vs_baseline": {"five_year_total": {"p10": 0, "p50": 5 * mm, "p90": 10 * mm}, "by_year": []}}],
        "yearly_outputs": {"state": {"current_law": {"by_year": by, "five_year_from_years": {"p10": 4600, "p50": 5000, "p90": 5900}},
                                     "scenarios": {"adu_benchmark": arm(2), "missing_middle_benchmark": arm(mm)}}},
    }


HEADER = ["Survey,FIPS,Region,Division,State,1-unit,,,2-units,,,3-4 units,,,5+ units,,,1-unit rep,,,2-units rep,,,"
          "3-4 units rep,,,5+ units rep,,",
          "Date,State,Code,Code,Name," + ",".join(["Bldgs,Units,Value"] * 8)]


def _row(state: str, year: int, units_1: int | None) -> str:
    """One annual state row (survey year, FIPS state, region, division, name, 12 imputed and 12 reported-only
    measures). A row with units_1 None is poison: its measures are not numbers, so a parse of it raises."""
    if units_1 is None:
        return f"{year},{state},9,9,POISON,{','.join(['POISON'] * 24)}"
    imp = [units_1, units_1, 1, 2, 4, 1, 1, 3, 1, 1, 10, 1]
    return f"{year},{state},4,8,Montana,{','.join(map(str, imp + imp))}"


def state_file(year: int, units_1: int) -> bytes:
    """A SYNTHETIC annual state file: the header lines, poison rows for other states around the synthetic Montana row."""
    rows = [*HEADER, ""]
    rows += [_row(s, year, None) for s in ("01", "16", "29")] + [_row("30", year, units_1)] + [_row(s, year, None) for s in ("31", "56")]
    return ("\n".join(rows) + "\n").encode("latin-1")


def synthetic() -> dict:
    return {"what": "SYNTHETIC inputs for the E-201 dry run (G-F); no value comes from any real file",
            "production_run": synthetic_run(False), "duplex_run": synthetic_run(True),
            "duplex_run_zero_lever": synthetic_run(True, lever=0),
            "model_code_sha256": "set in each clone to the hash computed at its freeze tag",
            "header": HEADER,
            "cases": {k: {"montana_row_units_1_each_year": v["units_1"], "other_units_each_year": OTHER,
                          "five_year_total": v["total"], "lever_each_year": v.get("lever", LEVER),
                          "not_posted_years": v.get("missing", []), "expected_M1": v["M1"], "expected_M2": v["M2"],
                          "why": v["why"]} for k, v in CASES.items()},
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


def stub_score(root: Path, case: str, today: dt.date) -> dict:
    """Dry run only: the real score() at `today` with synthetic files served from memory (a 404 for a missing year)."""
    if why := dry_clone_problem(root):
        raise SystemExit(f"e201 stub-score refused: runs only inside a dry-run clone ({why})")
    from pipeline import source_access
    checked: list[str] = []
    source_access.check = lambda url: checked.append(url) or "dry run: recorded, not called (no network)"
    fetched: list[str] = []

    def fetch(url: str) -> bytes:
        fetched.append(url)
        year = int(url[-9:-5])
        if year in CASES[case].get("missing", []):
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return state_file(year, CASES[case]["units_1"])
    res = M.score(root, today=today, fetch=fetch)
    r = res["readings"]
    return {"result": r["result"], "M2": r["M2_state_baseline"]["result"], "actual": r["actual"], "fetched": fetched,
            "checked": checked}


# --------------------------------------------------------------------------------------------------------- dry-run

def _one(root: Path, head: str, tmp: Path, case: str, reg_text: str) -> list[dict]:
    steps: list[dict] = []
    base, clone = tmp / case, tmp / case / "clone"
    bare = base / "remote.git"
    want = CASES[case]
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
        return subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", f"{msg}\n\n{COAUTHOR}\n"], capture_output=True, text=True, env=env)

    def push() -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(clone), "push", "-q"], capture_output=True, text=True, env=env)

    base.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "clone", "-q", "--no-checkout", str(root), str(clone)], check=True, capture_output=True)
    _git(clone, "sparse-checkout", "set", "--no-cone", *SPARSE)
    _git(clone, "checkout", "-q", "-B", DRY_BRANCH, head)
    for link in (".venv", M.DATA_DIR):  # the environment and the shipped model inputs (the lock hashes data/processed)
        if (root / link).exists() and not (clone / link).exists():
            (clone / link).parent.mkdir(parents=True, exist_ok=True)
            os.symlink((root / link).resolve(), clone / link)
    with (clone / ".git/info/exclude").open("a") as f:  # linked folders are symlinks, which ".venv/" misses
        f.write(f".venv\n{M.DATA_DIR}\n")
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

    # the dry-run copy of the registration (not a draft), committed before the freeze tag, as amendment 2 is
    reg = json.loads(reg_text)
    reg["status"] = COPY_STATUS
    reg["guards"]["G-F"]["dry_run_commit"] = head
    (clone / M.REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
    (clone / M.REGISTRATION_SHA).write_text(f"{sha_bytes((clone / M.REGISTRATION).read_bytes())}  {M.REGISTRATION}\n")
    # the clone's G-F record names this commit, as the real record will; one pinned file's SHA-256 is first set wrong,
    # so the lock's dry-run code check (D-497) is seen to refuse before the matching record is committed
    hashes = M.code_hashes(clone)
    wrong = [{**d, "sha256": "0" * 64} if d["path"] == "pipeline/bandwidth.py" else d for d in hashes]
    gf_record = {"experiment": M.EXPERIMENT, "result": "pass", "commit": head,
                 "what": "dry-run clone only: the G-F record as the lock reads it"}
    (clone / M.DRY_RUN_RECORD).write_text(json.dumps({**gf_record, "code_sha256": wrong}, indent=1) + "\n")
    b = subprocess.run(["node", M.SCORECARD_BUILD], cwd=clone, capture_output=True, text=True, env=env)
    log_row("registration copy (not a draft)")
    c = commit([M.REGISTRATION, M.REGISTRATION_SHA, M.DRY_RUN_RECORD, M.SCORECARD, "docs/AI-USE-LOG.md"],
               "E-201 dry run: registration copy, not a draft")
    p = push()
    freeze = _git(clone, "rev-parse", "HEAD").stdout.strip()
    step("registration copy (not a draft) and the rebuilt bundle commit through the hooks (R20 on the copy, R14) and push",
         b.returncode == 0 and c.returncode == 0 and "R20" in c.stdout + c.stderr and p.returncode == 0 and clean(),
         b.stderr + c.stdout + c.stderr + p.stderr)
    _git(clone, "tag", FREEZE_TAG, freeze)

    code = M.model_code_hash(clone)
    (clone / RUN_DIR).mkdir(parents=True)
    (clone / RUN_DIR / "production_run_30.json").write_text(json.dumps(synthetic_run(False, code=code), indent=1) + "\n")
    (clone / RUN_DIR / "duplex_run_30.json").write_text(json.dumps(synthetic_run(True, lever=want.get("lever", LEVER), code=code), indent=1) + "\n")
    lock_args = ("lock", "--production", f"{RUN_DIR}/production_run_30.json", "--duplex", f"{RUN_DIR}/duplex_run_30.json",
                 "--freeze-tag", FREEZE_TAG)
    f = run("pipeline.montana_score", *lock_args)
    step("the lock refuses when a pinned scoring file differs from the G-F record's SHA-256; nothing written",
         f.returncode == 1 and "differs from the code the G-F dry run ran" in f.stdout and "pipeline/bandwidth.py" in f.stdout
         and not (clone / M.FORECAST).exists() and clean(), f.stdout + f.stderr)
    (clone / M.DRY_RUN_RECORD).write_text(json.dumps({**gf_record, "code_sha256": hashes}, indent=1) + "\n")
    log_row("G-F record matching the pinned code")
    c = commit([M.DRY_RUN_RECORD, "docs/AI-USE-LOG.md"], "E-201 dry run: G-F record matches the pinned code")
    p = push()
    freeze = _git(clone, "rev-parse", "HEAD").stdout.strip()
    _git(clone, "tag", "-f", FREEZE_TAG, freeze)  # local tag in the throwaway clone; tags never reach any remote here
    step("the matching G-F record commits through the hooks and pushes; the freeze tag moves to it (clone only)",
         c.returncode == 0 and p.returncode == 0 and clean() and _git(clone, "rev-list", "-n", "1", FREEZE_TAG).stdout.strip() == freeze,
         c.stdout + c.stderr + p.stderr)
    (clone / "e201_dry_run_fault.txt").write_text("fault\n")
    f = run("pipeline.montana_score", *lock_args)
    (clone / "e201_dry_run_fault.txt").unlink()
    step("the lock refuses an unclean tree at the freeze tag; nothing written",
         f.returncode == 1 and "not clean" in f.stdout and not (clone / M.FORECAST).exists() and clean(), f.stdout + f.stderr)

    f = run("pipeline.montana_score", *lock_args)
    lock = json.loads((clone / M.LOCK).read_text()) if (clone / M.LOCK).is_file() else {}
    fsha = sha_bytes((clone / M.FORECAST).read_bytes()) if (clone / M.FORECAST).is_file() else ""
    staged = sorted(_git(clone, "diff", "--cached", "--name-only").stdout.split())
    step("lock: forecast, run copies, data manifest and lock record (freeze tag and commit, model code, run, data and "
         "code SHA-256; the run copies gzip-compressed with both SHA-256s) written, the bundle rebuilt, all staged together",
         f.returncode == 0 and fsha and f.stdout.startswith(fsha) and lock.get("forecast_sha256") == fsha
         and lock.get("freeze", {}).get("commit") == freeze and lock.get("model_code_sha256") == code
         and lock.get("data_processed", {}).get("files", 0) > 0 and {d["path"] for d in lock.get("code_sha256", [])} == set(M.PINNED_CODE)
         and lock.get("dry_run", {}).get("commit") == head and lock.get("dry_run", {}).get("code_matches_record") is True
         and all((clone / rf["path"]).is_file() and sha_bytes((clone / rf["path"]).read_bytes()) == rf["gzip_sha256"]
                 and sha_bytes(gzip.decompress((clone / rf["path"]).read_bytes())) == rf["sha256"]
                 for rf in lock.get("run_files", {}).values()) and len(lock.get("run_files", {})) == 2
         and staged == sorted([*M.LOCKED_FILES, M.SCORECARD]), f.stdout + f.stderr + " staged=" + ",".join(staged))

    log_row("synthetic lock")
    c = commit(["docs/AI-USE-LOG.md"], "E-201 dry run: synthetic forecast locked")
    out = c.stdout + c.stderr
    step("the lock commit through the hooks: Rules Gate with gitleaks (R1), R14, R20, R11",
         c.returncode == 0 and "No secrets" in out and clean(), out)
    p = push()
    scoring = _git(clone, "rev-parse", "HEAD").stdout.strip()
    step("push to the bare remote through the pre-push hook; the lock commit is on origin/montana-score",
         p.returncode == 0 and _git(clone, "rev-parse", f"origin/{DRY_BRANCH}").stdout.strip() == scoring, p.stdout + p.stderr)

    f = run("pipeline.montana_score", *lock_args)
    step("a second lock is refused (locked once, never overwritten); nothing written",
         f.returncode == 1 and "already exists" in f.stdout and clean(), f.stdout + f.stderr)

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
    step("the real score passes the unlock, the bindings, the lock history and provenance and the code pin, then refuses "
         "before 2032-06-01; nothing fetched or written",
         s.returncode == 1 and "not scorable before 2032-06-01" in s.stdout and s.stdout.count("\n  ") == 1
         and "scoring refused" not in s.stdout and not (clone / M.RESULT).exists() and clean(), s.stdout + s.stderr)

    urls = [M.BPS_STATE.format(year=y) for y in M.YEARS]
    if want.get("missing"):
        z = run("pipeline.montana_dry_run", "stub-score", "--case", case, "--today", M.SCORABLE_FROM.isoformat())
        step("not posted before 2033-06-01: the 404 year makes the score wait; nothing parsed, nothing written",
             z.returncode == 1 and "the score waits" in z.stdout and "not posted" in z.stdout and not (clone / M.RESULT).exists() and clean(),
             z.stdout + z.stderr)
        today = M.NOT_POSTED_BY.isoformat()
    else:
        today = M.SCORABLE_FROM.isoformat()
    z = run("pipeline.montana_dry_run", "stub-score", "--case", case, "--today", today)
    try:
        got = json.loads(z.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        got = {}
    step(f"stub-score at {today}: the unlock, the bindings, the five synthetic files from memory (poison rows never "
         f"parsed), the bars: M1 {want['M1']}, M2 {want['M2']}",
         z.returncode == 0 and got.get("result") == want["M1"] and got.get("M2") == want["M2"] and got.get("actual") == want["total"]
         and got.get("fetched") == urls == got.get("checked") and (clone / M.RESULT).is_file(), z.stdout[-600:] + z.stderr[-1500:])
    res = json.loads((clone / M.RESULT).read_text())

    log_row(f"synthetic result ({want['M1']})")
    c = commit([M.RESULT, "docs/AI-USE-LOG.md"], f"E-201 dry run: synthetic result, {want['M1']}")
    p = push()
    heads = sorted(ln.split("refs/heads/")[-1] for ln in _git(clone, "ls-remote", "--heads", "origin").stdout.splitlines())
    tags = _git(clone, "ls-remote", "--tags", "origin").stdout.strip()
    step("the result commits through the hooks and pushes; origin has montana-score only (no main, no phase3/cross-validation, no tag)",
         c.returncode == 0 and p.returncode == 0 and heads == [DRY_BRANCH] and not tags and clean()
         and _git(clone, "rev-parse", "HEAD").stdout.strip() == _git(clone, "rev-parse", f"origin/{DRY_BRANCH}").stdout.strip(),
         c.stdout + c.stderr + p.stdout + p.stderr + " heads=" + ",".join(heads))

    z2 = run("pipeline.montana_dry_run", "stub-score", "--case", case, "--today", today)
    step("a second score is refused (scored once, never rerun)", z2.returncode != 0 and "scored once" in z2.stdout + z2.stderr,
         (z2.stdout + z2.stderr)[-400:])
    r = res["readings"]
    steps.append({"readings": {"result": r["result"], "M2": r["M2_state_baseline"]["result"], "actual": r["actual"],
                               "why": r["M1_primary"]["why"], "upper_bound": r["M1_primary"].get("upper_bound"),
                               "scored_on": today},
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
        "experiment": M.EXPERIMENT, "decision": "D-499", "result": "pass", "commit": head,
        "ran_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "what": "pipeline/montana_dry_run.py dry-run (guard G-F): the E-201 lock and scoring path end to end in seven sparse "
                "throwaway clones of this commit, each with its own bare remote and montana-score tracking "
                "origin/montana-score: check, the registration copy committed and tagged, the lock (refused on an "
                "unclean tree, then written and committed through the hooks, then refused a second time), the shared "
                "unlock, the date refusal, the score on synthetic annual state files, the result committed and pushed, "
                "a second score refused; one case per verdict branch, not posted included",
        "registration_sha256_at_commit": sha_bytes(reg_text.encode()),
        "synthetic_inputs": SYNTHETIC, "synthetic_sha256": sha_bytes(syn),
        "code_sha256": [{"path": rel, "sha256": sha_bytes(_git(root, "show", f"{head}:{rel}").stdout.encode())} for rel in M.PINNED_CODE],
        "verdicts": {k: {"expected": {"M1": CASES[k]["M1"], "M2": CASES[k]["M2"], "total": CASES[k]["total"]},
                         "got": v[-1]["readings"]} for k, v in cases.items()},
        "outcomes_read": "synthetic only: five in-memory annual state files per case, every row but the synthetic Montana "
                         "row poisoned, one year answering 404 in the not-posted case; no network (the source check "
                         "recorded, not called); no Montana figure exists here",
        "sealed_material_read": "none: the sealed paths were never checked out in the clones; nothing was listed, hashed or searched",
        "cases": cases,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pipeline.montana_dry_run", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dry-run")
    d.add_argument("--keep", action="store_true")
    s = sub.add_parser("stub-score")
    s.add_argument("--case", required=True, choices=sorted(CASES))
    s.add_argument("--today", required=True, type=dt.date.fromisoformat)
    a = ap.parse_args(argv)
    if a.cmd == "stub-score":
        try:
            out = stub_score(ROOT, a.case, a.today)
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
