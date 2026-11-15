"""E-196: the sealed Spokane tuning case (spokane_boca_2022) scored once against freeze-5 (D-374, D-377, D-418, D-419).

Registration: validation/registrations/e196_registration.json, with its SHA-256 recorded beside it in
validation/registrations/e196_registration.sha256 (sha256sum format). Where this file and the registration differ, the
registration governs.

What:   check     the registration guard and the scored-once check only (prints problems; reads no case or outcome
                  material).
        score     the one scoring run: `uv run --frozen python -m pipeline.spokane_score score`. In order, refusing at
                  the first failure, and nothing sealed is read before step 4:
                  1. the registration guard (registration_problems): the registration and its SHA-256 record are
                     committed, unchanged and pushed to origin, the SHA-256 matches, and the frozen paths equal the
                     freeze-5 tag's; the scored-once check: no forecast record or result now or in history (after a
                     fetch of origin);
                  2. the shared scoring unlock (pipeline.scoring_unlock: G-F, G-G, the registration's scoring branches,
                     a clean tree) and the review record bound to this registration's SHA-256 (review_binding_problems);
                  3. preflight: every data/processed table the forecast reads equals its registered SHA-256
                     (inputs_problems), and the guard files the forecast path reads are in place (guard_file_problems;
                     a missing one would make pipeline.crossval treat the lock as empty, so the run refuses instead);
                  4. the forecast, from the registration's case block: as-of inputs (pipeline.retrocast build, as of the
                     registered date, into outputs/e196/asof), the city refit (into validation/accuracy/e196/refit/<case>,
                     no overlay), the freeze-5 run (cli/run.ts; production settings and the registered model code hash
                     checked). D-420: the download cache is cleared first, every download record (build and refit pool,
                     through pipeline.retrocast.FETCH_LOG) goes into the forecast record and a cached one refuses, the
                     pinned inputs are checked again after the run, and the Node and Python versions and the installed
                     packages are checked and recorded. The forecast record is committed and pushed. That commit is the
                     start marker: from here the case is spent. With --stop-after-marker the run ends here (step 1 of
                     2); after Paul has the forecast record's SHA-256, `score --resume` is step 2;
                  5. the outcome, only now, through pipeline.retrocast_outcomes.place_units_2_4 (sealing exception D-418;
                     its gate, require_outcome_gate, re-checks steps 1 and 2 and the pushed forecast record); region
                     files are held in memory and every other place's row is discarded unread;
                  6. the registered pass rule (D-083's four conditions) and the report-only readings; the result is
                     written, committed and pushed. A failure in steps 5 or 6 before the result is written is recorded
                     and pushed as a stopped result; a result written but not committed or pushed is finished by
                     `finish` as it is, never recomputed (D-344).
        score --resume  the one resumable state (D-419): the forecast record committed (pushed or not), bound to this
                  registration's SHA-256, of this mode (stub or not) and model code, and no result now or in history.
                  It pushes the forecast commit if needed and continues at step 5. Any other state refuses.
        finish    a result file already written by `score`: commit it if needed and push it, unchanged (D-344).
        dry-run   guard G-F in a throwaway clone with its own bare remote, the branch f5/spokane tracking
                  origin/f5/spokane, the hooks, and a dummy review record and unlock that exist only there. The clone is
                  sparse: the sealed paths (validation/retrocasts/, validation/locked_test_set.json,
                  validation/sealed_county_years.json, validation/fresh_adu/) are never checked out, and data/asof and
                  data/partc_parcels are removed (rm -rf, nothing listed). The real score is shown refusing at its
                  preflight there; the scoring path then runs on synthetic inputs (--stub): a synthetic run file and
                  West-region place files whose other places' rows carry poison. It stops once after the start marker
                  and is resumed, then refuses a second run.
Usage:  uv run --frozen python -m pipeline.spokane_score check | score [--resume] [--stub FILE] | finish
        | dry-run --registration FILE [--keep]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EXPERIMENT = "E-196"
DECISION = "D-418"
CASE_ID = "spokane_boca_2022"
REGISTRATION = "validation/registrations/e196_registration.json"
REGISTRATION_SHA = "validation/registrations/e196_registration.sha256"
UNLOCK = "validation/accuracy/e196_scoring_unlock.json"
FORECAST = "validation/accuracy/e196/forecast.json"
RESULT = "validation/accuracy/e196/result.json"
DRY_RUN = "validation/accuracy/e196/dry_run.json"
SYNTHETIC = "validation/accuracy/e196/dry_run/synthetic_inputs.json"
SYNTHETIC_CACHED = "validation/accuracy/e196/dry_run/synthetic_cached.json"  # a download record reused from the cache
SYNTHETIC_FAULT = "validation/accuracy/e196/dry_run/synthetic_fault.json"  # an untracked file appears after the marker
REFIT_DIR = f"validation/accuracy/e196/refit/{CASE_ID}"
REFIT_FILES = ("baseline_range_errors.json", "place_2_4_range_errors.json")
SEALED_LOG = f"validation/retrocasts/{CASE_ID}/sealed_row_filter_log.jsonl"
ALLOWED_AFTER = (FORECAST, RESULT, SEALED_LOG, *(f"{REFIT_DIR}/{f}" for f in REFIT_FILES))
ASOF_DIR, RAW_DIR, RUN_DIR = "outputs/e196/asof", "outputs/e196/raw_asof", "outputs/e196/run"
# Files the forecast path itself reads at scoring (pipeline.crossval, cli/baseline-backtest.ts, cli/run.ts). Only their
# presence is checked here (a stat), at scoring, after the unlock; nothing else in this module opens them.
GUARD_FILES = ("validation/locked_test_set.json", "validation/sealed_county_years.json", "validation/retrocasts/fresh_cases.json")
SEALED_PATHS = ("validation/retrocasts", "validation/locked_test_set.json", "validation/sealed_county_years.json",
                "validation/fresh_adu", "data/asof", "data/partc_parcels")
DRY_BRANCH = "f5/spokane"
COMMAND = "uv run --frozen python -m pipeline.spokane_score score"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _git(root: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)


def _tracked_unchanged(root: Path, rel: str) -> bool:
    return (_git(root, "ls-files", "--error-unmatch", "--", rel).returncode == 0
            and _git(root, "diff", "--quiet", "HEAD", "--", rel).returncode == 0
            and _git(root, "diff", "--quiet", "--cached", "--", rel).returncode == 0)


def _on_origin(root: Path, commit: str) -> bool:
    """A branch of the remote named origin contains the commit (other remotes do not count)."""
    refs = _git(root, "branch", "-r", "--contains", commit).stdout.split("\n")
    return any(r.strip().startswith("origin/") for r in refs)


def _pushed(root: Path, rel: str) -> str | None:
    """The commit that last touched `rel`, if a branch of origin contains it."""
    c = _git(root, "log", "-1", "--format=%H", "--", rel).stdout.strip()
    return c if c and _on_origin(root, c) else None


def _in_history(root: Path, rel: str) -> bool:
    return bool(_git(root, "log", "--all", "--format=%H", "--", rel).stdout.strip())


def _read(root: Path, rel: str) -> dict:
    try:
        d = json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


# --------------------------------------------------------------------------------------------- the registration guard


def registration_problems(root: Path = ROOT) -> list[str]:
    """Every reason the registration may not be used to score (empty list: it may). Reads only the registration and
    its SHA-256 record, and git."""
    reg_p, sha_p = root / REGISTRATION, root / REGISTRATION_SHA
    if not reg_p.is_file():
        return [f"{REGISTRATION} does not exist"]
    out: list[str] = []
    if not _tracked_unchanged(root, REGISTRATION):
        out.append(f"{REGISTRATION} is not committed, or differs from HEAD")
    if not sha_p.is_file():
        out.append(f"{REGISTRATION_SHA} (the recorded SHA-256) does not exist")
    else:
        if not _tracked_unchanged(root, REGISTRATION_SHA):
            out.append(f"{REGISTRATION_SHA} is not committed, or differs from HEAD")
        m = re.fullmatch(r"([0-9a-f]{64})  (\S+)\n", sha_p.read_text(encoding="utf-8"))
        if not m or m.group(2) != REGISTRATION:
            out.append(f"{REGISTRATION_SHA} must hold one line '<sha256>  {REGISTRATION}' (sha256sum format)")
        elif m.group(1) != sha(reg_p):
            out.append(f"the SHA-256 of {REGISTRATION} is not the value recorded in {REGISTRATION_SHA}")
    for rel in (REGISTRATION, REGISTRATION_SHA):
        if (root / rel).is_file() and not _pushed(root, rel):
            out.append(f"the commit holding {rel} is on no branch of origin (push it first)")
    reg = _read(root, REGISTRATION)
    if reg.get("experiment") != EXPERIMENT or (reg.get("case") or {}).get("id") != CASE_ID:
        return out + [f"{REGISTRATION} does not register {EXPERIMENT} for {CASE_ID}"]
    if str(reg.get("status", "")).upper().startswith("DRAFT"):
        out.append(f"{REGISTRATION} is a draft; a draft is never scored")
    if (reg.get("scoring") or {}).get("command") != COMMAND:
        out.append(f"the registration's scoring command is not {COMMAND!r}")
    fz = reg.get("freeze") or {}
    tag, commit, paths = fz.get("tag"), str(fz.get("commit", "")), fz.get("frozen_paths")
    if not (tag and re.fullmatch(r"[0-9a-f]{40}", commit) and isinstance(paths, list) and paths):
        out.append("the registration's freeze block needs tag, a 40-hex commit and frozen_paths")
    else:
        if _git(root, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}").stdout.strip() != commit:
            out.append(f"tag {tag} does not name commit {commit[:12]}")
        if _git(root, "merge-base", "--is-ancestor", commit, "HEAD").returncode != 0:
            out.append(f"{tag} ({commit[:12]}) is not in this history")
        elif _git(root, "diff", "--quiet", commit, "HEAD", "--", *paths).returncode != 0:
            out.append(f"the model code differs from {tag} in {paths} (the score is of {tag} only)")
    return out


def scored_once_problems(root: Path = ROOT, stage: str = "before") -> list[str]:
    """Scored once. Before the run: neither the forecast record nor the result exists, now or in history. At the
    outcome (stage "outcome"): the forecast record is committed, unchanged and pushed to origin, and the result does
    not exist, now or in history."""
    out: list[str] = []
    if stage == "before":
        for rel in (FORECAST, RESULT):
            if (root / rel).exists() or _in_history(root, rel):
                out.append(f"{rel} exists or existed: {EXPERIMENT} is scored once and never again"
                           + (" (a committed forecast with no result resumes with `score --resume`)" if rel == FORECAST else ""))
        return out
    if stage != "outcome":
        raise ValueError(stage)
    if not (root / FORECAST).is_file() or not _tracked_unchanged(root, FORECAST) or not _pushed(root, FORECAST):
        out.append(f"{FORECAST} must be committed, unchanged and pushed to origin before any outcome is read")
    if (root / RESULT).exists() or _in_history(root, RESULT):
        out.append(f"{RESULT} exists or existed: {EXPERIMENT} is scored once and never again")
    return out


def forecast_binding_problems(root: Path = ROOT) -> list[str]:
    """The forecast record binds this registration's SHA-256 and model code hash, and a stub record is accepted only
    inside the dry run's throwaway clone."""
    rec, reg = _read(root, FORECAST), _read(root, REGISTRATION)
    out = []
    if not rec:
        return [f"{FORECAST} is missing or not JSON"]
    if not (root / REGISTRATION).is_file() or rec.get("registration_sha256") != sha(root / REGISTRATION):
        out.append(f"{FORECAST} does not bind the registration's SHA-256")
    if rec.get("model_code_sha256") != (reg.get("freeze") or {}).get("model_code_sha256"):
        out.append(f"{FORECAST} model code {rec.get('model_code_sha256')!r} is not the registration's")
    if rec.get("stub") is not False and stub_origin_problem(root):
        out.append(f"{FORECAST} is a stub (or does not say) and this is not the dry run's clone")
    return out


