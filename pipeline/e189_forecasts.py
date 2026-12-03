"""E-189 frozen forecasts (docs/E189-REGISTRATION.md section 7; D-337): each arm's 2026 and 2027 forecasts for every
county and state, frozen in a committed file and in the forecast ledger before any 2026 permit value is read.

What:   `build --arm freeze3` runs `node cli/run.ts --state S --e189-forecast <tmp>` for every state and DC (production
        settings, data through 2025, the five-year window starting in 2026 with no bridge year; cli/run.ts exits after
        the baseline), keeps the years 2026 and 2027 and writes validation/accuracy/e189/forecast_<arm>.json: per state
        and county the draw quantiles p05-p95 of each year, the county type and the as-of five-year total (2021-2025).
        State quantiles are per-draw sums over the state's counties. Extra run flags for an arm are passed with
        --run-arg. Since D-336 and D-341 the production default is the D-336 county range layer, so the arms are built
        with an explicit --baseline-ranges: freeze3 (freeze-3's ranges; reproduces the frozen freeze-3 file) or d336
        (D-341: county quantiles from the D-336 range draws with freeze-3's P50, state quantiles freeze-3's).
        `ledger --arm A` appends the arm's row to validation/forecast_ledger.jsonl (append-only; pipeline/forecast_ledger.py
        checks that committed rows are never edited or removed).
        No value is printed: the command reports counts and the file's SHA-256 only.
Why:    A forecast can be checked later only if what it said, and when, is fixed in a record that cannot be quietly
        rewritten (D-273). E-189 scores the 2026 year to date; the 2027 rows are frozen now for a later test.
Usage:  uv run --frozen python -m pipeline.e189_forecasts build --arm d336 --run-arg=--baseline-ranges --run-arg=d336
        uv run --frozen python -m pipeline.e189_forecasts ledger --arm d336
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = "validation/accuracy/e189"
LEDGER = "validation/forecast_ledger.jsonl"
YEARS = ("2026", "2027")
ARMS = ("freeze3", "d336", "e200_h1_5", "e200_h2_6", "e200v6_h1_5", "e200v6_h2_6")  # E-200 (D-441): the widened ranges, each window's scales; e200v6_*: the same, rebuilt on model version 6 with the state
# law ledgers (they replace the e200_* records, which were built before the ledgers merged; those lines stay in the ledger)
REPLACES = {"e200v6_h1_5": "e200_h1_5", "e200v6_h2_6": "e200_h2_6"}
STATES = ("01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21", "22",
          "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41",
          "42", "44", "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56")


def forecast_path(arm: str) -> str:
    return f"validation/accuracy/e200/forecast_{arm}.json" if arm.startswith("e200") else f"{OUT_DIR}/forecast_{arm}.json"


def run_id(arm: str) -> str:
    return f"{'e200' if arm.startswith('e200') else 'e189'}-{arm}-origin2025-years2026-2027"


def _one(state: str, tmp: Path, extra: list[str]) -> dict:
    out = tmp / f"{state}.json"
    cmd = ["node", "cli/run.ts", "--state", state, "--e189-forecast", str(out), *extra]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"e189-forecasts: state {state} failed\n{p.stderr[-2000:]}")
    return json.loads(out.read_text())


def build(arm: str, extra: list[str], jobs: int = 4) -> dict:
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory() as td:
        with cf.ThreadPoolExecutor(jobs) as ex:
            docs = list(ex.map(lambda s: _one(s, Path(td), extra), STATES))
    # E-200: each state's own range scales and regime (settings.e200) differ by design; every other setting must agree
    shared = lambda st: json.dumps({k: v for k, v in st.items() if k != "e200"}, sort_keys=True)
    meta = {(d["last_data_year"], d["draws"], d["seed"], d["method"], d["model_code_sha256"], shared(d["settings"])) for d in docs}
    if len(meta) != 1:
        raise SystemExit("e189-forecasts: the state runs differ in data year, draws, seed, method, code or settings")
    d0 = docs[0]
    if d0["last_data_year"] != 2025 or [str(y) for y in d0["years"][:2]] != list(YEARS):
        raise SystemExit(f"e189-forecasts: expected data through 2025 and years 2026, 2027 first; got {d0['last_data_year']}, {d0['years'][:2]}")
    states = {d["state_fips"]: {y: d["state"][y] for y in YEARS} for d in docs}
    e200_by_state = {d["state_fips"]: d["settings"]["e200"] for d in docs if "e200" in d["settings"]}
    counties = {}
    for d in docs:
        for g, c in d["counties"].items():
            if g in counties:
                raise SystemExit(f"e189-forecasts: county {g} appears in two state runs")
            counties[g] = {"state": d["state_fips"], "type": c["type"], "t5": c["t5"], **{y: c[y] for y in YEARS}}
    exp, dec = ("E-200", "D-441") if arm.startswith("e200") else ("E-189", "D-337")
    return {"experiment": exp, "decision": dec, "arm": arm, "origin": 2025, "years": list(YEARS),
            "what": "draw quantiles p05-p95 of each year's permitted units (units_total) by county and state (per-draw sums "
                    "over the state's counties), production settings, data through 2025, window starting in 2026 "
                    "(cli/run.ts --e189-forecast); annual totals, before any year-to-date scaling",
            "built_at_commit": head, "built_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "command": "node cli/run.ts --state <S> --e189-forecast <file>" + "".join(f" {x}" for x in extra),
            "draws": d0["draws"], "seed": d0["seed"], "method": d0["method"], "model_code_sha256": d0["model_code_sha256"],
            "settings": {k: v for k, v in d0["settings"].items() if k != "e200"}, "state_count": len(states), "county_count": len(counties),
            "states": states, "counties": counties, **({"e200_by_state": e200_by_state} if e200_by_state else {})}


def append_ledger(arm: str, root: Path = ROOT) -> dict:
    """Append the arm's frozen forecast to the forecast ledger (append-only; one row per file SHA-256)."""
    rel = forecast_path(arm)
    body = (root / rel).read_bytes()
    doc = json.loads(body)
    row = {"run_id": run_id(arm), "file": rel, "date": dt.datetime.now(dt.UTC).date().isoformat(),
           "sha256": hashlib.sha256(body).hexdigest(), "model_code_sha256": doc["model_code_sha256"][:16]}
    if arm in REPLACES:  # names the earlier line it replaces (by run ID and file SHA-256); that line stays as it is
        old = REPLACES[arm]
        prev = [json.loads(ln) for ln in (root / LEDGER).read_text().splitlines() if ln.strip() and json.loads(ln).get("run_id") == run_id(old)]
        if len(prev) != 1:
            raise SystemExit(f"e189-forecasts: expected one ledger line for {run_id(old)} to replace, found {len(prev)}")
        row["replaces"] = {"run_id": prev[0]["run_id"], "sha256": prev[0]["sha256"], "file": prev[0]["file"],
                           "reason": "built before the state law ledgers merged (model version 6); replaced before any October 2026 value was read; only this record is scored"}
    led = root / LEDGER
    text = led.read_text() if led.exists() else ""
    for ln in text.splitlines():
        if ln.strip() and json.loads(ln).get("sha256") == row["sha256"]:
            return json.loads(ln)
    if text and not text.endswith("\n"):
        raise SystemExit(f"{LEDGER} does not end in a newline")
    with led.open("a") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    return row


