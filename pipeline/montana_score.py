"""E-201: the Montana reserve as a forward test of the frozen product version (D-073, D-374; Paul's ruling M1; D-490).

Registration: validation/registrations/e201_registration.json, its SHA-256 recorded beside it in
validation/registrations/e201_registration.sha256 (sha256sum format). Where this file and the registration differ, the
registration governs.

What:   lock      (phase 2, at the product freeze, once) refuses unless the registration is not a draft and matches its
                  recorded SHA-256, no lock exists yet (now or in git history), HEAD is the freeze tag's commit, the tree
                  is clean, the date is on or before the latest lock date (2026-12-31), and the two run files are paired
                  (Montana, 2027 to 2031, the model code hash computed here, one no-law path, whole-number quantiles,
                  the ADU arm's added-homes P90 not negative). It then writes the forecast file, copies of the two run
                  files, the data/processed manifest and the lock record (freeze tag and commit, a clean tree at the
                  tag, the model code hash, SHA-256 of the run files, of the data manifest and of the pinned scoring
                  code, this registration's SHA-256), rebuilds the test record bundle and stages the files. Reads no
                  outcome; fetches nothing.
        score     the one score, from 2032-06-01: require_scoring_unlock first, before any check, read or fetch; then
                  the registration and lock bindings, the lock's history (filled by exactly one commit, on or before the
                  latest lock date, unchanged since), its provenance (tag, model code, run files, data manifest) and the
                  pinned scoring code at HEAD, the date and the scored-once check; then the five annual Building Permits
                  Survey state files through pipeline.source_access and pipeline.http only, held in memory. A file
                  answered with HTTP 404 is not posted: before 2033-06-01 the score waits; from that date the test ends
                  INSUFFICIENT EVIDENCE (data not published) with no verdict on M2. Each posted file's layout, year and
                  state name are checked before its Montana row is parsed; then the registered pass bars (evaluate).
        check     prints the plan, the scorable date and any binding problem; reads no outcome.
Why:    Paul (2026-12-10): register the frozen version's Montana forecast with its fingerprint before going public, and
        write the scoring plan with its pass bar now, before any outcome exists. The independent pre-lock review
        (2026-12-10) asked for the lock date, provenance, code pin, not-posted rule and layout checks enforced here.
Never:  opens a sealed or locked file, a sealed case folder or an as-of data folder (tests/python/test_montana_score.py
        scans this source for their names). It reads Montana outcomes only inside `score`, after the unlock, and
        fetches only through pipeline.source_access and pipeline.http.
Usage:  uv run --frozen python -m pipeline.montana_score lock --production <run_30.json> --duplex <run_30.json> --freeze-tag <tag>
        uv run --frozen python -m pipeline.montana_score score
        uv run --frozen python -m pipeline.montana_score check
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import urllib.error
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
EXPERIMENT = "E-201"
REGISTRATION = "validation/registrations/e201_registration.json"
REGISTRATION_SHA = "validation/registrations/e201_registration.sha256"
UNLOCK = "validation/accuracy/e201_scoring_unlock.json"
FORECAST = "validation/accuracy/e201/forecast.json"
LOCK = "validation/accuracy/e201/forecast_lock.json"
RUN_COPIES = {"production": "validation/accuracy/e201/runs/production_run_30.json",
              "duplex": "validation/accuracy/e201/runs/duplex_run_30.json"}
DATA_DIR = "data/processed"
DATA_MANIFEST = "validation/accuracy/e201/data_manifest.json"
LOCKED_FILES = (FORECAST, LOCK, *RUN_COPIES.values(), DATA_MANIFEST)
RESULT = "validation/accuracy/e201/result.json"
GA_RESPONSE = "validation/accuracy/e201/result_ga_response.json"
ALLOWED_AFTER = (RESULT, GA_RESPONSE)
SCORECARD, SCORECARD_BUILD = "app/public/bundles/scorecard.json", "app/scripts/build-scorecard.ts"
# the scoring path, pinned by the lock: score refuses unless every file at HEAD has the SHA-256 the lock recorded
PINNED_CODE = ("pipeline/montana_score.py", "pipeline/montana_dry_run.py", "pipeline/scoring_unlock.py", "tools/prereg_lint.py",
               "pipeline/http.py", "pipeline/source_access.py", "pipeline/release_archive.py", "pipeline/bandwidth.py")
# the G-F dry-run record: the lock refuses unless its commit is the registration's G-F dry_run_commit and every pinned
# file at the freeze tag has the SHA-256 that record holds, so the lock pins only code the dry run ran (D-497)
DRY_RUN_RECORD = "validation/accuracy/e201/dry_run.json"
STATE = "30"
STATE_NAME = "Montana"
YEARS = (2027, 2028, 2029, 2030, 2031)
SCORABLE_FROM = dt.date(2032, 6, 1)
NOT_POSTED_BY = dt.date(2033, 6, 1)
LATEST_LOCK = dt.date(2026, 12, 31)  # the lock commit is dated on or before this day, before any 2027 permit figure exists
BPS_STATE = "https://www2.census.gov/econ/bps/State/st{year}a.txt"
GROUPS = ("1", "2", "34", "5p")  # Building Permits Survey structure groups, in file order (each: buildings, units, value)
# the registered header check: the four structure-group labels, in this order, in the first header line (spaces ignored)
GROUP_LABELS = (r"1-?units?", r"2-?units?", r"3-4-?units?", r"5\+-?units?")
ARMS = {"with_sb323_duplex": "missing_middle_benchmark", "with_sb528_adu": "adu_benchmark"}
WORDS = ("PASS", "FAIL", "INSUFFICIENT EVIDENCE")
NOT_POSTED = "INSUFFICIENT EVIDENCE (data not published)"
NO_VERDICT = "NO VERDICT (data not published)"


class Refused(PermissionError):
    """The score (or the lock) may not go ahead; nothing was read."""


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha(p: Path) -> str:
    return sha_bytes(p.read_bytes())


def _git(root: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)


def _git_bytes(root: Path, *a: str) -> bytes | None:
    r = subprocess.run(["git", "-C", str(root), *a], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def canonical(obj: object) -> bytes:
    return (json.dumps(obj, indent=1) + "\n").encode()


# ------------------------------------------------------------------------------------------------- provenance helpers

def model_code_hash(root: Path, commit: str | None = None) -> str:
    """cli/run.ts's reproduce.model_code_sha256: SHA-256 over model/src/*.ts (top level, sorted by name), first 16 hex.
    From the working tree, or from a commit through git."""
    h = hashlib.sha256()
    if commit is None:
        d = root / "model/src"
        for n in sorted(x for x in os.listdir(d) if x.endswith(".ts") and (d / x).is_file()):
            h.update((d / n).read_bytes())
    else:
        out = _git(root, "ls-tree", commit, "model/src/").stdout.splitlines()
        names = sorted(ln.split("\t", 1)[1].rsplit("/", 1)[1] for ln in out if "\t" in ln and ln.split()[1] == "blob"
                       and ln.endswith(".ts"))
        for n in names:
            b = _git_bytes(root, "show", f"{commit}:model/src/{n}")
            if b is None:
                raise Refused(f"model/src/{n} unreadable at {commit}")
            h.update(b)
    return h.hexdigest()[:16]


def data_manifest(root: Path) -> dict:
    """SHA-256 of every regular file under data/processed (the shipped model inputs), by relative path."""
    base = (root / DATA_DIR).resolve()
    files: dict[str, str] = {}
    if base.is_dir():
        for d, dirs, names in os.walk(base, followlinks=False):
            dirs.sort()
            for n in sorted(names):
                p = Path(d) / n
                if p.is_file() and not p.is_symlink():
                    files[p.relative_to(base).as_posix()] = sha(p)
    return {"dir": DATA_DIR, "files": files}


def code_hashes(root: Path) -> list[dict]:
    """The pinned scoring-path files and their SHA-256, as a list of {path, sha256} (a path such as
    pipeline/source_access.py keyed straight to a 64-hex value reads as an API key to gitleaks, D-333)."""
    return [{"path": rel, "sha256": sha(root / rel)} for rel in PINNED_CODE]


def _registration_scope(root: Path, reg: dict) -> str:
    spec = importlib.util.spec_from_file_location("prereg_lint", root / "tools/prereg_lint.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.scope(REGISTRATION, reg)


# ------------------------------------------------------------------------------------------------------- the forecast

def _q(x: dict) -> dict:
    return {k: x[k] for k in ("p10", "p50", "p90")}


def _flags(run: dict) -> list:
    raw = (run.get("reproduce") or {}).get("panel_flags") or "[]"
    return json.loads(raw) if isinstance(raw, str) else list(raw)


def _sets(run: dict) -> list[str]:
    return [s for k, v in _flags(run) if k == "set" for s in (v if isinstance(v, list) else [v])]


def pairing_problems(prod: dict, duplex: dict) -> list[str]:
    """The registration's pairing check: both runs Montana, 2027 to 2031, one model code, identical no-law paths; the
    duplex run sets middle_max_units=2 and the production run sets nothing."""
    out = []
    for name, r in (("production", prod), ("duplex", duplex)):
        if str(r.get("state_fips")) != STATE:
            out.append(f"{name} run is state {r.get('state_fips')!r}, not {STATE}")
        if list(r.get("forecast_years") or []) != list(YEARS):
            out.append(f"{name} run reports {r.get('forecast_years')}, not {list(YEARS)}")
    mp = (prod.get("reproduce") or {}).get("model_code_sha256")
    md = (duplex.get("reproduce") or {}).get("model_code_sha256")
    if not mp or mp != md:
        out.append("the two runs do not carry the same model code hash")
    try:
        if prod["baseline"]["five_year_total"] != duplex["baseline"]["five_year_total"] or \
                prod["yearly_outputs"]["state"]["current_law"] != duplex["yearly_outputs"]["state"]["current_law"]:
            out.append("the no-law paths differ: the runs are not paired")
    except (KeyError, TypeError) as e:
        out.append(f"a run file lacks the no-law path ({e})")
    if _sets(prod):
        out.append(f"the production run overrides settings {_sets(prod)}")
    if _sets(duplex) != ["middle_max_units=2"]:
        out.append(f"the duplex run's settings are {_sets(duplex)}, not ['middle_max_units=2']")
    return out


def _arm(run: dict, scenario: str) -> dict:
    sc = next((s for s in run["scenarios"] if s.get("scenario") == scenario), None)
    if sc is None:
        raise KeyError(f"no {scenario} in the run file")
    y = run["yearly_outputs"]["state"]["scenarios"][scenario]
    return {"scenario": scenario, "with_law_five_year": _q(y["with_reform_five_year_from_years"]),
            "with_law_by_year": [_q(x) for x in y["with_reform_by_year"]],
            "added_five_year": sc["increment_vs_baseline"]["five_year_total"],
            "added_by_year": sc["increment_vs_baseline"]["by_year"]}


def _quantile_problems(fc: dict) -> list[str]:
    """The registration's rounding rule: every quantile the bars read is a whole number."""
    out = []

    def walk(x: object, where: str) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("p10", "p50", "p90") and not (isinstance(v, int) and not isinstance(v, bool)):
                    out.append(f"{where}.{k} is {v!r}, not a whole number")
                elif isinstance(v, (dict, list)):
                    walk(v, f"{where}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{where}[{i}]")
    for k in ("no_law", "with_sb323_duplex", "with_sb528_adu"):
        walk(fc[k], k)
    return out