def review_binding_problems(root: Path = ROOT) -> list[str]:
    """D-419: the unlock and the G-G review record of its scoring commit both carry this registration's SHA-256."""
    unlock = _read(root, UNLOCK)
    reg_sha = sha(root / REGISTRATION) if (root / REGISTRATION).is_file() else None
    out = []
    if unlock.get("registration_sha256") != reg_sha:
        out.append(f"{UNLOCK} does not carry the registration's SHA-256")
    commit = str(unlock.get("scoring_commit", ""))
    review = _read(root, f"validation/reviews/{commit}.json") if re.fullmatch(r"[0-9a-f]{40}", commit) else {}
    if review.get("registration_sha256") != reg_sha:
        out.append("the G-G review record does not carry the registration's SHA-256 (D-419)")
    return out


def unlock_problems(root: Path = ROOT) -> list[str]:
    from pipeline import scoring_unlock
    return scoring_unlock.unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=ALLOWED_AFTER, root=root) + review_binding_problems(root)


def outcome_gate_problems(root: Path = ROOT) -> list[str]:
    return (registration_problems(root) + scored_once_problems(root, "outcome") + forecast_binding_problems(root)
            + unlock_problems(root))


def require_outcome_gate(root: Path = ROOT) -> None:
    """The outcome gate for the D-418 sealing exception (pipeline/retrocast_outcomes.py _gate): refuses, before any
    outcome byte is fetched, unless the registration guard, the unlock and its review record (bound to this
    registration), and the pushed forecast record (bound to this registration and model code, not a stub outside the
    dry run) all hold."""
    probs = outcome_gate_problems(root)
    if probs:
        raise SystemExit(f"{CASE_ID}: outcomes stay sealed (D-418):\n  " + "\n  ".join(probs))


