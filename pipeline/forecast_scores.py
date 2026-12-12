"""Forecast log that scores itself (D-538): every published forecast with recorded terms, scored once when its outcome
is published, into an append-only log this script never rewrites.

What:   Reads the forecast ledger (validation/forecast_ledger.jsonl, append-only, D-273) and its scoring terms
        (validation/forecast_ledger_scoring.jsonl, D-362). Each terms row for a published current-law state run gives
        one item per figure it names: the five-year total 2027 to 2031 (due with the 2031 annual state file) and, where
        the run carries them, each year 2027 to 2031 (due with that year's annual file). For each item:
          * not yet in the log: a "waiting" line is appended (forecast values read from the published file whose
            SHA-256 the terms row names: the current file, or the committed version with that hash);
          * due and its outcome file posted (the Census Building Permits Survey annual state file, read only through
            pipeline.http and so pipeline/source_access.py): scored once against the terms' rule, inside the 80% range
            (P10 to P90) or not and the weighted interval score on log(units + 1) from the stored P10, P50 and P90, each
            beside the three-year-average benchmark (the mean of 2023 to 2025, five times it for the total), and a
            "scored" line is appended. An item that already has a "scored" line is never scored again.
        Today no 2027 file exists, so `run` appends waiting lines only and scores nothing.
Never:  Montana (state 30, docs/generated/runs/mt.json) is never read or written; no sealed path is opened; a state
        whose total would contain a sealed county-year, or that the no-inspection rule masks at scoring time, is not
        scored (pipeline/g1_data.py parse_state drops it before its measures are read). Rows withdrawn in the ledger
        (a line with "withdrawn") are not scored. The E-189 county rows are left to their own registered scorer
        (pipeline/e189_score.py): their rule is that registration's, which this script does not reproduce.
Status: the terms say a score counts only under a registration with guards G-A to G-G (docs/TEST-GUARDS.md). Each
        scored line carries that status; this log is a public record of how each forecast did, not a registered test.
Usage:  uv run --frozen python -m pipeline.forecast_scores run       (make forecast-scores)
        uv run --frozen python -m pipeline.forecast_scores --check   (make test: the log parses, has no repeated line,
                                                                       and every committed version is a prefix)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = "validation/forecast_ledger.jsonl"
TERMS = "validation/forecast_ledger_scoring.jsonl"
SCORES = "validation/forecast_scores.jsonl"
BPS_STATE = "https://www2.census.gov/econ/bps/State/"
BENCH_YEARS = (2023, 2024, 2025)
YEARS = (2027, 2028, 2029, 2030, 2031)
NEVER_FIPS = {"30"}  # Montana: held back as a sealed test (never read, never written)
NEVER_FILES = {"docs/generated/runs/mt.json"}
SEALED_PREFIXES = ("validation/retrocasts", "validation/fresh_adu", "validation/sealed_county_years", "validation/locked",
                   "data/asof", "data/raw_asof", "data/partc_parcels")
FIELDS = ("forecast_id", "state", "run_id", "terms_sha256", "pointer", "quantity", "years", "forecast_q", "fixed", "year",
          "actual", "actual_source", "status", "due", "scored_at", "inside_80", "wis_log", "benchmark_q",
          "benchmark_inside_80", "benchmark_wis_log", "rule", "counts")
COUNTS = ("not a registered test: the terms say a score counts only under a registration with guards G-A to G-G "
          "(docs/TEST-GUARDS.md); this line records how the forecast did under the rule written with it")


def never(file: str) -> bool:
    return file in NEVER_FILES or any(file.startswith(p) for p in SEALED_PREFIXES)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def withdrawn(ledger: list[dict]) -> set[tuple[str, str]]:
    """(run_id, sha256) of ledger rows withdrawn by a later 'withdrawn' line (the ledger is never edited)."""
    out = set()
    for r in ledger:
        w = r.get("withdrawn")
        if isinstance(w, dict):
            out.add((w.get("run_id"), w.get("sha256")))
        elif w and r.get("run_id"):
            out.add((r.get("run_id"), r.get("sha256")))
    return out


def _git(root: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *a], cwd=root, capture_output=True)


def published_bytes(root: Path, file: str, sha: str, cache: dict | None = None) -> bytes | None:
    """The bytes of `file` whose SHA-256 is `sha`: the working file, else the committed version with that hash."""
    if never(file):
        raise SystemExit(f"{file}: sealed or held back; never read (D-538)")
    p = root / file
    if p.exists():
        b = p.read_bytes()
        if hashlib.sha256(b).hexdigest() == sha:
            return b
    cache = cache if cache is not None else {}
    if file not in cache:
        revs = _git(root, "log", "--format=%H", "--", file).stdout.decode().split()
        found = {}
        for h in revs:
            r = _git(root, "show", f"{h}:{file}")
            if r.returncode == 0:
                found.setdefault(hashlib.sha256(r.stdout).hexdigest(), r.stdout)
        cache[file] = found
    return cache[file].get(sha)


def state_abbr(file: str) -> str:
    return Path(file).stem.upper()


def items(root: Path, cache: dict | None = None) -> list[dict]:
    """One item per scorable figure of each terms row (state runs only; Montana, sealed and withdrawn rows left out)."""
    ledger = read_jsonl(root / LEDGER)
    gone = withdrawn(ledger)
    dates = {(r["run_id"], r["sha256"]): r["date"] for r in ledger if "date" in r}
    out = []
    for t in read_jsonl(root / TERMS):
        if t.get("kind") != "terms" or not t["file"].startswith("docs/generated/runs/") or never(t["file"]):
            continue
        if (t["run_id"], t["sha256"]) in gone:
            continue
        b = published_bytes(root, t["file"], t["sha256"], cache)
        if b is None:
            continue
        doc = json.loads(b)
        if str(doc.get("state_fips")) in NEVER_FIPS:
            continue
        base = doc.get("baseline") or {}
        st = state_abbr(t["file"])
        common = {"forecast_id": f"{st.lower()}-current-path", "state": st, "run_id": t["run_id"], "terms_sha256": t["sha256"],
                  "fixed": dates.get((t["run_id"], t["sha256"])), "rule": t["scoring_rule"], "state_fips": str(doc.get("state_fips"))}
        if "/baseline/five_year_total" in t["pointers"] and "five_year_total" in base:
            q = base["five_year_total"]
            out.append({**common, "pointer": "/baseline/five_year_total", "quantity": "homes permitted under current law, five-year total 2027 to 2031",
                        "years": list(YEARS), "year": None, "forecast_q": [q["p10"], q["p50"], q["p90"]], "due": f"{YEARS[-1] + 1}-06"})
        if "/baseline/by_year" in t["pointers"] and "by_year" in base:
            for y, q in zip(YEARS, base["by_year"]):
                out.append({**common, "pointer": "/baseline/by_year", "quantity": f"homes permitted under current law in {y}",
                            "years": [y], "year": y, "forecast_q": [q["p10"], q["p50"], q["p90"]], "due": f"{y + 1}-06"})
    return out


def key(r: dict) -> tuple:
    return (r["forecast_id"], r["run_id"], r["terms_sha256"], r["pointer"], r["year"])


def wis_log3(y: float, q: list[float]) -> float:
    """Weighted interval score on log(units + 1) from P10, P50 and P90: the median and the central 80% interval
    (the E-189 form, pipeline/e189_score.py wis_log, with the one interval the published runs store)."""
    ly, lo, m, hi = (math.log1p(max(0.0, v)) for v in (y, q[0], q[1], q[2]))
    a = 0.2
    tot = 0.5 * abs(ly - m) + (a / 2) * ((hi - lo) + (2 / a) * max(lo - ly, 0) + (2 / a) * max(ly - hi, 0))
    return tot / 1.5


def score(item: dict, actual: int, bench_annual: float) -> dict:
    n = len(item["years"])
    b = round(bench_annual * n)
    q = item["forecast_q"]
    return {"actual": actual, "inside_80": q[0] <= actual <= q[2], "wis_log": round(wis_log3(actual, q), 6),
            "benchmark_q": [b, b, b], "benchmark_inside_80": None, "benchmark_wis_log": round(wis_log3(actual, [b, b, b]), 6)}


def default_outcomes():
    """The live outcome reader: the Census annual state file for a year, read only through pipeline.http (whose every
    request passes pipeline/source_access.py). Returns (units by state FIPS, source text) or None when not posted."""
    from pipeline import g1_data
    from pipeline.http import download, sha256_of

    posted_cache: dict = {}

    def get(year: int):
        if "list" not in posted_cache:
            posted_cache["list"] = g1_data.listing(BPS_STATE)
        name = f"st{year}a.txt"
        if name not in posted_cache["list"]:
            return None
        dest = ROOT / "data/raw/forecast_scores" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        download(BPS_STATE + name, dest)
        rows = g1_data.parse_state(dest, year)  # sealed state-years dropped before their measures are read
        return {r["state"]: int(r["units"]) for r in rows}, f"{BPS_STATE}{name} sha256 {sha256_of(dest)}"
    return get


def run(root: Path = ROOT, outcomes=None, today: dt.date | None = None, masked=None) -> dict:
    """Append waiting lines for new items and score every due item whose outcome is posted. Never rewrites the log."""
    today = today or dt.date.today()
    path = root / SCORES
    have = read_jsonl(path)
    latest: dict = {}
    for r in have:
        latest[key(r)] = r
    if masked is None:
        from pipeline import no_inspection
        masked = no_inspection.masked_fips()
    outcomes = outcomes or default_outcomes()
    got: dict = {}

    def outcome(year: int):
        if year not in got:
            got[year] = outcomes(year)
        return got[year]

    new, scored, waiting = [], 0, 0
    for it in items(root):
        k = key(it)
        prev = latest.get(k)
        if prev and prev["status"] == "scored":
            continue
        line = None
        if today.isoformat()[:7] >= it["due"] and it["state_fips"] not in masked:
            res = [outcome(y) for y in it["years"]]
            bench = [outcome(y) for y in BENCH_YEARS]
            if all(res) and all(bench) and all(it["state_fips"] in r[0] for r in res + bench):
                actual = sum(r[0][it["state_fips"]] for r in res)
                b = sum(r[0][it["state_fips"]] for r in bench) / len(BENCH_YEARS)
                src = "; ".join(r[1] for r in res) + "; benchmark: " + "; ".join(r[1] for r in bench)
                line = {**it, **score(it, actual, b), "actual_source": src, "status": "scored",
                        "scored_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "counts": COUNTS}
                scored += 1
        if line is None and prev is None:
            line = {**it, "actual": None, "actual_source": None, "status": "waiting", "scored_at": None, "inside_80": None,
                    "wis_log": None, "benchmark_q": None, "benchmark_inside_80": None, "benchmark_wis_log": None, "counts": COUNTS}
            waiting += 1
        if line is not None:
            line.pop("state_fips", None)
            new.append({f: line.get(f) for f in FIELDS})
            latest[k] = new[-1]
    if new:
        with path.open("a") as fh:  # append only; this script never rewrites the log
            for r in new:
                fh.write(json.dumps(r, sort_keys=True) + "\n")
    return {"appended": len(new), "scored": scored, "waiting_added": waiting}


def check(root: Path = ROOT) -> list[str]:
    """The log parses, every line has the fields, no item is scored twice, no Montana line, and no committed version
    of the log was edited (each is a prefix of the working file)."""
    path = root / SCORES
    if not path.exists():
        return []
    problems = []
    rows = []
    for i, x in enumerate(path.read_text().splitlines(), 1):
        try:
            rows.append(json.loads(x))
        except json.JSONDecodeError:
            problems.append(f"{SCORES}: line {i} does not parse")
    seen_scored, seen = set(), set()
    for r in rows:
        if set(r) != set(FIELDS):
            problems.append(f"{SCORES}: a line has fields {sorted(r)}")
            continue
        if r["state"] == "MT":
            problems.append(f"{SCORES}: a Montana line (held back; never written)")
        k = key(r) + (r["status"],)
        if k in seen:
            problems.append(f"{SCORES}: {k} repeated")
        seen.add(k)
        if r["status"] == "scored":
            if key(r) in seen_scored:
                problems.append(f"{SCORES}: {key(r)} scored twice")
            seen_scored.add(key(r))
    from pipeline.forecast_ledger import append_only_problems
    return problems + append_only_problems(root, SCORES, path.read_text())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", choices=["run"])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        p = check()
        for x in p:
            print(x, file=sys.stderr)
        print(f"forecast scores log: {'ok' if not p else f'{len(p)} problems'}")
        return 1 if p else 0
    if a.cmd == "run":
        print(json.dumps(run()))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