def build_forecast(prod: dict, duplex: dict) -> dict:
    """The forecast file's content (registration forecast.quantities). Refuses on any pairing problem, a quantile that
    is not a whole number, or a negative added-homes P90 for the ADU arm (it would put U below W90)."""
    probs = pairing_problems(prod, duplex)
    if probs:
        raise Refused("forecast refused:\n  " + "\n  ".join(probs))
    fc = {
        "experiment": EXPERIMENT, "registration": REGISTRATION, "state_fips": STATE, "years": list(YEARS),
        "what": "the frozen product version's five-year Montana forecast, 2027 to 2031, housing units authorized (Census "
                "BPS), all building types: the no-law path and each law's arm on the same draws (no both-laws arm)",
        # published: the range the product shows for current law (M2); paired: the same path summed from its by-year
        # draws, on which each with-law arm is built draw by draw (its median is M1's no-law median)
        "no_law": {"published_five_year": prod["baseline"]["five_year_total"],
                   "five_year": _q(prod["yearly_outputs"]["state"]["current_law"]["five_year_from_years"]),
                   "by_year": [_q(x) for x in prod["yearly_outputs"]["state"]["current_law"]["by_year"]]},
        "with_sb323_duplex": _arm(duplex, ARMS["with_sb323_duplex"]),
        "with_sb528_adu": _arm(prod, ARMS["with_sb528_adu"]),
        "runs": {"production": {"run_id": prod.get("run_id"), "command": prod["reproduce"].get("command")},
                 "duplex": {"run_id": duplex.get("run_id"), "command": duplex["reproduce"].get("command")}},
        "model_code_sha256": prod["reproduce"]["model_code_sha256"],
    }
    probs = _quantile_problems(fc)
    if fc["with_sb528_adu"]["added_five_year"]["p90"] < 0:
        probs.append("the ADU arm's added-homes P90 is negative (U would fall below W90)")
    if probs:
        raise Refused("forecast refused:\n  " + "\n  ".join(probs))
    return fc