def resume_problems(root: Path = ROOT, stub: bool = False) -> list[str]:
    """D-419: the only state `score --resume` accepts: the forecast record committed and unchanged, bound to this
    registration and model code, of the same mode (stub or not), and no result now or in history."""
    out = []
    if not (root / FORECAST).is_file() or not _tracked_unchanged(root, FORECAST):
        out.append(f"{FORECAST} is not committed and unchanged: nothing to resume")
    else:
        out += forecast_binding_problems(root)
        if _read(root, FORECAST).get("stub") is not stub:
            out.append(f"{FORECAST} was made in the other mode (stub or not); it resumes only in its own mode")
    if (root / RESULT).exists() or _in_history(root, RESULT):
        out.append(f"{RESULT} exists or existed: {EXPERIMENT} is scored once and never again")
    return out


def inputs_problems(root: Path, reg: dict) -> list[str]:
    """Every data/processed table the forecast reads equals the SHA-256 the registration pins (MAJOR-2 fallback)."""
    pins = (reg.get("inputs_pinned") or {}).get("files")
    if not isinstance(pins, dict) or not pins:
        return ["the registration pins no input tables"]
    return [f"{rel}: missing or not the registered SHA-256" for rel, h in sorted(pins.items())
            if not (root / rel).is_file() or sha(root / rel) != h]


def guard_file_problems(root: Path) -> list[str]:
    return [f"{rel} is not in place: the forecast path reads it, and without it a guard would read as empty; refusing"
            for rel in GUARD_FILES if not (root / rel).is_file()]


def post_marker_problems(root: Path) -> list[str]:
    """D-420: right after the start marker commit, the tree is clean and the forecast record is on origin."""
    out = []
    if _git(root, "status", "--porcelain").stdout.strip():
        out.append("the tree is not clean right after the start marker")
    if not _pushed(root, FORECAST):
        out.append(f"{FORECAST} is not on a branch of origin right after the start marker")
    return out


