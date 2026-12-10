"""E-201: the Montana reserve as a forward test of the frozen product version (D-073, D-374; Paul's ruling M1).

Registration: validation/registrations/e201_registration.json, its SHA-256 recorded beside it in
validation/registrations/e201_registration.sha256 (sha256sum format). Where this file and the registration differ, the
registration governs.

What:   forecast  (phase 2, at the product freeze) reads the two run files the registration's commands write (the
                  production run and the same run with the missing-middle lever at duplex terms), checks they are paired
                  (Montana, 2027 to 2031, one model code, one no-law path), and writes the forecast file
                  validation/accuracy/e201/forecast.json and the lock record validation/accuracy/e201/forecast_lock.json
                  (the forecast file's SHA-256, the freeze tag and commit, the run IDs, the lock date, P10, P50 and P90,
                  and this registration's SHA-256). Reads no outcome; fetches nothing.
        score     the one score, from 2032-06-01: require_scoring_unlock first, before any check, read or fetch; then
                  the registration and lock bindings, the date and the scored-once check; then the five annual
                  Building Permits Survey state files through pipeline.source_access and pipeline.http only, held in
                  memory, with only the Montana row parsed; then the registered pass bars (evaluate) and the result.
        check     prints the plan, the scorable date and any binding problem; reads no outcome.
Why:    Paul (2026-12-10): register the frozen version's Montana forecast with its fingerprint before going public, and
        write the scoring plan with its pass bar now, before any outcome exists.
Never:  opens a sealed or locked file, a sealed case folder or an as-of data folder (tests/python/test_montana_score.py
        scans this source for their names). It reads Montana outcomes only inside `score`, after the unlock, and
        fetches only through pipeline.source_access and pipeline.http.
Usage:  uv run --frozen python -m pipeline.montana_score forecast --production <run_30.json> --duplex <run_30.json> --freeze-tag <tag>
        uv run --frozen python -m pipeline.montana_score score
        uv run --frozen python -m pipeline.montana_score check
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
EXPERIMENT = "E-201"
REGISTRATION = "validation/registrations/e201_registration.json"
REGISTRATION_SHA = "validation/registrations/e201_registration.sha256"
UNLOCK = "validation/accuracy/e201_scoring_unlock.json"
FORECAST = "validation/accuracy/e201/forecast.json"
LOCK = "validation/accuracy/e201/forecast_lock.json"
RESULT = "validation/accuracy/e201/result.json"
GA_RESPONSE = "validation/accuracy/e201/result_ga_response.json"
ALLOWED_AFTER = (RESULT, GA_RESPONSE)
STATE = "30"
YEARS = (2027, 2028, 2029, 2030, 2031)
SCORABLE_FROM = dt.date(2032, 6, 1)
NOT_POSTED_BY = dt.date(2033, 6, 1)
BPS_STATE = "https://www2.census.gov/econ/bps/State/st{year}a.txt"
GROUPS = ("1", "2", "34", "5p")  # Building Permits Survey structure groups, in file order (each: buildings, units, value)
ARMS = {"with_sb323_duplex": "missing_middle_benchmark", "with_sb528_adu": "adu_benchmark"}
WORDS = ("PASS", "FAIL", "INSUFFICIENT EVIDENCE")


class Refused(PermissionError):
    """The score may not go ahead; nothing was read."""


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha(p: Path) -> str:
    return sha_bytes(p.read_bytes())


def _git(root: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)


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


def build_forecast(prod: dict, duplex: dict) -> dict:
    """The forecast file's content (registration forecast.quantities). Refuses on any pairing problem."""
    probs = pairing_problems(prod, duplex)
    if probs:
        raise Refused("forecast refused:\n  " + "\n  ".join(probs))
    return {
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


def lock_record(forecast_bytes: bytes, fc: dict, *, registration_sha256: str, freeze_tag: str, freeze_commit: str,
                locked_utc: str) -> dict:
    """The lock record phase 2 writes: the fingerprint of the forecast file, and what it binds."""
    a = fc["with_sb323_duplex"]["with_law_five_year"]
    return {
        "experiment": EXPERIMENT, "status": "locked at the product freeze",
        "locked_date": locked_utc[:10], "locked_utc": locked_utc,
        "forecast_file": FORECAST, "forecast_sha256": sha_bytes(forecast_bytes),
        "registration": REGISTRATION, "registration_sha256": registration_sha256,
        "freeze": {"tag": freeze_tag, "commit": freeze_commit},
        "run_ids": {k: v["run_id"] for k, v in fc["runs"].items()},
        "model_code_sha256": fc["model_code_sha256"],
        "primary_with_law_five_year": _q(a), "no_law_published_five_year": _q(fc["no_law"]["published_five_year"]),
    }


# ------------------------------------------------------------------------------------------------------------- outcome

def parse_state_row(text: str, state: str = STATE) -> dict | None:
    """The one state row of a Building Permits Survey annual state file (comma-separated; FIPS state in column 2,
    twelve estimate-with-imputation measures from column 6, then twelve reported-only ones). Every other row is
    passed over on its state code alone: its measures are never parsed. None when the state has no row."""
    for line in text.splitlines():
        rec = [x.strip() for x in line.split(",")]
        if len(rec) < 17 or not rec[0].isdigit() or not rec[1].isdigit() or rec[1].zfill(2) != state:
            continue
        vals = [int(float(x or 0)) for x in rec[5:29]]
        vals += [None] * (24 - len(vals))
        out: dict = {}
        for i, g in enumerate(GROUPS):
            out[f"units_{g}"] = vals[3 * i + 1]
            out[f"rep_units_{g}"] = vals[12 + 3 * i + 1]
        out["units"] = sum(out[f"units_{g}"] for g in GROUPS)
        rep = [out[f"rep_units_{g}"] for g in GROUPS]
        out["rep_units"] = None if any(v is None for v in rep) else sum(rep)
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
        "guards": {"G-A": {"by_year": by_year, "flag_raised": bool(flags) and p1["inside_80"] and p2["inside_80"],
                           "years_outside": flags}},
    }