def lock_record(forecast_bytes: bytes, fc: dict, *, registration_sha256: str, freeze_tag: str, freeze_commit: str,
                locked_utc: str, run_sha256: dict[str, str], manifest_sha256: str, manifest_files: int,
                code_sha256: list[dict]) -> dict:
    """The lock record phase 2 writes: the fingerprint of the forecast file, and everything it binds."""
    a = fc["with_sb323_duplex"]["with_law_five_year"]
    return {
        "experiment": EXPERIMENT, "status": "locked at the product freeze",
        "locked_date": locked_utc[:10], "locked_utc": locked_utc, "latest_lock_date": LATEST_LOCK.isoformat(),
        "forecast_file": FORECAST, "forecast_sha256": sha_bytes(forecast_bytes),
        "registration": REGISTRATION, "registration_sha256": registration_sha256,
        "freeze": {"tag": freeze_tag, "commit": freeze_commit, "head_was_tag": True, "tree_clean": True},
        "run_ids": {k: v["run_id"] for k, v in fc["runs"].items()},
        "run_files": {k: {"path": RUN_COPIES[k], "sha256": run_sha256[k]} for k in RUN_COPIES},
        "model_code_sha256": fc["model_code_sha256"],
        "data_processed": {"manifest": DATA_MANIFEST, "manifest_sha256": manifest_sha256, "files": manifest_files},
        "code_sha256": code_sha256,
        "primary_with_law_five_year": _q(a), "no_law_published_five_year": _q(fc["no_law"]["published_five_year"]),
    }


def _lock_filled(root: Path) -> bool:
    p = root / LOCK
    try:
        return bool(json.loads(p.read_text()).get("forecast_sha256")) if p.is_file() else False
    except ValueError:
        return True  # unreadable: treat as present, never overwrite


def dry_run_code_problems(root: Path, reg: dict) -> list[str]:
    """Why the pinned code here is not the code the G-F dry run ran (empty: it is). Compares the files on disk with the
    dry-run record's code_sha256, and the record's commit with the registration's G-F dry_run_commit (D-497)."""
    gf = (reg.get("guards", {}).get("G-F", {}) or {}).get("dry_run_commit")
    p = root / DRY_RUN_RECORD
    if not p.is_file():
        return [f"{DRY_RUN_RECORD} is missing: the lock pins only code a G-F dry run ran"]
    rec = json.loads(p.read_text())
    out = []
    if rec.get("result") != "pass":
        out.append(f"{DRY_RUN_RECORD} does not record a passing dry run")
    if not gf or rec.get("commit") != gf:
        out.append(f"{DRY_RUN_RECORD} commit {str(rec.get('commit'))[:12]} is not the registration's G-F dry_run_commit "
                   f"{str(gf)[:12]}")
    want = {d.get("path"): d.get("sha256") for d in rec.get("code_sha256", []) if isinstance(d, dict)}
    if set(want) != set(PINNED_CODE):
        out.append(f"{DRY_RUN_RECORD} does not list exactly the {len(PINNED_CODE)} pinned scoring files")
    differ = [d["path"] for d in code_hashes(root) if d["path"] in want and want[d["path"]] != d["sha256"]]
    if differ:
        out.append("pinned scoring code differs from the code the G-F dry run ran (rerun G-F and amend the registration "
                   "before the freeze tag): " + ", ".join(differ))
    return out