def download_problems(records: list[dict]) -> list[str]:
    """D-420: every file the build and refit used was downloaded in this run (the cache was cleared first), with its
    size and SHA-256 recorded; a record reused from the cache refuses."""
    if not records:
        return ["no download records: the forecast's downloads cannot be accounted for"]
    out = []
    for r in records:
        if r.get("cached"):
            out.append(f"{r.get('url')}: reused from the cache, not downloaded in this run; refusing (D-420)")
        elif not (isinstance(r.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", r["sha256"]) and isinstance(r.get("bytes"), int)):
            out.append(f"{r.get('url')}: no SHA-256 and size recorded")
    return out


def provenance_downloads(data: Path) -> list[dict]:
    """The download records the as-of build wrote into its provenance (sources[].files)."""
    prov = _read(data, "provenance.json")
    return [f for src in prov.get("sources", []) for f in (src.get("files") or [])]


def installed_lock_problems(root: Path, folder: str = "") -> list[str]:
    """D-420, D-423: the installed JavaScript packages (<folder>node_modules/.package-lock.json) are the ones
    <folder>package-lock.json pins: every installed package at its locked version, and every locked package that is not
    optional installed. Checked for the repository root and for app/."""
    lock = _read(root, f"{folder}package-lock.json").get("packages") or {}
    inst = _read(root, f"{folder}node_modules/.package-lock.json").get("packages") or {}
    if not lock or not inst:
        return [f"{folder}package-lock.json or {folder}node_modules/.package-lock.json is missing"]
    out = [f"{folder}{k}: installed {v.get('version')}, locked {(lock.get(k) or {}).get('version')}"
           for k, v in sorted(inst.items()) if k.startswith("node_modules/") and v.get("version") != (lock.get(k) or {}).get("version")]
    out += [f"{folder}{k}: locked {v.get('version')}, not installed" for k, v in sorted(lock.items())
            if k.startswith("node_modules/") and not v.get("optional") and k not in inst]
    return out


def environment(root: Path) -> dict:
    """D-420: the Node and Python versions the forecast ran on, and the installed-package check."""
    node = subprocess.run(["node", "--version"], cwd=root, capture_output=True, text=True).stdout.strip()
    nvmrc = (root / ".nvmrc").read_text().strip() if (root / ".nvmrc").is_file() else ""
    return {"node": node, "python": sys.version.split()[0], "nvmrc": nvmrc, "installed_packages_problems": installed_lock_problems(root) + installed_lock_problems(root, "app/")}


def environment_problems(env: dict) -> list[str]:
    out = [f"installed packages differ from package-lock.json: {x}" for x in env["installed_packages_problems"]]
    major = env["node"].lstrip("v").split(".")[0]
    if not env["nvmrc"] or major != env["nvmrc"].lstrip("v").split(".")[0]:
        out.append(f"Node {env['node'] or 'not found'} is not the major version .nvmrc names ({env['nvmrc'] or 'none'})")
    return out


# --------------------------------------------------------------------------------------------- forecast and score


def case_of(reg: dict) -> dict:
    """The case definition the harness reads, from the registration's case block (no case file exists, D-118)."""
    c = dict(reg["case"])
    c.pop("notes", None)
    return c


def forecast_record(root: Path, reg: dict, run: dict, last5: dict, tables: dict, refit_files: dict, reproduce: str, stub: bool,
                    downloads: list[dict] | None = None, env: dict | None = None) -> dict:
    """The registered quantities from one freeze-5 run (pipeline.retrocast.extract), before any outcome is read."""
    from pipeline import retrocast as R
    case = case_of(reg)
    fz = reg["freeze"]
    if run.get("reproduce", {}).get("settings", {}).get("status") != "production":
        raise SystemExit("e196: the run is not on production settings (D-252)")
    if run["reproduce"].get("model_code_sha256") != fz["model_code_sha256"]:
        raise SystemExit(f"e196: the run's model code {run['reproduce'].get('model_code_sha256')} is not {fz['tag']}'s {fz['model_code_sha256']}")
    q = R.extract(run, case["forecast"])
    base = R.extract(run, {**case["forecast"], "measure": "baseline_2_4"})
    for x in (q, base):
        if not all(k in x.get("quantiles", {}) for k in ("p25", "p75")) or not x["p10"] <= x["p50"] <= x["p90"]:
            raise SystemExit("e196: the run's sub-window figures lack the quantiles the registration scores (p10, p25, p50, p75, p90)")
    s24 = run["place"]["structure_2_4"]
    return {
        "experiment": EXPERIMENT, "decision": DECISION, "case_id": CASE_ID, "stub": stub,
        "what": "the freeze-5 forecast of the registered quantity, computed and pushed before any outcome row is read; the start marker of the one scoring run",
        "registration": REGISTRATION, "registration_sha256": sha(root / REGISTRATION),
        **R.directional_label(case["forecast"]), "forecast_quantity": case["forecast"], "forecast_years": run.get("forecast_years"),
        "forecast_80pct": {k: q[k] for k in ("p10", "p50", "p90")}, "forecast_quantiles": q["quantiles"],
        "benchmarks": {
            "no_reform_baseline_median": {"value": base["p50"], "what": "the model's no-reform city baseline median over the same years, same draws"},
            "last5_average_x_years": last5,
            "no_reform_baseline_distribution": {"quantiles": {k: base[k] for k in ("p10", "p50", "p90")},
                                                "what": "the model's full no-reform city baseline 80% range over the same years, same draws, scored as a range"},
        },
        "reported_not_scored": {"with_reform_five_year_total": s24.get("with_reform_five_year_total"),
                                "baseline_five_year_total": s24.get("baseline_five_year_total"),
                                "missing_middle_gross_units_added_2023_2025": (s24.get("score_years") or {}).get("missing_middle_gross_units_added")},
        "run_id": run.get("run_id"), "settings_status": "production", "model_code_sha256": run["reproduce"]["model_code_sha256"],
        "input_tables_sha256": tables, "refit_files_sha256": refit_files, "reproduce": reproduce,
        "downloads": [{k: r.get(k) for k in ("key", "url", "bytes", "sha256")} for r in (downloads or [])],
        "inputs_pinned_checked": "every data/processed table in the registration's inputs_pinned equal to its SHA-256 before and after the run",
        "environment": env or {},
        "computed_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def evaluate(reg: dict, fc: dict, actual: float) -> dict:
    """The registered pass rule (D-083's four conditions, on the values as pipeline.retrocast.apply_fresh_rule rounds
    them) and the report-only readings."""
    from pipeline import protocol_v2 as P
    from pipeline import retrocast as R
    rule = reg["test"]["pass_rule"]
    f, q = fc["forecast_80pct"], fc["forecast_quantiles"]
    d083 = R.apply_fresh_rule(rule, f, fc["benchmarks"], actual)
    levels = {0.1: f["p10"], 0.25: q["p25"], 0.5: f["p50"], 0.75: q["p75"], 0.9: f["p90"]}
    return {"result": "PASS" if d083["verdict"] == "pass" else "FAIL", "actual": actual,
            "inside_80pct": f["p10"] <= actual <= f["p90"], "inside_50pct": q["p25"] <= actual <= q["p75"],
            "log_error": round(math.log((actual + 1) / (f["p50"] + 1)), 4), "d083": d083,
            "report_only": {"wis_log_protocol_v2": P.wis(actual, levels), "note": "protocol v2 weighted interval score on log(units + 1), median and the 50% and 80% ranges; reported beside, report only (one held-out episode is below every v2 minimum)"}}


def _branches(root: Path) -> list:
    return (_read(root, REGISTRATION).get("scoring") or {}).get("branches") or []


def push_target(root: Path) -> str:
    """The branch of origin this checkout pushes to: its upstream, which must be a registered pair and never main or
    phase3/cross-validation (D-419). Refuses otherwise, before anything is committed."""
    from pipeline.scoring_unlock import branch_problems
    local = _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip()
    up = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    upstream = up.stdout.strip() if up.returncode == 0 else ""
    probs = branch_problems(local, upstream, _branches(root))
    if not upstream.startswith("origin/"):
        probs.append(f"the upstream {upstream or 'nothing'!r} is not a branch of origin")
    if probs:
        raise SystemExit("e196: refused before committing:\n  " + "\n  ".join(probs))
    return upstream.split("/", 1)[1]


def _push(root: Path) -> None:
    target = push_target(root)
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    p = _git(root, "push", "-q", "origin", f"HEAD:refs/heads/{target}")
    if p.returncode:
        raise SystemExit(f"e196: push of {head} failed; re-push it as it is (D-344), never recompute\n{p.stderr[-2000:]}")


def commit_push(root: Path, files: list[str], msg: str) -> str:
    push_target(root)  # refuses on main, phase3/cross-validation or an unregistered branch, before committing
    if _git(root, "add", "--", *files).returncode:
        raise SystemExit(f"e196: git add {files} failed; nothing further done")
    coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"
    c = subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", f"{msg}\n\n{coauthor}\n"], capture_output=True, text=True)
    if c.returncode:
        raise SystemExit(f"e196: commit failed; nothing further done\n{(c.stdout + c.stderr)[-2000:]}")
    _push(root)
    return _git(root, "rev-parse", "HEAD").stdout.strip()


def _ai_log_row(root: Path, what: str) -> None:
    log = root / "docs/AI-USE-LOG.md"
    text = log.read_text(encoding="utf-8")
    log.write_text(text + ("" if text.endswith("\n") else "\n")
                   + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | {what} | {COMMAND} |\n", encoding="utf-8")


def stub_origin_problem(root: Path) -> str | None:
    o = _git(root, "remote", "get-url", "origin").stdout.strip()
    p = Path(o)
    tmp = Path(tempfile.gettempdir()).resolve()
    if not o or "://" in o or not p.is_dir():
        return f"origin {o!r} is not a local folder"
    p = p.resolve()
    if p.name != "remote.git" or not p.parent.name.startswith("e196-dry-run-") or tmp not in p.parents:
        return f"origin {p} is not the dry run's bare repository"
    return None


def _use_stub(root: Path, stub: dict) -> None:
    """Dry run only (refused outside its throwaway clone): synthetic seals and in-memory region files replace the
    seal list and the download, so the real outcome loader runs on synthetic rows; its read log goes to outputs/, so
    the dry run writes nothing under a sealed folder."""
    from pipeline import retrocast as R
    from pipeline import retrocast_outcomes as O
    R.CASE_OUT = root / "outputs/e196/dry_run_case_out"
    files = {int(y): t.encode("latin-1") for y, t in stub["region_files"].items()}
    R.unscored_seals = lambda: list(stub["seals"])
    R.sealed_places = lambda: list(stub["seals"])
    O._fetch_bytes = lambda url: files[int(url.rsplit("/", 1)[1][2:6])]


def _forecast_real(root: Path, reg: dict) -> tuple[dict, dict, dict, dict, str, list[dict]]:
    from pipeline import retrocast as R
    from pipeline.override_settings import refuse as refuse_override
    R.ASOF_ROOT, R.RAW_ROOT = root / ASOF_DIR, root / RAW_DIR
    for d in (ASOF_DIR, RAW_DIR):  # D-420: no file from an earlier attempt is reused; every input is downloaded now
        shutil.rmtree(root / d, ignore_errors=True)
    case = case_of(reg)
    R.FETCH_LOG = []  # every record of the build and the refit pool, downloaded or cached
    try:
        data = R.build(CASE_ID, case)
        dest = root / REFIT_DIR
        if dest.exists():
            shutil.rmtree(dest)
        R.refit(CASE_ID, case, dest)
        downloads = list(R.FETCH_LOG)
    finally:
        R.FETCH_LOG = None
    logged = {(r.get("url"), r.get("sha256")) for r in downloads}
    missing = [f.get("url") for f in provenance_downloads(data) if (f.get("url"), f.get("sha256")) not in logged]
    if missing:
        raise SystemExit(f"e196: the as-of provenance lists downloads the run did not log: {missing[:3]} (refused before the start marker)")
    run_dir = root / RUN_DIR
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)
    cmd = R.run_command(case, data, run_dir, dest)  # no --fresh-without-adu: a tuning case (cli/fresh-no-adu.ts)
    p = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if p.returncode not in (0, 2):  # 2 = napkin check outside its band (reported, not fatal)
        raise SystemExit(f"e196: the freeze-5 run failed before the start marker (nothing read, case unspent):\n{(p.stderr or p.stdout)[-3000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    refuse_override(run, "registered")
    man = json.loads((data / "asof_manifest.json").read_text())
    tables = {k: t["sha256"] for k, t in man["tables"].items()}
    refit_files = {f.name: sha(f) for f in sorted(dest.glob("*.json"))}
    last5 = R.last5_average(case, data, case["forecast"]["years"][1] - case["forecast"]["years"][0] + 1)
    return run, last5, tables, refit_files, " ".join(cmd), downloads


def _stub_forecast(root: Path, stub: dict) -> tuple[dict, dict, dict, dict, str, list[dict]]:
    dest = root / REFIT_DIR
    dest.mkdir(parents=True, exist_ok=True)
    for f in REFIT_FILES:  # synthetic refit files, so the marker commit carries the same paths as the real one
        (dest / f).write_text(json.dumps({"what": "SYNTHETIC refit file for the dry run", "by_type": {}}) + "\n")
    return stub["run"], stub["last5_average_x_years"], {"stub": "synthetic"}, {f: sha(dest / f) for f in REFIT_FILES}, "stub", stub["downloads"]


def _outcome_and_result(root: Path, reg: dict, fc: dict, info: dict, stub: bool) -> dict:
    """Steps 5 and 6. Any failure before the result is written is recorded and pushed as a stopped result; a result
    already written is never overwritten or recomputed (finish pushes it as it is, D-344)."""
    from pipeline import retrocast_outcomes as O
    marker = _git(root, "log", "-1", "--format=%H", "--", FORECAST).stdout.strip()
    gate = outcome_gate_problems(root)  # D-420: a gate refusal reads nothing and writes nothing; the case stays resumable
    if gate:
        raise SystemExit("e196 score: refused before any outcome read; no result written; the case stays resumable (score --resume):\n  "
                         + "\n  ".join(gate))
    try:
        loaded = O.place_units_2_4(case_of(reg))  # the gate (require_outcome_gate) runs first, inside the loader
        out = evaluate(reg, fc, loaded["value"])
        res = {"experiment": EXPERIMENT, "decision": DECISION, "case_id": CASE_ID, "stub": stub, "start_marker": {"commit": marker},
               "unlock": info, "release_archive": "off", "registration_sha256": fc["registration_sha256"],
               "outcome_notes": {k: v for k, v in loaded.items() if k != "value"},
               **({"score_label": fc["score_label"]} if fc.get("score_label") else {}), "readings": out,
               "scored_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               "never": "rescored, retuned on, or used to choose any model value (D-374)"}
        (root / RESULT).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
        _ai_log_row(root, f"{EXPERIMENT} scored once: {out['result']}")
        commit_push(root, [RESULT, "docs/AI-USE-LOG.md", *([SEALED_LOG] if (root / SEALED_LOG).exists() else [])],
                    f"{EXPERIMENT} scored once{' (stub)' if stub else ''}: {out['result']} ({DECISION})")
        return res
    except BaseException as e:
        if (root / RESULT).exists():
            print(f"e196: the result is written but its commit or push stopped ({type(e).__name__}); run `finish` to push it as it is (D-344)", file=sys.stderr)
            raise
        (root / RESULT).write_text(json.dumps({"experiment": EXPERIMENT, "stub": stub, "start_marker": {"commit": marker}, "unlock": info,
                                               "stopped": f"{type(e).__name__}: {e}"[:500], "readings": None}, indent=1) + "\n")
        _ai_log_row(root, f"{EXPERIMENT} stopped after the start marker; scored once, not rerun")
        commit_push(root, [RESULT, "docs/AI-USE-LOG.md", *([SEALED_LOG] if (root / SEALED_LOG).exists() else [])],
                    f"{EXPERIMENT} stopped after the start marker ({type(e).__name__}); scored once, not rerun")
        raise


def score_cmd(root: Path, stub_path: str | None, resume: bool = False, stop_after_marker: bool = False) -> dict | None:
    """The one scoring run (module docstring, steps 1 to 6), or its resumption. With stop_after_marker (D-420), the
    run ends once the forecast record is committed and pushed: nothing is read; `score --resume` continues later."""
    from pipeline import scoring_unlock
    stub = None
    if stub_path:
        if why := stub_origin_problem(root):
            raise SystemExit(f"e196 score: refused: --stub runs only inside the dry run's throwaway clone ({why})")
        stub = json.loads(Path(stub_path).read_text())
    if resume and stop_after_marker:
        raise SystemExit("e196 score: refused: --resume and --stop-after-marker are two separate steps")
    if _git(root, "fetch", "-q", "origin").returncode:
        raise SystemExit("e196 score: refused: git fetch origin failed, so the scored-once check cannot be trusted")
    probs = registration_problems(root) + (resume_problems(root, bool(stub)) if resume else scored_once_problems(root, "before"))
    probs += unlock_problems(root)
    if probs:
        raise SystemExit("e196 score: refused:\n  " + "\n  ".join(probs))
    info = scoring_unlock.require_scoring_unlock(UNLOCK, experiment=EXPERIMENT, allowed_after=ALLOWED_AFTER, root=root)
    os.environ.update({"GLASSBOX_ARCHIVE": "0"})  # set, never required: the release archive is off for the run
    from pipeline import release_archive
    if release_archive.enabled():
        raise SystemExit("e196 score: refused: the release archive is not off")
    reg = _read(root, REGISTRATION)
    if stub:
        _use_stub(root, stub)
    if resume:
        if not _pushed(root, FORECAST):
            _push(root)
        fc = _read(root, FORECAST)
    else:
        env = environment(root)
        pre = inputs_problems(root, reg) + ([] if stub else guard_file_problems(root) + environment_problems(env))
        if pre:
            raise SystemExit("e196 score: refused at the preflight (nothing read, case unspent):\n  " + "\n  ".join(pre))
        try:
            run, last5, tables, refit_files, reproduce, downloads = _stub_forecast(root, stub) if stub else _forecast_real(root, reg)
            post = download_problems(downloads) + inputs_problems(root, reg)  # data/processed is linked: checked again
            if post:
                raise SystemExit("e196 score: refused before the start marker (nothing read, case unspent):\n  " + "\n  ".join(post))
            fc = forecast_record(root, reg, run, last5, tables, refit_files, reproduce, bool(stub), downloads, env)
        except BaseException:
            if not _in_history(root, f"{REFIT_DIR}/{REFIT_FILES[0]}"):
                shutil.rmtree(root / REFIT_DIR, ignore_errors=True)  # never committed: leave the tree as it was
            raise
        fc["unlock"] = info
        (root / FORECAST).parent.mkdir(parents=True, exist_ok=True)
        (root / FORECAST).write_text(json.dumps(fc, indent=1, ensure_ascii=False) + "\n")
        _ai_log_row(root, f"{EXPERIMENT} start marker: the freeze-5 forecast record, pushed before any outcome row is read")
        commit_push(root, [FORECAST, "docs/AI-USE-LOG.md", REFIT_DIR],
                    f"{EXPERIMENT} start marker: the freeze-5 forecast of {CASE_ID}, pushed before any outcome is read (scored once, {DECISION})")
        after = post_marker_problems(root)
        if after:
            raise SystemExit("e196 score: stopped right after the start marker, before any outcome read (score --resume once fixed):\n  " + "\n  ".join(after))
        if stop_after_marker:
            print(f"{EXPERIMENT}: stopped after the start marker (nothing read). Email Paul the forecast record's SHA-256 "
                  f"{sha(root / FORECAST)} ({FORECAST}); then run `score --resume`.")
            return None
    if stub and stub.get("fault") == "untracked_after_marker":  # dry run only: shows the gate refusing before the try
        (root / "e196_dry_run_fault.txt").write_text("fault\n")
    return _outcome_and_result(root, reg, fc, info, bool(stub))


def finish_cmd(root: Path) -> str:
    """D-344: a result already written is committed if needed and pushed, unchanged; never recomputed."""
    if not (root / RESULT).is_file():
        raise SystemExit(f"e196 finish: refused: {RESULT} does not exist (nothing to finish)")
    if not _tracked_unchanged(root, RESULT):
        _ai_log_row(root, f"{EXPERIMENT} result pushed as written (D-344)")
        return commit_push(root, [RESULT, "docs/AI-USE-LOG.md", *([SEALED_LOG] if (root / SEALED_LOG).exists() else [])],
                           f"{EXPERIMENT} result committed and pushed as written (D-344)")
    _push(root)
    return _git(root, "rev-parse", "HEAD").stdout.strip()


# --------------------------------------------------------------------------------------------- synthetic inputs and dry run


def _region_line(y: int, st: str, bid: str, fips: str, name: str, u1: int, u2: int, u34: int, poison: str | None) -> str:
    vals = [1, u1, 1, 1, u2, 1, 1, u34, 1, 0, 0, 0] * 2
    m = ",".join([poison] * 24 if poison else [str(x) for x in vals])
    return f"{y},{st},{bid},063,0070,{fips} ,00000 ,1 ,1,1, , ,1,4,9,12,{'POISONNAME' if poison else name},{m}"


def synthetic() -> dict:
    """SYNTHETIC inputs for the dry run: a run file shaped like cli/run.ts output for a city 2-4 unit sub-window, a
    last-five-years benchmark, seals and West-region place files for 2023 to 2025 in which every row but the case
    place's carries poison (a parse of it would raise). Not a measurement; no value comes from any real file."""
    head = ("Survey,State,6-Digit,County,Census Place,FIPS Place,FIPS MCD,Pop,CSA,CBSA,Footnote,Central,Zip,Region,Division,"
            "Number of,Place,,1-unit\nDate,Code\n\n")
    files = {}
    for y in (2023, 2024, 2025):
        rows = [_region_line(y, "53", "000200", "67000", "Synthetic city", 50, 10 + y % 7, 20 + y % 5, None),
                _region_line(y, "30", "000300", "06550", "Synthetic sealed", 9, 9, 9, "POISON"),
                _region_line(y, "41", "000400", "64900", "Synthetic other", 9, 9, 9, "POISON")]
        files[str(y)] = head + "\n".join(rows) + "\n"

    def q(p10, p25, p50, p75, p90):
        return {"p10": p10, "p50": p50, "p90": p90, "quantiles": {"p05": p10 - 5, "p10": p10, "p25": p25, "p50": p50, "p75": p75, "p90": p90, "p95": p90 + 20}}
    run = {"run_id": "synthetic", "forecast_years": [2023, 2024, 2025, 2026, 2027],
           "reproduce": {"settings": {"status": "production"}, "model_code_sha256": "SYNTHETIC"},
           "place": {"structure_2_4": {"score_years": {"years": [2023, 2025], "label": "directional", "baseline": q(40, 60, 80, 105, 140),
                                                       "with_reform_total": q(60, 85, 110, 150, 210), "missing_middle_gross_units_added": q(5, 15, 30, 45, 70)},
                                       "with_reform_five_year_total": q(100, 150, 190, 250, 360), "baseline_five_year_total": q(70, 100, 130, 170, 230)}}}
    return {"what": "SYNTHETIC inputs for the E-196 dry run; not a measurement", "run": run,
            "last5_average_x_years": {"value": 90.0, "what": "synthetic"},
            "seals": [{"case_id": CASE_ID, "geoid": "5367000", "first_sealed_year": 2022}, {"case_id": "synthetic_state_seal", "state": "30", "first_sealed_year": 2024}],
            "downloads": [{"key": "synthetic", "url": f"https://www2.census.gov/synthetic/{n}.txt", "bytes": 10 + n,
                           "sha256": hashlib.sha256(f"synthetic {n}".encode()).hexdigest()} for n in range(3)],
            "region_files": files, "expected_actual": sum(10 + y % 7 + 20 + y % 5 for y in (2023, 2024, 2025))}


def dry_run(root: Path, registration: Path, keep: bool = False) -> dict:
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise SystemExit("e196 dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    tmp = Path(tempfile.mkdtemp(prefix="e196-dry-run-"))
    steps: list[dict] = []
    coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": ok, **({"detail": detail[-400:]} if detail else {})})
        if not ok:
            raise SystemExit(f"e196 dry-run: step {name} failed\n{detail[-3000:]}")

    def run(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.spokane_score", *args], cwd=clone, capture_output=True, text=True, env=env)

    def commit(files: list[str], msg: str) -> subprocess.CompletedProcess:
        _git(clone, "add", "--", *files)
        return subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", f"{msg}\n\n{coauthor}\n"], capture_output=True, text=True)
    try:
        bare, clone = tmp / "remote.git", tmp / "clone"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", "--no-checkout", str(root), str(clone)], check=True, capture_output=True)
        # Sparse: the sealed paths are never written to the clone's working tree; ignored sealed folders are removed.
        _git(clone, "sparse-checkout", "set", "--no-cone", "/*", "!/validation/retrocasts/", "!/validation/locked_test_set.json",
             "!/validation/sealed_county_years.json", "!/validation/fresh_adu/")
        _git(clone, "checkout", "-q", "-B", DRY_BRANCH, head)
        for rel in SEALED_PATHS:
            subprocess.run(["rm", "-rf", str(clone / rel)], check=True)
        for link in (".venv", "node_modules", "app/node_modules", "data/processed"):
            if (root / link).exists() and not ((clone / link).exists() or (clone / link).is_symlink()):
                (clone / link).parent.mkdir(parents=True, exist_ok=True)
                os.symlink((root / link).resolve(), clone / link)
        with (clone / ".git/info/exclude").open("a") as f:  # a linked .venv is a symlink, which .gitignore's ".venv/" misses
            f.write(".venv\n")
        _git(clone, "remote", "set-url", "origin", str(bare))
        _git(clone, "config", "core.hooksPath", ".githooks")
        ok = all(_git(clone, *a).returncode == 0 for a in (("push", "-q", "origin", f"{head}:refs/heads/{DRY_BRANCH}"), ("fetch", "-q", "origin"),
                                                           ("branch", "-q", f"--set-upstream-to=origin/{DRY_BRANCH}", DRY_BRANCH)))
        step("sparse clone without the sealed paths; bare remote; f5/spokane tracks origin/f5/spokane", ok and not any((clone / r).exists() for r in SEALED_PATHS)
             and not _git(clone, "status", "--porcelain").stdout.strip())
        reg = json.loads(registration.read_text())
        reg["guards"]["G-F"]["dry_run_commit"] = head
        reg["freeze"]["model_code_sha256"] = "SYNTHETIC"  # the stub run's hash; the real run must give the registered one
        reg["status"] = "REGISTERED (dry-run clone copy; never in the repository)"
        (clone / REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        (clone / REGISTRATION_SHA).write_text(f"{sha(clone / REGISTRATION)}  {REGISTRATION}\n")
        syn = synthetic()
        (clone / SYNTHETIC).parent.mkdir(parents=True, exist_ok=True)
        (clone / SYNTHETIC).write_text(json.dumps(syn, indent=1) + "\n")
        cached = json.loads(json.dumps(syn))
        cached["downloads"][1]["cached"] = True
        (clone / SYNTHETIC_CACHED).write_text(json.dumps(cached, indent=1) + "\n")
        (clone / SYNTHETIC_FAULT).write_text(json.dumps({**syn, "fault": "untracked_after_marker"}, indent=1) + "\n")
        pre = run("check")
        step("an uncommitted registration (the copy over the clone's committed one) is refused", pre.returncode != 0
             and "not committed, or differs from HEAD" in pre.stdout + pre.stderr, pre.stdout + pre.stderr)
        _ai_log_row(clone, f"{EXPERIMENT} dry run: registration copy and synthetic inputs (throwaway clone; never in the repository)")
        c = commit([REGISTRATION, REGISTRATION_SHA, SYNTHETIC, SYNTHETIC_CACHED, SYNTHETIC_FAULT, "docs/AI-USE-LOG.md"], f"{EXPERIMENT} dry run: registration copy")
        step("commit through the hooks (Rules Gate with gitleaks and the R20 lint) in the sparse clone", c.returncode == 0, c.stdout + c.stderr)
        unpushed = run("check")
        step("the guard refuses a registration on no branch of origin", unpushed.returncode != 0 and "no branch of origin" in unpushed.stdout + unpushed.stderr,
             unpushed.stdout + unpushed.stderr)
        rc = _git(clone, "rev-parse", "HEAD").stdout.strip()
        p = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{DRY_BRANCH}")
        chk = run("check")
        step("push to the bare remote; the registration guard now holds", p.returncode == 0 and chk.returncode == 0, p.stderr + chk.stdout + chk.stderr)
        refused = run("score", "--stub", str(clone / SYNTHETIC))
        step("the scorer refuses without the unlock and review record, and writes nothing",
             refused.returncode != 0 and "refused" in (refused.stdout + refused.stderr).lower() and not (clone / FORECAST).exists(), (refused.stdout + refused.stderr)[-400:])
        reg_sha = sha(clone / REGISTRATION)
        (clone / "validation/reviews").mkdir(parents=True, exist_ok=True)
        (clone / f"validation/reviews/{rc}.json").write_text(json.dumps({"commit": rc, "registration_sha256": reg_sha,
                                                                          "reviewer": "DRY RUN DUMMY (throwaway clone; never in the repository)",
                                                                          "date": dt.date.today().isoformat(), "findings": [], "verdict": "cleared for scoring"}, indent=1) + "\n")
        (clone / UNLOCK).write_text(json.dumps({"experiment": EXPERIMENT, "decision": DECISION, "scoring_commit": rc, "dry_run_commit": head,
                                                "registration": REGISTRATION, "registration_sha256": reg_sha}, indent=1) + "\n")
        _ai_log_row(clone, f"{EXPERIMENT} dry run: G-G review record and scoring unlock (throwaway clone; dummy review)")
        c = commit([f"validation/reviews/{rc}.json", UNLOCK, "docs/AI-USE-LOG.md"], f"{EXPERIMENT} dry run: review record and scoring unlock")
        step("review record (bound to the registration's SHA-256) and unlock commit through the hooks", c.returncode == 0, c.stdout + c.stderr)
        p = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{DRY_BRANCH}")
        after = unlock_problems(clone)
        step("the unlock accepts f5/spokane tracking origin/f5/spokane", p.returncode == 0 and not after, "; ".join(after)[:400])
        env = {k: v for k, v in os.environ.items() if k != "GLASSBOX_ARCHIVE"}
        real = run("score", env=env)
        step("the real score refuses at its preflight in the sparse clone (guard files absent; nothing read, nothing written)",
             real.returncode != 0 and "refused at the preflight" in real.stdout + real.stderr and "fresh_cases.json is not in place" in real.stdout + real.stderr
             and not (clone / FORECAST).exists() and not _git(clone, "status", "--porcelain").stdout.strip(), (real.stdout + real.stderr)[-400:])
        clean = lambda: not _git(clone, "status", "--porcelain").stdout.strip()
        cr = run("score", "--stub", str(clone / SYNTHETIC_CACHED), env=env)
        step("a download record reused from the cache refuses before the start marker; nothing written, tree clean",
             cr.returncode != 0 and "reused from the cache" in cr.stdout + cr.stderr and not (clone / FORECAST).exists() and clean()
             and not _in_history(clone, FORECAST), (cr.stdout + cr.stderr)[-400:])
        s1 = run("score", "--stop-after-marker", "--stub", str(clone / SYNTHETIC), env=env)
        step("step 1 of 2, score --stop-after-marker: the forecast record and refit files commit through the hooks and push; nothing read; tree clean",
             s1.returncode == 0 and "stopped after the start marker" in s1.stdout and _tracked_unchanged(clone, FORECAST)
             and _pushed(clone, FORECAST) is not None and not (clone / RESULT).exists() and clean(), (s1.stdout + s1.stderr)[-400:])
        again = run("score", "--stub", str(clone / SYNTHETIC), env=env)
        step("a fresh score is refused once the marker exists", again.returncode != 0 and "resumes with `score --resume`" in again.stdout + again.stderr,
             (again.stdout + again.stderr)[-300:])
        gf = run("score", "--resume", "--stub", str(clone / SYNTHETIC_FAULT), env=env)
        step("the outcome gate refuses before the try (an untracked file after the marker): no result written, nothing read, still resumable",
             gf.returncode != 0 and "refused before any outcome read; no result written" in gf.stdout + gf.stderr and not (clone / RESULT).exists()
             and not _in_history(clone, RESULT) and not (clone / "outputs/e196/dry_run_case_out").exists(), (gf.stdout + gf.stderr)[-400:])
        (clone / "e196_dry_run_fault.txt").unlink()
        s2 = run("score", "--resume", "--stub", str(clone / SYNTHETIC), env=env)
        step("step 2 of 2, score --resume: the outcome through the D-418 loader (its gate re-checked), the result commits through the hooks and pushes",
             s2.returncode == 0, s2.stdout + s2.stderr)
        res = json.loads((clone / RESULT).read_text())
        fc = json.loads((clone / FORECAST).read_text())
        step("the outcome is the synthetic case place's sum only (poisoned rows never parsed); a reading; tree clean",
             res["readings"]["actual"] == syn["expected_actual"] and res["readings"]["result"] in ("PASS", "FAIL")
             and res["outcome_notes"]["sealing_exception"].startswith(DECISION) and not _git(clone, "status", "--porcelain").stdout.strip(),
             json.dumps({"actual": res["readings"]["actual"], "result": res["readings"]["result"]}))
        remote = _git(bare, "log", "--format=%s", DRY_BRANCH).stdout
        step("start marker and result on origin/f5/spokane, the marker first; nothing on main or phase3/cross-validation",
             remote.find(f"{EXPERIMENT} start marker") > remote.find(f"{EXPERIMENT} scored once") >= 0
             and not _git(bare, "branch", "--list", "main", "phase3/cross-validation").stdout.strip(), remote[:300])
        s3 = run("score", "--stub", str(clone / SYNTHETIC), env=env)
        s4 = run("score", "--resume", "--stub", str(clone / SYNTHETIC), env=env)
        step("a second run and a second resume are refused (scored once)", s3.returncode != 0 and s4.returncode != 0
             and "scored once" in s3.stdout + s3.stderr and "scored once" in s4.stdout + s4.stderr, (s3.stdout + s3.stderr + s4.stderr)[-300:])
        return {"experiment": EXPERIMENT, "decision": "D-418, D-419, D-420", "result": "pass", "commit": head,
                "ran_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "what": "pipeline/spokane_score.py dry-run: the scoring path in a sparse throwaway clone without the sealed paths, with a bare remote, f5/spokane tracking origin/f5/spokane (guard G-F); the real score refuses at its preflight; a cached download refuses before the marker; score --stop-after-marker then score --resume, with a gate refusal before the try in between",
                "registration_draft_sha256": sha(registration), "synthetic_sha256": hashlib.sha256((json.dumps(syn, indent=1) + "\n").encode()).hexdigest(),
                "code_sha256": {rel: sha(root / rel) for rel in ("pipeline/spokane_score.py", "pipeline/retrocast_outcomes.py", "pipeline/retrocast.py", "pipeline/scoring_unlock.py")},
                "dummy_result": {"result": res["readings"]["result"], "actual": res["readings"]["actual"], "forecast_80pct": fc["forecast_80pct"]},
                "sealed_material_read": "none: the sealed paths were never checked out in the clone; synthetic seals and synthetic region files only",
                "steps": steps}
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pipeline.spokane_score", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    s = sub.add_parser("score")
    s.add_argument("--stub", default=None, help="dry run only: the synthetic inputs file (refused outside the dry run's clone)")
    s.add_argument("--resume", action="store_true", help="continue a committed forecast record with no result (D-419)")
    s.add_argument("--stop-after-marker", action="store_true", help="step 1 of 2 (D-420): build, commit and push the forecast record, then stop; nothing read")
    sub.add_parser("finish")
    d = sub.add_parser("dry-run")
    d.add_argument("--registration", required=True)
    d.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        probs = registration_problems(ROOT) + scored_once_problems(ROOT, "before")
        print("registration guard holds; not scored" if not probs else "refused:\n  " + "\n  ".join(probs))
        return 0 if not probs else 1
    if a.cmd == "score":
        res = score_cmd(ROOT, a.stub, a.resume, a.stop_after_marker)
        if res:
            print(EXPERIMENT, res["readings"]["result"], "(stub)" if res["stub"] else "")
        return 0
    if a.cmd == "finish":
        print(EXPERIMENT, "result pushed as written at", finish_cmd(ROOT))
        return 0
    rec = dry_run(ROOT, Path(a.registration), a.keep)
    (ROOT / DRY_RUN).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
    print(DRY_RUN, rec["result"], rec["commit"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