# ------------------------------------------------------------------------------------------------------------- binding

def _read(root: Path, rel: str) -> dict:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def recorded_registration_sha(root: Path) -> str | None:
    p = root / REGISTRATION_SHA
    if not p.is_file():
        return None
    parts = p.read_text().split()
    return parts[0] if len(parts) == 2 and parts[1] == REGISTRATION and len(parts[0]) == 64 else None


def binding_problems(root: Path = ROOT) -> list[str]:
    """Step 2: the registration matches its recorded SHA-256, and the lock record binds it and the forecast file."""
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
    return out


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


def fetch_outcomes(fetch: Callable[[str], bytes] | None = None) -> tuple[dict[int, dict], list[dict]]:
    """The five annual state files through pipeline.source_access and pipeline.http only, in memory; the Montana row
    of each. Called by score() only after the unlock and every binding check."""
    from pipeline import source_access
    if fetch is None:
        from pipeline.http import fetch_bytes as fetch
    rows, records = {}, []
    for yr in YEARS:
        url = BPS_STATE.format(year=yr)
        source_access.check(url)
        body = fetch(url)
        if refusal_page(body):
            raise Refused(f"{url}: a server refusal page; nothing scored")
        row = parse_state_row(body.decode("latin-1"))
        records.append({"url": url, "utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "bytes": len(body), "sha256": sha_bytes(body), "montana_row": row is not None})
        if row is None:
            raise Refused(f"{url}: no Montana row; the score waits")
        rows[yr] = row
    return rows, records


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
    rows, records = fetch_outcomes(fetch)
    res = {"experiment": EXPERIMENT, "registration": REGISTRATION, "registration_sha256": recorded_registration_sha(root),
           "forecast_sha256": _read(root, LOCK)["forecast_sha256"], "unlock": info, "downloads": records,
           "release_archive": "off (GLASSBOX_ARCHIVE=0)", "readings": evaluate(fc, rows),
           "scored_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "never": "scored once; never rerun or rescored; no model value is chosen from it (D-374)"}
    (root / RESULT).parent.mkdir(parents=True, exist_ok=True)
    (root / RESULT).write_text(json.dumps(res, indent=1) + "\n")
    return res


# ---------------------------------------------------------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pipeline.montana_score", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("forecast", help="phase 2, at the product freeze: write the forecast file and the lock record")
    f.add_argument("--production", required=True)
    f.add_argument("--duplex", required=True)
    f.add_argument("--freeze-tag", required=True)
    sub.add_parser("score", help="the one score (from 2032-06-01, after the unlock)")
    sub.add_parser("check", help="the plan and any binding problem; reads no outcome")
    a = ap.parse_args(argv)
    if a.cmd == "forecast":
        fc = build_forecast(json.loads(Path(a.production).read_text()), json.loads(Path(a.duplex).read_text()))
        body = (json.dumps(fc, indent=1) + "\n").encode()
        (ROOT / FORECAST).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / FORECAST).write_bytes(body)
        rsha = recorded_registration_sha(ROOT)
        if not rsha or rsha != sha(ROOT / REGISTRATION):
            raise Refused(f"{REGISTRATION} does not match {REGISTRATION_SHA}")
        commit = _git(ROOT, "rev-list", "-n", "1", a.freeze_tag).stdout.strip()
        if not commit:
            raise Refused(f"no tag {a.freeze_tag!r} here")
        rec = lock_record(body, fc, registration_sha256=rsha, freeze_tag=a.freeze_tag, freeze_commit=commit,
                          locked_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        (ROOT / LOCK).write_text(json.dumps(rec, indent=1) + "\n")
        print(f"{sha_bytes(body)}  {FORECAST}")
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