def lock_preconditions(root: Path, freeze_tag: str, today: dt.date) -> tuple[list[str], str]:
    """Every reason the lock may not be written now (empty: it may), and the freeze tag's commit."""
    out = []
    reg_p = root / REGISTRATION
    reg = json.loads(reg_p.read_text())
    if _registration_scope(root, reg) == "draft":
        out.append(f"{REGISTRATION} is a draft: lift DRAFT by amendment before the lock (the lock binds its SHA-256)")
    rsha = recorded_registration_sha(root)
    if not rsha or rsha != sha(reg_p):
        out.append(f"{REGISTRATION} does not match {REGISTRATION_SHA}")
    if _lock_filled(root) or (root / FORECAST).exists() or \
            _git(root, "log", "--all", "--format=%H", "--", FORECAST).stdout.strip():
        out.append("a lock already exists (now or in git history): the forecast is locked once and never overwritten")
    commit = _git(root, "rev-list", "-n", "1", freeze_tag).stdout.strip()
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    if not commit:
        out.append(f"no tag {freeze_tag!r} here")
    elif commit != head:
        out.append(f"HEAD {head[:12]} is not the freeze tag's commit {commit[:12]}: lock from a checkout at the tag")
    if _git(root, "status", "--porcelain").stdout.strip():
        out.append("the tree is not clean at the freeze tag")
    if today > LATEST_LOCK:
        out.append(f"past the latest lock date {LATEST_LOCK.isoformat()}: the forecast can no longer be locked")
    out += dry_run_code_problems(root, reg)
    return out, commit


