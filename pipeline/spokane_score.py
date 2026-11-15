"""E-196: the sealed Spokane tuning case (spokane_boca_2022) scored once against freeze-5 (D-374, D-377, D-418).

Registration: validation/registrations/e196_registration.json, with its SHA-256 recorded beside it in
validation/registrations/e196_registration.sha256 (sha256sum format). Where this file and the registration differ, the
registration governs.

What:   check     the registration guard and the scored-once check only (prints problems; reads no case or outcome
                  material).
        score     the one scoring run: `uv run --frozen python -m pipeline.spokane_score score`. In order, refusing at
                  the first failure, and nothing sealed is read before step 3:
                  1. the registration guard (registration_problems): the registration and its SHA-256 record are
                     committed, unchanged and pushed, the SHA-256 matches, and the model code is the freeze-5 tag's;
                     the scored-once check (scored_once_problems): no forecast record or result exists now or ever
                     existed in history (after a fetch of origin);
                  2. the shared scoring unlock (pipeline.scoring_unlock: guards G-F and G-G, branch tracking, clean tree);
                  3. the forecast, from the registration's case block: as-of inputs (pipeline.retrocast build, as of the
                     registered date, into outputs/e196/asof), the city refit (into validation/accuracy/e196/refit/<case>,
                     no overlay), the freeze-5 run (cli/run.ts; production settings and the registered model code hash
                     checked); the registered quantities are written to the forecast record, which is committed and
                     pushed. That commit is the start marker: from here the case is spent and is never scored again;
                  4. the outcome, only now, through pipeline.retrocast_outcomes.place_units_2_4 (sealing exception D-418;
                     its gate, require_outcome_gate, checks the registration guard again and needs the pushed forecast
                     record); region files are held in memory and every other place's row is discarded unread;
                  5. the registered pass rule (D-083's four conditions) and the report-only readings; the result is
                     written, committed and pushed (a stop after step 3 is written and pushed as a stopped result).
        dry-run   guard G-F: the scoring path end to end in a throwaway clone with its own bare remote (branch tracking
                  phase3/cross-validation, the hooks, a dummy review record and unlock that exist only there), on
                  synthetic inputs (--stub): a synthetic run file and synthetic region place files whose other places'
                  rows carry poison, so a parse of any of them would fail. No real case material is read.
Usage:  uv run --frozen python -m pipeline.spokane_score check | score [--stub FILE] | dry-run --registration FILE [--keep]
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
REFIT_DIR = f"validation/accuracy/e196/refit/{CASE_ID}"
SEALED_LOG = f"validation/retrocasts/{CASE_ID}/sealed_row_filter_log.jsonl"
ASOF_DIR, RAW_DIR, RUN_DIR = "outputs/e196/asof", "outputs/e196/raw_asof", "outputs/e196/run"
INTEGRATION = "phase3/cross-validation"
COMMAND = "uv run --frozen python -m pipeline.spokane_score score"
_SHA64 = re.compile(r"[0-9a-f]{64}")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _git(root: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)


def _tracked_unchanged(root: Path, rel: str) -> bool:
    return (_git(root, "ls-files", "--error-unmatch", "--", rel).returncode == 0
            and _git(root, "diff", "--quiet", "HEAD", "--", rel).returncode == 0
            and _git(root, "diff", "--quiet", "--cached", "--", rel).returncode == 0)


def _pushed(root: Path, rel: str) -> str | None:
    """The commit that last touched `rel`, if a remote branch contains it."""
    c = _git(root, "log", "-1", "--format=%H", "--", rel).stdout.strip()
    return c if c and _git(root, "branch", "-r", "--contains", c).stdout.strip() else None


def _in_history(root: Path, rel: str) -> bool:
    return bool(_git(root, "log", "--all", "--format=%H", "--", rel).stdout.strip())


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
            out.append(f"the commit holding {rel} is on no remote branch (push it first)")
    try:
        reg = json.loads(reg_p.read_text(encoding="utf-8"))
    except ValueError:
        return out + [f"{REGISTRATION} is not JSON"]
    if not isinstance(reg, dict) or reg.get("experiment") != EXPERIMENT or (reg.get("case") or {}).get("id") != CASE_ID:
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
    outcome (stage "outcome"): the forecast record is committed, unchanged and pushed and binds this registration's
    SHA-256, and the result does not exist, now or in history."""
    out: list[str] = []
    if stage == "before":
        for rel in (FORECAST, RESULT):
            if (root / rel).exists() or _in_history(root, rel):
                out.append(f"{rel} exists or existed: {EXPERIMENT} is scored once and never again")
        return out
    if stage != "outcome":
        raise ValueError(stage)
    f = root / FORECAST
    if not f.is_file() or not _tracked_unchanged(root, FORECAST) or not _pushed(root, FORECAST):
        out.append(f"{FORECAST} must be committed, unchanged and pushed before any outcome is read")
    else:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            rec = {}
        if not (root / REGISTRATION).is_file() or rec.get("registration_sha256") != sha(root / REGISTRATION):
            out.append(f"{FORECAST} does not bind the registration's SHA-256")
    if (root / RESULT).exists() or _in_history(root, RESULT):
        out.append(f"{RESULT} exists or existed: {EXPERIMENT} is scored once and never again")
    return out