def ledger_row(arm: str, root: Path = ROOT) -> dict | None:
    """The ledger row that freezes this arm's forecast file as it is now, or None."""
    p = root / forecast_path(arm)
    led = root / LEDGER
    if not p.is_file() or not led.is_file():
        return None
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    for ln in led.read_text().splitlines():
        if ln.strip():
            r = json.loads(ln)
            if r.get("file") == forecast_path(arm) and r.get("sha256") == sha and r.get("run_id") == run_id(arm):
                return r
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "ledger"])
    ap.add_argument("--arm", choices=ARMS, required=True)
    ap.add_argument("--run-arg", action="append", default=[], help="an extra cli/run.ts argument for this arm (repeatable)")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    if a.cmd == "build":
        if (ROOT / forecast_path(a.arm)).exists():
            raise SystemExit(f"e189-forecasts: {forecast_path(a.arm)} exists; a frozen forecast is never rebuilt in place")
        doc = build(a.arm, a.run_arg, a.jobs)
        (ROOT / forecast_path(a.arm)).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / forecast_path(a.arm)).write_text(json.dumps(doc, sort_keys=True) + "\n")
        sha = hashlib.sha256((ROOT / forecast_path(a.arm)).read_bytes()).hexdigest()
        print(f"wrote {forecast_path(a.arm)}: {doc['state_count']} states, {doc['county_count']} counties, SHA-256 {sha}")
    else:
        r = append_ledger(a.arm)
        print(f"ledger row {r['run_id']} {r['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