def make_lock(root: Path, production: Path, duplex: Path, freeze_tag: str, *, today: dt.date | None = None,
              utc: str | None = None) -> list[str]:
    """Phase 2: write the forecast, the run copies, the data manifest and the lock record (all computed first, written
    only when every check holds). Returns the paths written."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    probs, commit = lock_preconditions(root, freeze_tag, today)
    if probs:
        raise Refused("lock refused, nothing written:\n  " + "\n  ".join(probs))
    pb, db = production.read_bytes(), duplex.read_bytes()
    fc = build_forecast(json.loads(pb), json.loads(db))
    here = model_code_hash(root)
    if fc["model_code_sha256"] != here:
        raise Refused(f"lock refused, nothing written: the runs carry model code {fc['model_code_sha256']}, not {here} "
                      "computed at the freeze tag")
    man = data_manifest(root)
    if not man["files"]:
        raise Refused(f"lock refused, nothing written: {DATA_DIR} is empty (the lock records the shipped data)")
    body, mbody = canonical(fc), canonical(man)
    rec = lock_record(body, fc, registration_sha256=recorded_registration_sha(root), freeze_tag=freeze_tag,
                      freeze_commit=commit, locked_utc=utc or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                      run_sha256={"production": sha_bytes(pb), "duplex": sha_bytes(db)}, manifest_sha256=sha_bytes(mbody),
                      manifest_files=len(man["files"]), code_sha256=code_hashes(root))
    rec["dry_run"] = {"record": DRY_RUN_RECORD, "commit": json.loads((root / DRY_RUN_RECORD).read_text())["commit"],
                      "code_matches_record": True}
    (root / FORECAST).parent.mkdir(parents=True, exist_ok=True)
    (root / RUN_COPIES["production"]).parent.mkdir(parents=True, exist_ok=True)
    (root / FORECAST).write_bytes(body)
    (root / RUN_COPIES["production"]).write_bytes(pb)
    (root / RUN_COPIES["duplex"]).write_bytes(db)
    (root / DATA_MANIFEST).write_bytes(mbody)
    (root / LOCK).write_bytes(canonical(rec))
    return list(LOCKED_FILES)


# ------------------------------------------------------------------------------------------------------------- outcome

class LayoutRefused(Refused):
    """A posted file is not in the registered layout (or is not the year or state asked for): nothing is parsed."""


def layout_problems(text: str, year: int) -> list[str]:
    """The registered layout check of an annual state file: the header lines before the first data row, the first
    starting 'Survey' and listing the four structure-group labels in order, the second starting 'Date' and naming
    'Units' at least eight times (four imputed, four reported-only groups)."""
    head = []
    for line in text.splitlines():
        rec = [x.strip() for x in line.split(",")]
        if rec and rec[0].isdigit():
            break
        if line.strip():
            head.append(rec)
    out = []
    if len(head) < 2 or head[0][0].lower() != "survey" or head[1][0].lower() != "date":
        return [f"st{year}a.txt: the two header lines ('Survey ...', 'Date ...') are not in place"]
    at = 0
    for pat in GROUP_LABELS:
        hit = next((i for i in range(at, len(head[0])) if re.fullmatch(pat, head[0][i].replace(" ", "").lower())), None)
        if hit is None:
            out.append(f"st{year}a.txt: the structure-group label {pat!r} is missing or out of order in the header")
            break
        at = hit + 1
    if sum(1 for x in head[1] if x.lower() == "units") < 8:
        out.append(f"st{year}a.txt: the second header line does not name 'Units' for the eight groups")
    return out


def parse_state_row(text: str, year: int, state: str = STATE) -> dict | None:
    """The one state row of a Building Permits Survey annual state file (comma-separated; survey date, FIPS state,
    region, division, state name, twelve estimate-with-imputation measures, then twelve reported-only ones). The layout
    is checked first; every other state's row is passed over on its state code alone and its measures are never parsed.
    The state's row must carry the survey year (YYYY, or YYYY99 as in the 1990s files) and the state name, and 29
    fields (a trailing empty field allowed). None when the state has no row; LayoutRefused on any layout problem."""
    probs = layout_problems(text, year)
    if probs:
        raise LayoutRefused("; ".join(probs))
    for line in text.splitlines():
        rec = [x.strip() for x in line.split(",")]
        if len(rec) < 17 or not rec[0].isdigit() or not rec[1].isdigit() or rec[1].zfill(2) != state:
            continue
        if not (len(rec) == 29 or (len(rec) == 30 and rec[29] == "")):
            raise LayoutRefused(f"st{year}a.txt: the state's row has {len(rec)} fields, not 29")
        if rec[0] not in (str(year), f"{year}99"):
            raise LayoutRefused(f"st{year}a.txt: the state's row is dated {rec[0]!r}, not {year}")
        if rec[4].lower() != STATE_NAME.lower():
            raise LayoutRefused(f"st{year}a.txt: the state's row is named {rec[4]!r}, not {STATE_NAME}")
        try:
            vals = [int(x) for x in rec[5:29]]
        except ValueError:
            raise LayoutRefused(f"st{year}a.txt: a measure in the state's row is not a whole number") from None
        out: dict = {}
        for i, g in enumerate(GROUPS):
            out[f"units_{g}"] = vals[3 * i + 1]
            out[f"rep_units_{g}"] = vals[12 + 3 * i + 1]
        out["units"] = sum(out[f"units_{g}"] for g in GROUPS)
        out["rep_units"] = sum(out[f"rep_units_{g}"] for g in GROUPS)
        return out
    return None


def refusal_page(body: bytes) -> bool:
    head = body[:2048].lower()
    return b"<html" in head or b"<!doctype" in head


# ------------------------------------------------------------------------------------------------------------- the bars

def outside(y: float, r: dict) -> float:
    """Log distance of y outside the range [P10, P90] (0 inside, inclusive)."""
    if y < r["p10"]:
        return round(math.log((r["p10"] + 1) / (y + 1)), 4)
    if y > r["p90"]:
        return round(math.log((y + 1) / (r["p90"] + 1)), 4)
    return 0.0


def log_ratio(y: float, m: float) -> float:
    return round(math.log((y + 1) / (m + 1)), 4)


def wis_log(y: float, r: dict) -> float:
    """Protocol v2 weighted interval score on log(x + 1) from the median and the 80% range (report only)."""
    ly, lo, md, hi = (math.log(v + 1) for v in (y, r["p10"], r["p50"], r["p90"]))
    a = 0.2
    is80 = (hi - lo) + (2 / a) * max(0.0, lo - ly) + (2 / a) * max(0.0, ly - hi)
    return round((0.5 * abs(ly - md) + (a / 2) * is80) / 1.5, 4)


def m1(y: float, fc: dict) -> dict:
    """The primary bar (measures.M1_primary): inside the duplex arm's 80% range and above the no-law median. Above that
    range but within U = W90 + A90 (A90: the SB 528 arm's added-homes P90) is not enough evidence, because both laws
    are in force and the frozen version cannot run them on one path; below W10 or above U fails."""
    w, n50 = fc["with_sb323_duplex"]["with_law_five_year"], fc["no_law"]["five_year"]["p50"]
    a90 = fc["with_sb528_adu"]["added_five_year"]["p90"]
    upper = w["p90"] + a90
    inside = w["p10"] <= y <= w["p90"]
    above = y > n50
    added = fc["with_sb323_duplex"]["added_five_year"]["p50"]
    if y < w["p10"]:
        word, why = "FAIL", "below the with-law 80% range"
    elif y > upper:
        word, why = "FAIL", "above the with-law 80% range by more than the ADU arm's added-homes P90"
    elif not inside:
        word, why = "INSUFFICIENT EVIDENCE", ("above the with-law 80% range but within the combined upper bound: the ADU "
                                              "law is in force but not modelled together with the duplex law")
    elif added <= 0:
        word, why = "INSUFFICIENT EVIDENCE", "the lever's added homes have a five-year median of zero: no direction to test"
    elif not above:
        word, why = "INSUFFICIENT EVIDENCE", "inside the with-law range but not above the no-law median: the direction is not shown"
    else:
        word, why = "PASS", "inside the with-law 80% range and above the no-law median"
    return {"result": word, "why": why, "inside_80": inside, "above_no_law_median": above,
            "upper_bound": upper, "upper_bound_parts": {"with_law_p90": w["p90"], "adu_added_p90": a90},
            "with_law_log_distance_outside_80": outside(y, w), "log_ratio_actual_to_no_law_median": log_ratio(y, n50)}


def m2(y: float, fc: dict) -> dict:
    """The separate state coverage bar (measures.M2_state_baseline): the published current-law range."""
    n = fc["no_law"]["published_five_year"]
    inside = n["p10"] <= y <= n["p90"]
    return {"result": "PASS" if inside else "FAIL", "inside_80": inside, "no_law_log_distance_outside_80": outside(y, n)}


def evaluate(fc: dict, actual: dict[int, dict]) -> dict:
    """Every registered reading from the forecast file and the five Montana rows. Pure: no I/O."""
    missing = [yr for yr in YEARS if yr not in actual]
    if missing:
        raise ValueError(f"no Montana row for {missing}")
    y = sum(actual[yr]["units"] for yr in YEARS)
    p1, p2 = m1(y, fc), m2(y, fc)
    adu = fc["with_sb528_adu"]["with_law_five_year"]
    by_year = []
    for h, yr in enumerate(YEARS):
        a = actual[yr]["units"]
        by_year.append({"year": yr, "actual": a,
                        "with_law_log_distance_outside_80": outside(a, fc["with_sb323_duplex"]["with_law_by_year"][h]),
                        "log_ratio_actual_to_no_law_median": log_ratio(a, fc["no_law"]["by_year"][h]["p50"]),
                        "no_law_log_distance_outside_80": outside(a, fc["no_law"]["by_year"][h])})
    flags = [b["year"] for b in by_year if b["with_law_log_distance_outside_80"] > 0 or b["no_law_log_distance_outside_80"] > 0]
    # the registered G-A flag: an M1 PASS with any year failing a per-phase margin (outside a by-year 80% range, or a
    # log ratio to the no-law median of 0 or less)
    failing = [b["year"] for b in by_year if b["with_law_log_distance_outside_80"] > 0 or b["no_law_log_distance_outside_80"] > 0
               or b["log_ratio_actual_to_no_law_median"] <= 0]
    return {
        "actual": y, "result": p1["result"], "M1_primary": p1, "M2_state_baseline": p2,
        "reported_not_deciding": {
            "with_sb528_adu": {"inside_80": adu["p10"] <= y <= adu["p90"], "with_law_log_distance_outside_80": outside(y, adu),
                               "log_error": log_ratio(y, adu["p50"])},
            "log_error": {"no_law": log_ratio(y, fc["no_law"]["five_year"]["p50"]),
                          "with_sb323_duplex": log_ratio(y, fc["with_sb323_duplex"]["with_law_five_year"]["p50"])},
            "wis_log": {"no_law": wis_log(y, fc["no_law"]["published_five_year"]), "with_sb323_duplex": wis_log(y, fc["with_sb323_duplex"]["with_law_five_year"]),
                        "with_sb528_adu": wis_log(y, adu)},
            "units_by_type": {f"units_{g}": sum(actual[yr][f"units_{g}"] for yr in YEARS) for g in GROUPS},
            "reported_only_units": None if any(actual[yr].get("rep_units") is None for yr in YEARS) else sum(actual[yr]["rep_units"] for yr in YEARS),
        },
        "guards": {"G-A": {"by_year": by_year, "flag_raised": p1["result"] == "PASS" and bool(failing),
                           "years_outside": flags, "years_failing": failing}},
    }


# ------------------------------------------------------------------------------------------------------------- binding
# ------------------------------------------------------------------------------------------------------------- binding

def _read(root: Path, rel: str) -> dict:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def recorded_registration_sha(root: Path) -> str | None:
    p = root / REGISTRATION_SHA
    if not p.is_file():
        return None
    parts = p.read_text().split()
    return parts[0] if len(parts) == 2 and parts[1] == REGISTRATION and len(parts[0]) == 64 else None


def lock_history_problems(root: Path, lock: dict) -> list[str]:
    """The lock was made once: the forecast file, the run copies and the data manifest were each added by exactly one
    commit, the same commit that filled the lock record (the last commit to touch it); that commit is dated on or before
    the latest lock date, is an ancestor of HEAD, and none of the locked files changed since."""
    out = []
    commits = set()
    for rel in (FORECAST, *RUN_COPIES.values(), DATA_MANIFEST):
        hs = _git(root, "log", "--format=%H", "--", rel).stdout.split()
        if len(hs) != 1:
            out.append(f"{rel} was set by {len(hs)} commits, not exactly one")
        commits.update(hs)
    touched = _git(root, "log", "--format=%H", "--", LOCK).stdout.split()
    filled = []
    for h in touched:
        b = _git_bytes(root, "show", f"{h}:{LOCK}")
        try:
            if b is not None and json.loads(b).get("forecast_sha256"):
                filled.append(h)
        except ValueError:
            filled.append(h)
    if len(filled) != 1 or not touched or touched[0] != filled[0]:
        out.append(f"{LOCK} was filled by {len(filled)} commits (must be exactly one, and the last to touch it)")
    commits.update(filled)
    if len(commits) != 1:
        return out + ["the forecast, run copies, data manifest and lock record were not committed together in one commit"]
    c = commits.pop()
    when = _git(root, "show", "-s", "--format=%cI", c).stdout.strip()
    try:
        cdate = dt.datetime.fromisoformat(when).astimezone(dt.timezone.utc).date()
    except ValueError:
        cdate = None
    if cdate is None or cdate > LATEST_LOCK:
        out.append(f"the lock commit {c[:12]} is dated {when or 'unknown'}, after the latest lock date {LATEST_LOCK.isoformat()}")
    if str(lock.get("locked_date", "9999")) > LATEST_LOCK.isoformat():
        out.append(f"the lock record's date {lock.get('locked_date')} is after {LATEST_LOCK.isoformat()}")
    if _git(root, "merge-base", "--is-ancestor", c, "HEAD").returncode != 0:
        out.append(f"the lock commit {c[:12]} is not an ancestor of HEAD")
    elif _git(root, "diff", "--quiet", c, "HEAD", "--", *LOCKED_FILES).returncode != 0:
        out.append("a locked file changed after the lock commit")
    return out


def provenance_problems(root: Path, lock: dict) -> list[str]:
    """What the lock records, re-checked: the freeze tag and its commit, the model code hash at that commit, the run
    files (the forecast rebuilt from them equals the locked forecast), the data manifest and the pinned scoring code."""
    out = []
    fr = lock.get("freeze") or {}
    tag, commit = fr.get("tag"), str(fr.get("commit") or "")
    if not (tag and re.fullmatch(r"[0-9a-f]{40}", commit) and fr.get("head_was_tag") is True and fr.get("tree_clean") is True):
        return ["the lock record does not carry the freeze tag, its commit, and a clean tree at the tag"]
    if _git(root, "rev-list", "-n", "1", tag).stdout.strip() != commit:
        out.append(f"the freeze tag {tag!r} is missing here or does not point at {commit[:12]}")
    if _git(root, "merge-base", "--is-ancestor", commit, "HEAD").returncode != 0:
        out.append("the freeze commit is not an ancestor of HEAD")
    else:
        try:
            mh = model_code_hash(root, commit)
        except Refused as e:
            mh = str(e)
        fc = _read(root, FORECAST) if (root / FORECAST).is_file() else {}
        if not (mh == lock.get("model_code_sha256") == fc.get("model_code_sha256")):
            out.append("the model code hash at the freeze commit, in the lock and in the forecast are not all equal")
    runs = {}
    for k, rel in RUN_COPIES.items():
        want = ((lock.get("run_files") or {}).get(k) or {}).get("sha256")
        if not (root / rel).is_file() or not want or sha(root / rel) != want:
            out.append(f"{rel} is missing or not the run file the lock recorded")
        else:
            runs[k] = json.loads((root / rel).read_text())
    if len(runs) == 2 and (root / FORECAST).is_file():
        try:
            if canonical(build_forecast(runs["production"], runs["duplex"])) != (root / FORECAST).read_bytes():
                out.append(f"{FORECAST} is not the forecast built from the locked run files")
        except (Refused, KeyError, TypeError) as e:
            out.append(f"the locked run files do not build a forecast ({str(e)[:120]})")
    dp = lock.get("data_processed") or {}
    if not (root / DATA_MANIFEST).is_file() or sha(root / DATA_MANIFEST) != dp.get("manifest_sha256"):
        out.append(f"{DATA_MANIFEST} is missing or not the data manifest the lock recorded")
    pinned = {d.get("path"): d.get("sha256") for d in (lock.get("code_sha256") or []) if isinstance(d, dict)}
    if set(pinned) != set(PINNED_CODE):
        out.append("the lock does not pin the registered scoring code files")
    for rel, want in pinned.items():
        if not (root / rel).is_file() or sha(root / rel) != want:
            out.append(f"{rel} at HEAD is not the scoring code the lock pinned")
    return out


def binding_problems(root: Path = ROOT) -> list[str]:
    """Step 2: the registration matches its recorded SHA-256 and is not a draft; the lock record binds it and the
    forecast file; the lock's history and provenance hold; the pinned scoring code is unchanged."""
    out = []
    reg = root / REGISTRATION
    if not reg.is_file():
        return [f"{REGISTRATION} does not exist"]
    want = recorded_registration_sha(root)
    if want is None:
        out.append(f"{REGISTRATION_SHA} is missing or not in sha256sum format")
    elif sha(reg) != want:
        out.append(f"{REGISTRATION} SHA-256 is not the value recorded in {REGISTRATION_SHA}")
    if not (root / LOCK).is_file():
        return out + [f"{LOCK} does not exist"]
    lock = _read(root, LOCK)
    if not lock.get("forecast_sha256"):
        return out + [f"{LOCK} is not locked yet (no forecast SHA-256): the forecast is locked at the product freeze"]
    if want and lock.get("registration_sha256") != want:
        out.append(f"{LOCK} does not bind this registration's SHA-256")
    if not (root / FORECAST).is_file():
        out.append(f"{FORECAST} does not exist")
    elif sha(root / FORECAST) != lock["forecast_sha256"]:
        out.append(f"{FORECAST} SHA-256 is not the locked fingerprint")
    return out + lock_history_problems(root, lock) + provenance_problems(root, lock)


def scored_once_problems(root: Path = ROOT) -> list[str]:
    if (root / RESULT).exists():
        return [f"{RESULT} exists: scored once, never rerun"]
    if _git(root, "log", "--all", "--format=%H", "--", RESULT).stdout.strip():
        return [f"{RESULT} is in git history: scored once, never rerun"]
    return []


def archive_off() -> None:
    os.environ.update(GLASSBOX_ARCHIVE="0")
    from pipeline import release_archive
    if release_archive.enabled():
        raise Refused("the release archive is not off (GLASSBOX_ARCHIVE=0)")


def _utc() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_outcomes(fetch: Callable[[str], bytes] | None = None) -> tuple[dict[int, bytes], list[dict], list[int]]:
    """The five annual state files through pipeline.source_access and pipeline.http only, in memory, nothing parsed.
    HTTP 404 marks a year not posted; any other HTTP status, a network error or a server refusal page refuses (the
    score waits) and never counts as not posted."""
    from pipeline import source_access
    if fetch is None:
        from pipeline.http import fetch_bytes as fetch
    bodies, records, missing = {}, [], []
    for yr in YEARS:
        url = BPS_STATE.format(year=yr)
        source_access.check(url)
        try:
            body = fetch(url)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                missing.append(yr)
                records.append({"url": url, "utc": _utc(), "status": 404, "posted": False})
                continue
            raise Refused(f"{url}: HTTP {e.code}; nothing scored, the score waits") from None
        except OSError as e:
            raise Refused(f"{url}: {e}; nothing scored, the score waits") from None
        if refusal_page(body):
            raise Refused(f"{url}: a server refusal page; nothing scored, the score waits")
        bodies[yr] = body
        records.append({"url": url, "utc": _utc(), "status": 200, "posted": True, "bytes": len(body), "sha256": sha_bytes(body)})
    return bodies, records, missing


def not_posted_readings(missing: list[int]) -> dict:
    """The registered not-posted outcome: M1 ends INSUFFICIENT EVIDENCE (data not published); M2 has no verdict; no
    Montana row is parsed, from any file."""
    return {"actual": None, "result": NOT_POSTED, "not_posted_years": missing,
            "M1_primary": {"result": NOT_POSTED, "why": f"annual state files for {missing} answered HTTP 404 on or after "
                                                        f"{NOT_POSTED_BY.isoformat()}"},
            "M2_state_baseline": {"result": NO_VERDICT}, "montana_rows_parsed": 0}


def score(root: Path = ROOT, *, today: dt.date | None = None, fetch: Callable[[str], bytes] | None = None,
          unlock: Callable[..., dict] | None = None) -> dict:
    """The one score. The shared unlock is called first, before any other check, read or fetch."""
    if unlock is None:
        from pipeline.scoring_unlock import require_scoring_unlock as unlock
    info = unlock(UNLOCK, experiment=EXPERIMENT, allowed_after=ALLOWED_AFTER, root=root)
    probs = binding_problems(root) + scored_once_problems(root)
    today = today or dt.date.today()
    if today < SCORABLE_FROM:
        probs.append(f"not scorable before {SCORABLE_FROM.isoformat()} (the 2031 annual file is not public)")
    if probs:
        raise Refused(f"{EXPERIMENT} score refused, nothing read:\n  " + "\n  ".join(probs))
    archive_off()
    fc = _read(root, FORECAST)
    bodies, records, missing = fetch_outcomes(fetch)
    if missing and today < NOT_POSTED_BY:
        raise Refused(f"{EXPERIMENT}: annual state files for {missing} are not posted (HTTP 404); nothing parsed, the "
                      f"score waits (from {NOT_POSTED_BY.isoformat()} a missing file ends the test as not published)")
    if missing:
        readings = not_posted_readings(missing)
    else:
        rows = {}
        for yr, body in bodies.items():
            row = parse_state_row(body.decode("latin-1"), yr)
            if row is None:
                raise Refused(f"{BPS_STATE.format(year=yr)}: no {STATE_NAME} row; nothing scored, the score waits")
            rows[yr] = row
        readings = evaluate(fc, rows)
    res = {"experiment": EXPERIMENT, "registration": REGISTRATION, "registration_sha256": recorded_registration_sha(root),
           "forecast_sha256": _read(root, LOCK)["forecast_sha256"], "unlock": info, "downloads": records,
           "release_archive": "off (GLASSBOX_ARCHIVE=0)", "readings": readings, "scored_utc": _utc(),
           "never": "scored once; never rerun or rescored; no model value is chosen from it (D-374)"}
    (root / RESULT).parent.mkdir(parents=True, exist_ok=True)
    (root / RESULT).write_text(json.dumps(res, indent=1) + "\n")
    return res


# ---------------------------------------------------------------------------------------------------------------- CLI

def lock_cmd(root: Path, production: str, duplex: str, freeze_tag: str) -> str:
    """The one phase 2 command: the lock, then the test record bundle rebuilt (it cites the lock and the registration),
    then every file staged together for the lock commit (made by the operator through the hooks)."""
    files = make_lock(root, Path(production), Path(duplex), freeze_tag)
    b = subprocess.run(["node", SCORECARD_BUILD], cwd=root, capture_output=True, text=True)
    if b.returncode != 0:
        raise Refused(f"the lock files are written but the test record bundle did not rebuild:\n{b.stdout}{b.stderr}")
    if _git(root, "add", "--", *files, SCORECARD).returncode != 0:
        raise Refused("the lock files are written but could not be staged")
    return _read(root, LOCK)["forecast_sha256"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pipeline.montana_score", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("lock", help="phase 2, at the product freeze, once: the forecast, run copies, data manifest and lock record")
    f.add_argument("--production", required=True)
    f.add_argument("--duplex", required=True)
    f.add_argument("--freeze-tag", required=True)
    sub.add_parser("score", help="the one score (from 2032-06-01, after the unlock)")
    sub.add_parser("check", help="the plan and any binding problem; reads no outcome")
    a = ap.parse_args(argv)
    if a.cmd == "lock":
        try:
            fsha = lock_cmd(ROOT, a.production, a.duplex, a.freeze_tag)
        except PermissionError as e:
            print(e)
            return 1
        print(f"{fsha}  {FORECAST}")
        return 0
    if a.cmd == "score":
        try:
            r = score()
        except PermissionError as e:
            print(e)
            return 1
        print(f"{EXPERIMENT}: {r['readings']['result']} (actual {r['readings']['actual']}); written {RESULT}")
        return 0
    reg = _read(ROOT, REGISTRATION)
    print(f"{EXPERIMENT}: window {reg['window']['years']}, scorable from {SCORABLE_FROM.isoformat()}")
    for p in binding_problems(ROOT):
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