def require_outcome_gate(root: Path = ROOT) -> None:
    """The outcome gate for the D-418 sealing exception (pipeline/retrocast_outcomes.py _gate): refuses, before any
    outcome byte is fetched, unless the registration guard holds and the forecast record is committed and pushed."""
    probs = registration_problems(root) + scored_once_problems(root, "outcome")
    if probs:
        raise SystemExit(f"{CASE_ID}: outcomes stay sealed (D-418):\n  " + "\n  ".join(probs))


# --------------------------------------------------------------------------------------------- forecast and score


def case_of(reg: dict) -> dict:
    """The case definition the harness reads, from the registration's case block (no case file exists, D-118)."""
    c = dict(reg["case"])
    c.pop("notes", None)
    return c


def forecast_record(root: Path, reg: dict, run: dict, last5: dict, tables: dict, refit_files: dict, reproduce: str, stub: bool) -> dict:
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
        "computed_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def evaluate(reg: dict, fc: dict, actual: float) -> dict:
    """The registered pass rule (D-083's four conditions) and the report-only readings."""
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


def commit_push(root: Path, files: list[str], msg: str) -> str:
    branch = _git(root, "symbolic-ref", "--short", "HEAD").stdout.strip()
    if not branch:
        raise SystemExit("e196: not on a branch; nothing further done")
    if _git(root, "add", "--", *files).returncode:
        raise SystemExit(f"e196: git add {files} failed; nothing further done")
    coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"
    c = subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", f"{msg}\n\n{coauthor}\n"],
                       capture_output=True, text=True)
    if c.returncode:
        raise SystemExit(f"e196: commit failed; nothing further done\n{(c.stdout + c.stderr)[-2000:]}")
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    p = _git(root, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    if p.returncode:
        raise SystemExit(f"e196: push of {head} failed; nothing further done\n{p.stderr[-2000:]}")
    return head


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


def _forecast_real(root: Path, reg: dict) -> tuple[dict, dict, dict, dict, str]:
    from pipeline import retrocast as R
    from pipeline.override_settings import refuse as refuse_override
    R.ASOF_ROOT, R.RAW_ROOT = root / ASOF_DIR, root / RAW_DIR
    case = case_of(reg)
    data = R.build(CASE_ID, case)
    dest = root / REFIT_DIR
    if dest.exists():
        shutil.rmtree(dest)
    R.refit(CASE_ID, case, dest)
    run_dir = root / RUN_DIR
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)
    cmd = R.run_command(case, data, run_dir, dest)
    p = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
    if p.returncode not in (0, 2):  # 2 = napkin check outside its band (reported, not fatal)
        raise SystemExit(f"e196: the freeze-5 run failed:\n{(p.stderr or p.stdout)[-3000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    refuse_override(run, "registered")
    man = json.loads((data / "asof_manifest.json").read_text())
    tables = {k: t["sha256"] for k, t in man["tables"].items()}
    refit_files = {f.name: sha(f) for f in sorted(dest.glob("*.json"))}
    last5 = R.last5_average(case, data, case["forecast"]["years"][1] - case["forecast"]["years"][0] + 1)
    return run, last5, tables, refit_files, " ".join(cmd)


def score_cmd(root: Path, stub_path: str | None) -> dict:
    """The one scoring run (module docstring, steps 1 to 5)."""
    from pipeline import scoring_unlock
    stub = None
    if stub_path:
        if why := stub_origin_problem(root):
            raise SystemExit(f"e196 score: refused: --stub runs only inside the dry run's throwaway clone ({why})")
        stub = json.loads(Path(stub_path).read_text())
    if _git(root, "fetch", "-q", "origin").returncode:
        raise SystemExit("e196 score: refused: git fetch origin failed, so the scored-once check cannot be trusted")
    probs = registration_problems(root) + scored_once_problems(root, "before")
    if probs:
        raise SystemExit("e196 score: refused:\n  " + "\n  ".join(probs))
    info = scoring_unlock.require_scoring_unlock(UNLOCK, experiment=EXPERIMENT, allowed_after=(FORECAST, RESULT, SEALED_LOG), root=root)
    os.environ.update({"GLASSBOX_ARCHIVE": "0"})  # set, never required: the release archive is off for the run
    from pipeline import release_archive
    if release_archive.enabled():
        raise SystemExit("e196 score: refused: the release archive is not off")
    reg = json.loads((root / REGISTRATION).read_text(encoding="utf-8"))
    if stub:
        _use_stub(root, stub)
        run, last5, tables, refit_files, reproduce = stub["run"], stub["last5_average_x_years"], {"stub": "synthetic"}, {}, "stub"
    else:
        run, last5, tables, refit_files, reproduce = _forecast_real(root, reg)
    fc = forecast_record(root, reg, run, last5, tables, refit_files, reproduce, bool(stub))
    fc["unlock"] = info
    (root / FORECAST).parent.mkdir(parents=True, exist_ok=True)
    (root / FORECAST).write_text(json.dumps(fc, indent=1, ensure_ascii=False) + "\n")
    _ai_log_row(root, f"{EXPERIMENT} start marker: the freeze-5 forecast record, pushed before any outcome row is read")
    marker = commit_push(root, [FORECAST, "docs/AI-USE-LOG.md", *([REFIT_DIR] if (root / REFIT_DIR).exists() else [])],
                         f"{EXPERIMENT} start marker: the freeze-5 forecast of {CASE_ID}, pushed before any outcome is read (scored once, {DECISION})")
    from pipeline import retrocast_outcomes as O
    try:
        loaded = O.place_units_2_4(case_of(reg))  # the gate (require_outcome_gate) runs first, inside the loader
        out = evaluate(reg, fc, loaded["value"])
    except BaseException as e:
        (root / RESULT).write_text(json.dumps({"experiment": EXPERIMENT, "stub": bool(stub), "start_marker": {"commit": marker}, "unlock": info,
                                               "stopped": f"{type(e).__name__}: {e}"[:500], "readings": None}, indent=1) + "\n")
        _ai_log_row(root, f"{EXPERIMENT} stopped after the start marker; scored once, not rerun")
        commit_push(root, [RESULT, "docs/AI-USE-LOG.md", *([SEALED_LOG] if (root / SEALED_LOG).exists() else [])],
                    f"{EXPERIMENT} stopped after the start marker ({type(e).__name__}); scored once, not rerun")
        raise
    res = {"experiment": EXPERIMENT, "decision": DECISION, "case_id": CASE_ID, "stub": bool(stub), "start_marker": {"commit": marker},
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
            "region_files": files, "expected_actual": sum(10 + y % 7 + 20 + y % 5 for y in (2023, 2024, 2025))}


def dry_run(root: Path, registration: Path, keep: bool = False) -> dict:
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise SystemExit("e196 dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD").stdout.strip()
    branch = "e196-dry-run"
    tmp = Path(tempfile.mkdtemp(prefix="e196-dry-run-"))
    steps: list[dict] = []

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": ok, **({"detail": detail[-400:]} if detail else {})})
        if not ok:
            raise SystemExit(f"e196 dry-run: step {name} failed\n{detail[-3000:]}")

    def run(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.spokane_score", *args], cwd=clone, capture_output=True, text=True, env=env)

    def commit(files: list[str], msg: str) -> subprocess.CompletedProcess:
        _git(clone, "add", "--", *files)
        return subprocess.run(["git", "-C", str(clone), "commit", "-q", "-m", f"{msg}\n\n{coauthor}\n"],
                              capture_output=True, text=True)
    coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"
    try:
        bare, clone = tmp / "remote.git", tmp / "clone"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(root), str(clone)], check=True, capture_output=True)
        for link in (".venv", "node_modules", "app/node_modules", "data/processed"):
            if (root / link).exists() and not ((clone / link).exists() or (clone / link).is_symlink()):
                (clone / link).parent.mkdir(parents=True, exist_ok=True)
                os.symlink((root / link).resolve(), clone / link)
        with (clone / ".git/info/exclude").open("a") as f:  # a linked .venv is a symlink, which .gitignore's ".venv/" misses
            f.write(".venv\n")
        _git(clone, "checkout", "-q", "-B", branch, head)
        _git(clone, "remote", "set-url", "origin", str(bare))
        _git(clone, "config", "core.hooksPath", ".githooks")
        ok = all(_git(clone, *a).returncode == 0 for a in (("push", "-q", "origin", f"{head}:refs/heads/{INTEGRATION}"), ("fetch", "-q", "origin"),
                                                           ("branch", "-q", f"--set-upstream-to=origin/{INTEGRATION}", branch)))
        step("clone, bare remote, branch tracks origin/phase3/cross-validation", ok)
        pre = run("check")
        step("before the registration exists, check refuses", pre.returncode != 0 and "does not exist" in pre.stdout + pre.stderr, pre.stdout + pre.stderr)
        reg = json.loads(registration.read_text())
        reg["guards"]["G-F"]["dry_run_commit"] = head
        reg["freeze"]["model_code_sha256"] = "SYNTHETIC"  # the stub run's hash; the real run must give the registered one
        reg["status"] = "REGISTERED (dry-run clone copy; never in the repository)"
        (clone / REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        (clone / REGISTRATION_SHA).write_text(f"{sha(clone / REGISTRATION)}  {REGISTRATION}\n")
        (clone / SYNTHETIC).parent.mkdir(parents=True, exist_ok=True)
        (clone / SYNTHETIC).write_text(json.dumps(synthetic(), indent=1) + "\n")
        _ai_log_row(clone, f"{EXPERIMENT} dry run: registration copy and synthetic inputs (throwaway clone; never in the repository)")
        c = commit([REGISTRATION, REGISTRATION_SHA, SYNTHETIC, "docs/AI-USE-LOG.md"], f"{EXPERIMENT} dry run: registration copy")
        step("commit through the hooks (Rules Gate with gitleaks and the R20 lint)", c.returncode == 0, c.stdout + c.stderr)
        unpushed = run("check")
        step("the guard refuses a registration on no remote branch", unpushed.returncode != 0 and "no remote branch" in unpushed.stdout + unpushed.stderr,
             unpushed.stdout + unpushed.stderr)
        rc = _git(clone, "rev-parse", "HEAD").stdout.strip()
        p = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        chk = run("check")
        step("push to the bare remote; the registration guard now holds", p.returncode == 0 and chk.returncode == 0, p.stderr + chk.stdout + chk.stderr)
        from pipeline.scoring_unlock import unlock_problems
        before = unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=(FORECAST, RESULT, SEALED_LOG), root=clone)
        step("unlock refused before the review record and unlock exist", bool(before), "; ".join(before)[:400])
        refused = run("score", "--stub", str(clone / SYNTHETIC))
        step("the scorer refuses without the scoring unlock and writes nothing",
             refused.returncode != 0 and "refused" in (refused.stdout + refused.stderr).lower() and not (clone / FORECAST).exists(), (refused.stdout + refused.stderr)[-400:])
        (clone / "validation/reviews").mkdir(parents=True, exist_ok=True)
        (clone / f"validation/reviews/{rc}.json").write_text(json.dumps({"commit": rc, "reviewer": "DRY RUN DUMMY (throwaway clone; never in the repository)",
                                                                          "date": dt.date.today().isoformat(), "findings": [], "verdict": "cleared for scoring"}, indent=1) + "\n")
        (clone / UNLOCK).write_text(json.dumps({"experiment": EXPERIMENT, "decision": DECISION, "scoring_commit": rc, "dry_run_commit": head,
                                                "registration": REGISTRATION, "registration_sha256": sha(clone / REGISTRATION)}, indent=1) + "\n")
        _ai_log_row(clone, f"{EXPERIMENT} dry run: G-G review record and scoring unlock (throwaway clone; dummy review)")
        c = commit([f"validation/reviews/{rc}.json", UNLOCK, "docs/AI-USE-LOG.md"], f"{EXPERIMENT} dry run: review record and scoring unlock")
        step("review and unlock commit through the hooks", c.returncode == 0, c.stdout + c.stderr)
        p = _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        after = unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=(FORECAST, RESULT, SEALED_LOG), root=clone)
        step("the shared unlock accepts it", p.returncode == 0 and not after, "; ".join(after)[:400])
        env = {k: v for k, v in os.environ.items() if k != "GLASSBOX_ARCHIVE"}
        s = run("score", "--stub", str(clone / SYNTHETIC), env=env)
        step("score on the synthetic inputs: forecast record commit and push (start marker), outcome through the D-418 loader, result commit and push",
             s.returncode == 0, s.stdout + s.stderr)
        res = json.loads((clone / RESULT).read_text())
        fc = json.loads((clone / FORECAST).read_text())
        syn = synthetic()
        step("the outcome is the synthetic case place's sum only (poisoned rows never parsed); a reading; tree clean",
             res["readings"]["actual"] == syn["expected_actual"] and res["readings"]["result"] in ("PASS", "FAIL")
             and res["outcome_notes"]["sealing_exception"].startswith(DECISION) and not _git(clone, "status", "--porcelain").stdout.strip(),
             json.dumps({"actual": res["readings"]["actual"], "result": res["readings"]["result"]}))
        remote = _git(bare, "log", "--format=%s", branch).stdout
        marker_first = remote.find(f"{EXPERIMENT} start marker") > remote.find(f"{EXPERIMENT} scored once") >= 0
        step("start marker and result on the remote branch, the marker first", marker_first, remote[:300])
        s2 = run("score", "--stub", str(clone / SYNTHETIC), env=env)
        step("a second run is refused (scored once)", s2.returncode != 0 and "scored once" in (s2.stdout + s2.stderr), (s2.stdout + s2.stderr)[-300:])
        return {"experiment": EXPERIMENT, "decision": DECISION, "result": "pass", "commit": head,
                "ran_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "what": "pipeline/spokane_score.py dry-run: the scoring path on synthetic inputs in a throwaway clone with a bare remote (guard G-F)",
                "registration_draft_sha256": sha(registration), "synthetic_sha256": hashlib.sha256((json.dumps(syn, indent=1) + "\n").encode()).hexdigest(),
                "code_sha256": {rel: sha(root / rel) for rel in ("pipeline/spokane_score.py", "pipeline/retrocast_outcomes.py", "pipeline/retrocast.py")},
                "dummy_result": {"result": res["readings"]["result"], "actual": res["readings"]["actual"], "forecast_80pct": fc["forecast_80pct"]},
                "sealed_material_read": "none: synthetic seals and synthetic region files only; no case file, as-of folder or outcome was opened",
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
    d = sub.add_parser("dry-run")
    d.add_argument("--registration", required=True)
    d.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        probs = registration_problems(ROOT) + scored_once_problems(ROOT, "before")
        print("registration guard holds; not scored" if not probs else "refused:\n  " + "\n  ".join(probs))
        return 0 if not probs else 1
    if a.cmd == "score":
        res = score_cmd(ROOT, a.stub)
        print(EXPERIMENT, res["readings"]["result"], "(stub)" if res["stub"] else "")
        return 0
    rec = dry_run(ROOT, Path(a.registration), a.keep)
    (ROOT / DRY_RUN).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
    print(DRY_RUN, rec["result"], rec["commit"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
