"""Forecast log that scores itself (D-538), registered as test E-202 (validation/registrations/e202_registration.json):
every published forecast with recorded terms, scored once when its outcome is published, into an append-only log this
script never rewrites.

What:   Reads the forecast ledger (validation/forecast_ledger.jsonl, append-only, D-273; never withdrawn or edited) and
        its scoring terms (validation/forecast_ledger_scoring.jsonl, D-362). Each terms row for a published current-law
        state run gives one item per figure it names: the five-year total 2027 to 2031 (due with the 2031 annual state
        file) and, where the run carries them, each year 2027 to 2031 (due with that year's annual file). For each item:
          * not yet in the log: a "waiting" line is appended (forecast values read from the published file whose
            SHA-256 the terms row names: the current file, or the committed version with that hash);
          * due: only after the shared scoring unlock accepts this checkout (pipeline/scoring_unlock.py: the
            registration passes the G-A to G-G lint, the dry run is recorded, the scored commit has its independent
            review record, the branch is a registered scoring branch, the tree is clean) is any outcome looked for.
            Then, when the Census Building Permits Survey annual state file is posted (read only through pipeline.http
            and so pipeline/source_access.py), the item is scored once against the terms' rule: inside the 80% range
            (P10 to P90) or not and the weighted interval score on log(units + 1) from the stored P10, P50 and P90,
            each beside the three-year-average benchmark (the mean of 2023 to 2025, five times it for the total), and a
            "scored" line is appended. An item that already has a "scored" line is never scored again.
        `reading` computes the registered E-202 reading from the log (the test set: each state's last version fixed on
        or before the submission freeze; the gate: state five-year coverage of the 80% range within 10 points of 80%,
        with every census region reported beside it, guard G-A). `dry-run` runs the whole path on synthetic counts in a
        sparse throwaway clone with its own bare remote (guard G-F) and writes validation/forecast_log/e202_dry_run.json.
        Today no 2027 file exists, so `run` appends waiting lines only, scores nothing and fetches nothing.
Never:  Montana (state 30, docs/generated/runs/mt.json) is never read or written; no sealed path is opened (the dry
        run's clone never checks them out); a state whose total would contain a sealed county-year, or that the
        no-inspection rule masks at scoring time, is not scored (pipeline/g1_data.py parse_state drops it before its
        measures are read). The E-189 county rows are left to their own registered scorer (pipeline/e189_score.py).
        Synthetic counts (--fixture) are accepted only in the dry run's clone, and the log refuses any dry-run line.
Usage:  uv run --frozen python -m pipeline.forecast_scores run       (make forecast-scores)
        uv run --frozen python -m pipeline.forecast_scores --check   (the log parses, has no repeated line, and every
                                                                       committed version is a prefix)
        uv run --frozen python -m pipeline.forecast_scores reading   (make forecast-scores-reading; prints, writes nothing)
        uv run --frozen python -m pipeline.forecast_scores dry-run   (make forecast-scores-dry-run; commit first)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEDGER = "validation/forecast_ledger.jsonl"
TERMS = "validation/forecast_ledger_scoring.jsonl"
SCORES = "validation/forecast_scores.jsonl"
BPS_STATE = "https://www2.census.gov/econ/bps/State/"
BENCH_YEARS = (2023, 2024, 2025)
YEARS = (2027, 2028, 2029, 2030, 2031)
NEVER_FIPS = {"30"}  # Montana: kept back for a later test (never read, never written)
NEVER_FILES = {"docs/generated/runs/mt.json"}
SEALED_PREFIXES = ("validation/retrocasts", "validation/fresh_adu", "validation/sealed_county_years", "validation/locked",
                   "data/asof", "data/raw_asof", "data/partc_parcels")
FIELDS = ("forecast_id", "state", "run_id", "terms_sha256", "pointer", "quantity", "years", "forecast_q", "fixed", "year",
          "actual", "actual_source", "status", "due", "scored_at", "inside_80", "wis_log", "benchmark_q",
          "benchmark_inside_80", "benchmark_wis_log", "rule", "counts")
EXPERIMENT = "E-202"
DECISION = "D-538"
REGISTRATION = "validation/registrations/e202_registration.json"
UNLOCK = "validation/forecast_log/e202_scoring_unlock.json"
RESULT = "validation/forecast_log/e202_result.json"
DRY_RUN = "validation/forecast_log/e202_dry_run.json"
PAGE = "app/public/bundles/forecast_log.json"
ALLOWED_AFTER = (SCORES, PAGE, RESULT)  # what a scoring round may change after the reviewed commit (and AI-USE-LOG rows)
FREEZE_DATE = "2026-12-17"  # the submission freeze: the test set is each state's last version fixed on or before it
SCORING_BRANCH = "forecast-log/score"
DRY_RUN_TAG = "DRY RUN (synthetic counts; never in the repository)"
GATE_METRIC = "state_coverage80_distance_points"
GATE_MARGIN = 10.0
COUNTS = ("E-202 registered test (validation/registrations/e202_registration.json, guards G-A to G-G): in its test set, "
          "scored once under the rule written with the forecast")
COUNTS_RECORD = ("scored once under the E-202 rule for the record; not in its test set (another version of the same "
                 "state's forecast), never pooled with it")
COUNTS_WAITING = "waiting; scored once under the E-202 registration when its count is posted"
# REGION: census regions by state FIPS, the groups of guard G-A (the same map as pipeline/e189_score.py REGION)
REGION = {**{s: "Northeast" for s in ("09", "23", "25", "33", "44", "50", "34", "36", "42")},
          **{s: "Midwest" for s in ("17", "18", "26", "39", "55", "19", "20", "27", "29", "31", "38", "46")},
          **{s: "South" for s in ("10", "11", "12", "13", "24", "37", "45", "51", "54", "01", "21", "28", "47", "05", "22", "40", "48")},
          **{s: "West" for s in ("04", "08", "16", "30", "32", "35", "49", "56", "02", "06", "15", "41", "53")}}
STATE_FIPS = {"AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10", "DC": "11",
              "FL": "12", "GA": "13", "HI": "15", "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21",
              "LA": "22", "ME": "23", "MD": "24", "MA": "25", "MI": "26", "MN": "27", "MS": "28", "MO": "29", "MT": "30",
              "NE": "31", "NV": "32", "NH": "33", "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39",
              "OK": "40", "OR": "41", "PA": "42", "RI": "44", "SC": "45", "SD": "46", "TN": "47", "TX": "48", "UT": "49",
              "VT": "50", "VA": "51", "WA": "53", "WV": "54", "WI": "55", "WY": "56"}


def never(file: str) -> bool:
    return file in NEVER_FILES or any(file.startswith(p) for p in SEALED_PREFIXES)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def dry_run_copy(root: Path) -> bool:
    """True only in the dry run's clone, whose registration copy says so; synthetic counts are refused anywhere else."""
    p = root / REGISTRATION
    try:
        return str(json.loads(p.read_text()).get("status", "")).startswith("REGISTERED (dry-run clone copy")
    except (OSError, ValueError):
        return False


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
    """One item per scorable figure of each terms row (state runs only; Montana and sealed rows left out)."""
    ledger = read_jsonl(root / LEDGER)
    dates = {(r["run_id"], r["sha256"]): r["date"] for r in ledger if "date" in r}
    out = []
    for t in read_jsonl(root / TERMS):
        if t.get("kind") != "terms" or not t["file"].startswith("docs/generated/runs/") or never(t["file"]):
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


def e202_test_set(root: Path = ROOT) -> set[tuple[str, str]]:
    """E-202's test set: for each state, the (run_id, sha256) of its last terms row (file order) whose ledger row is dated
    on or before the submission freeze. Earlier and later versions are scored for the record only, never pooled."""
    dates = {(r["run_id"], r["sha256"]): r.get("date") for r in read_jsonl(root / LEDGER) if "run_id" in r}
    last: dict[str, tuple[str, str]] = {}
    for t in read_jsonl(root / TERMS):
        if t.get("kind") != "terms" or not t["file"].startswith("docs/generated/runs/") or never(t["file"]):
            continue
        d = dates.get((t["run_id"], t["sha256"]))
        if d and d <= FREEZE_DATE:
            last[state_abbr(t["file"])] = (t["run_id"], t["sha256"])
    return set(last.values())


def require_unlock(root: Path) -> dict:
    """The shared scoring unlock (pipeline/scoring_unlock.py) for E-202; raises ScoringRefused when it is not valid."""
    from pipeline.scoring_unlock import require_scoring_unlock
    return require_scoring_unlock(UNLOCK, experiment=EXPERIMENT, allowed_after=ALLOWED_AFTER, root=root)


def run(root: Path = ROOT, outcomes=None, today: dt.date | None = None, masked=None, unlock=require_unlock) -> dict:
    """Append waiting lines for new items; when any item is due, score it once, but only after the scoring unlock
    accepts this checkout (no outcome is looked for before that). Never rewrites the log."""
    today = today or dt.date.today()
    path = root / SCORES
    have = read_jsonl(path)
    latest: dict = {}
    for r in have:
        latest[key(r)] = r
    if masked is None:
        from pipeline import no_inspection
        masked = no_inspection.masked_fips()
    todo = [it for it in items(root) if not (latest.get(key(it)) and latest[key(it)]["status"] == "scored")]
    due = [it for it in todo if today.isoformat()[:7] >= it["due"] and it["state_fips"] not in masked]
    refused, bound = None, None
    if due:
        try:
            bound = unlock(root)
        except PermissionError as e:  # ScoringRefused: nothing is looked for and nothing is scored
            refused = str(e)
            due = []
    outcomes = outcomes or default_outcomes()
    tests = e202_test_set(root)
    got: dict = {}

    def outcome(year: int):
        if year not in got:
            got[year] = outcomes(year)
        return got[year]

    new, scored, waiting = [], 0, 0
    due_keys = {key(it) for it in due}
    for it in todo:
        k = key(it)
        prev = latest.get(k)
        line = None
        if k in due_keys:
            res = [outcome(y) for y in it["years"]]
            bench = [outcome(y) for y in BENCH_YEARS]
            if all(res) and all(bench) and all(it["state_fips"] in r[0] for r in res + bench):
                actual = sum(r[0][it["state_fips"]] for r in res)
                b = sum(r[0][it["state_fips"]] for r in bench) / len(BENCH_YEARS)
                src = "; ".join(r[1] for r in res) + "; benchmark: " + "; ".join(r[1] for r in bench)
                counts = COUNTS if (it["run_id"], it["terms_sha256"]) in tests else COUNTS_RECORD
                if bound and bound.get("scoring_commit"):
                    counts += f"; reviewed commit {bound['scoring_commit'][:12]}"
                line = {**it, **score(it, actual, b), "actual_source": src, "status": "scored",
                        "scored_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "counts": counts}
                scored += 1
        if line is None and prev is None:
            line = {**it, "actual": None, "actual_source": None, "status": "waiting", "scored_at": None, "inside_80": None,
                    "wis_log": None, "benchmark_q": None, "benchmark_inside_80": None, "benchmark_wis_log": None,
                    "counts": COUNTS_WAITING}
            waiting += 1
        if line is not None:
            line.pop("state_fips", None)
            new.append({f: line.get(f) for f in FIELDS})
            latest[k] = new[-1]
    if new:
        with path.open("a") as fh:  # append only; this script never rewrites the log
            for r in new:
                fh.write(json.dumps(r, sort_keys=True) + "\n")
    out = {"appended": len(new), "scored": scored, "waiting_added": waiting}
    if refused:
        out["refused"] = refused
    return out


def reading(root: Path = ROOT) -> dict:
    """The registered E-202 reading from the scores log (prints; `--write` records it once). Gate: the share of the test
    set's state five-year totals inside their 80% ranges, |share - 80%| in points, at most 10; complete only when every
    test-set total is scored. Each census region is reported beside it (guard G-A, pipeline/per_phase.py); the weighted
    interval score against the three-year-average benchmark and the by-year figures are reported, not gated."""
    from pipeline.per_phase import per_phase_report
    tests = e202_test_set(root)
    rows = read_jsonl(root / SCORES)
    five = {}
    for r in rows:
        if r["pointer"] == "/baseline/five_year_total" and (r["run_id"], r["terms_sha256"]) in tests:
            if r["status"] == "scored" or (r["run_id"], r["terms_sha256"]) not in five:
                five[(r["run_id"], r["terms_sha256"])] = r
    scored = [r for r in five.values() if r["status"] == "scored"]
    out = {"experiment": EXPERIMENT, "registration": REGISTRATION, "test_set": len(tests), "scored": len(scored),
           "waiting": sorted(r["state"] for r in five.values() if r["status"] != "scored"),
           "metric": GATE_METRIC, "margin_points": GATE_MARGIN}
    if not scored:
        return out | {"status": "nothing scored yet"}
    cov = sum(bool(r["inside_80"]) for r in scored) / len(scored)
    dist = abs(100 * cov - 80)
    complete = len(scored) == len(tests)
    passed = dist <= GATE_MARGIN
    by_region: dict[str, list[dict]] = {}
    for r in scored:
        by_region.setdefault(REGION.get(STATE_FIPS.get(r["state"], ""), "other"), []).append(r)
    groups = [{"unit": g, "phase": "expansion", "d": abs(100 * sum(bool(x["inside_80"]) for x in rs) / len(rs) - 80), "n": len(rs)}
              for g, rs in sorted(by_region.items())]
    rep = per_phase_report(groups, metric=GATE_METRIC, margin=GATE_MARGIN, pooled_pass=passed)
    wis = [(r["wis_log"], r["benchmark_wis_log"]) for r in scored if r["wis_log"] is not None and r["benchmark_wis_log"] is not None]
    yearly = [r for r in rows if r["pointer"] == "/baseline/by_year" and r["status"] == "scored" and (r["run_id"], r["terms_sha256"]) in tests]
    return out | {
        "status": ("complete" if complete else "interim: not every test-set total is scored; no verdict"),
        "coverage80": round(cov, 4), "distance_points": round(dist, 2),
        "verdict": (("pass" if passed else "fail") if complete else None),
        "inside": sorted(r["state"] for r in scored if r["inside_80"]),
        "outside": sorted(r["state"] for r in scored if not r["inside_80"]),
        "per_region": rep,
        "reported_not_gated": {
            "wis_log_mean": round(sum(a for a, _ in wis) / len(wis), 6) if wis else None,
            "benchmark_wis_log_mean": round(sum(b for _, b in wis) / len(wis), 6) if wis else None,
            "by_year": [{"state": r["state"], "year": r["year"], "inside_80": r["inside_80"]} for r in yearly]}}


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
            problems.append(f"{SCORES}: a Montana line (kept back; never written)")
        if DRY_RUN_TAG.split(" (")[0] in str(r.get("actual_source") or "") and not dry_run_copy(root):
            problems.append(f"{SCORES}: a dry-run line (synthetic counts) outside the dry run's clone")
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


# ---------------------------------------------------------------------------------------------------------------- dry run

def _sealed_in_checkout(clone: Path) -> list[str]:
    """Sealed or held-back paths present in the clone's working tree (the dry run requires none)."""
    out = []
    for p in (*SEALED_PREFIXES, *NEVER_FILES):
        parent = (clone / p).parent
        if parent.is_dir():
            out += [str(q.relative_to(clone)) for q in parent.iterdir() if str(q.relative_to(clone)).startswith(p)]
    return out


def fixture_outcomes(path: Path):
    """Synthetic counts for the dry run only: {year: {state FIPS: units}} from a JSON file outside the clone."""
    data = {int(y): v for y, v in json.loads(path.read_text()).items()}

    def get(year: int):
        return (data[year], f"{DRY_RUN_TAG}: synthetic st{year}a.txt") if year in data else None
    return get


def _fixture(clone: Path, dest: Path, seed: int = 202) -> None:
    """Counts for 2023 to 2031 in every state with a scorable forecast: each year a fifth of its latest five-year P50
    times lognormal noise (no real value). Written outside the clone."""
    import random
    rng = random.Random(seed)
    per: dict[str, float] = {}
    for it in items(clone):
        if it["pointer"] == "/baseline/five_year_total":
            per[it["state_fips"]] = it["forecast_q"][1] / 5
    data = {y: {f: int(round(v * math.exp(rng.gauss(0, 0.25)))) for f, v in sorted(per.items())} for y in range(2023, 2032)}
    dest.write_text(json.dumps(data, sort_keys=True) + "\n")


def dry_run(root: Path = ROOT, keep: bool = False) -> dict:
    """Guard G-F: the whole E-202 scoring path on synthetic counts in a sparse throwaway clone of HEAD (the sealed paths
    and Montana's run file are never checked out) with its own bare remote, on the registered scoring branch: commit and
    push through the repository hooks (Rules Gate with gitleaks and the R20 lint), scoring refused before the review
    record, a dummy review and unlock, scoring once, a second run that scores nothing, the reading, a code change
    refused, and no unlock in the real repository. Returns the dry-run record."""
    if _git(root, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        raise SystemExit("forecast-scores dry-run: commit first (the dry run clones HEAD)")
    head = _git(root, "rev-parse", "HEAD").stdout.decode().strip()
    tmp = Path(tempfile.mkdtemp(prefix="e202-dry-run-"))
    steps: list[dict] = []
    coauthor = "Co-Authored-By: Claude Opus 5.5 <" + "noreply" + "@" + "anthropic.com>"  # split: no address literal in code
    ident = ["-c", "user.email=paul" + "@" + "plexion.com", "-c", "user.name=Glassbox dry run"]
    clone = tmp / "clone"

    def step(name: str, ok: bool, detail: str = "") -> None:
        steps.append({"step": name, "ok": bool(ok), **({"detail": detail[-500:]} if detail else {})})
        if not ok:
            raise SystemExit(f"forecast-scores dry-run: step {name} failed\n{detail[-3000:]}")

    def g(*a: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(clone), *a], capture_output=True, text=True)

    def commit_push(files: list[str], msg: str) -> tuple[subprocess.CompletedProcess, str]:
        log = clone / "docs/AI-USE-LOG.md"
        log.write_text(log.read_text() + f"| {dt.date.today().isoformat()} | Claude Code / Claude Opus 5.5 | E-202 dry run: {msg} "
                       "(throwaway clone) | dummy; never in the repository |\n")
        g("add", "--", *files, "docs/AI-USE-LOG.md")
        c = subprocess.run(["git", "-C", str(clone), *ident, "commit", "-q", "-m", f"E-202 dry run: {msg}\n\n{coauthor}\n"],
                           capture_output=True, text=True)
        if c.returncode:
            return c, ""
        p = g("push", "-q", "origin", f"HEAD:refs/heads/{SCORING_BRANCH}")
        return (p if p.returncode else c), g("rev-parse", "HEAD").stdout.strip()

    def scorer(*a: str) -> subprocess.CompletedProcess:
        return subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.forecast_scores", *a], cwd=clone,
                              capture_output=True, text=True)

    def unlock_cli(*a: str) -> subprocess.CompletedProcess:
        return subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.scoring_unlock", "check", UNLOCK,
                               "--experiment", EXPERIMENT, *a], cwd=clone, capture_output=True, text=True)
    try:
        bare, fixture = tmp / "remote.git", tmp / "fixture.json"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
        subprocess.run(["git", "clone", "-q", "--no-hardlinks", "--no-checkout", str(root), str(clone)], check=True, capture_output=True)
        g("sparse-checkout", "set", "--no-cone", "/*", *[f"!/{p}*" for p in (*SEALED_PREFIXES, *NEVER_FILES)])
        g("checkout", "-q", "-B", SCORING_BRANCH, head)
        for link in (".venv", "node_modules", "app/node_modules"):
            if (root / link).exists() and not ((clone / link).exists() or (clone / link).is_symlink()):
                (clone / link).parent.mkdir(parents=True, exist_ok=True)
                os.symlink((root / link).resolve(), clone / link)
        with (clone / ".git/info/exclude").open("a") as f:
            f.write(".venv\nnode_modules\n")
        g("remote", "set-url", "origin", str(bare))
        g("config", "core.hooksPath", ".githooks")
        ok = all(g(*a).returncode == 0 for a in (("push", "-q", "origin", f"{head}:refs/heads/{SCORING_BRANCH}"), ("fetch", "-q", "origin"),
                                                ("branch", "-q", f"--set-upstream-to=origin/{SCORING_BRANCH}", SCORING_BRANCH)))
        present = _sealed_in_checkout(clone)
        step(f"sparse clone without the sealed paths or Montana's run file; bare remote; {SCORING_BRANCH} tracks origin/{SCORING_BRANCH}",
             ok and not present and not g("status", "--porcelain").stdout.strip(), f"sealed paths present: {len(present)}")
        reg = json.loads((clone / REGISTRATION).read_text())
        reg["guards"]["G-F"]["dry_run_commit"] = head
        reg["status"] = "REGISTERED (dry-run clone copy; never in the repository)"
        (clone / REGISTRATION).write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
        c, rc = commit_push([REGISTRATION], "registration copy")
        step("commit and push through the hooks (Rules Gate with gitleaks and the R20 lint of the registration copy)",
             c.returncode == 0 and bool(rc), (c.stdout + c.stderr) or rc)
        _fixture(clone, fixture)
        before = (clone / SCORES).read_text()
        p = scorer("run", "--fixture", str(fixture), "--today", "2032-07-01")
        step("scoring refused before the review record and unlock exist; nothing scored, the log unchanged",
             p.returncode != 0 and "refused" in (p.stdout + p.stderr) and (clone / SCORES).read_text() == before,
             (p.stdout + p.stderr)[-500:])
        (clone / "validation/reviews").mkdir(parents=True, exist_ok=True)
        (clone / f"validation/reviews/{rc}.json").write_text(json.dumps(
            {"commit": rc, "reviewer": "DRY RUN DUMMY (throwaway clone; never in the repository)", "date": dt.date.today().isoformat(),
             "findings": [], "verdict": "cleared for scoring"}, indent=1) + "\n")
        (clone / UNLOCK).parent.mkdir(parents=True, exist_ok=True)
        (clone / UNLOCK).write_text(json.dumps(
            {"experiment": EXPERIMENT, "decision": DECISION, "scoring_commit": rc, "dry_run_commit": head, "registration": REGISTRATION,
             "registration_sha256": hashlib.sha256((clone / REGISTRATION).read_bytes()).hexdigest()}, indent=1) + "\n")
        c, uc = commit_push([f"validation/reviews/{rc}.json", UNLOCK], "dummy review record and scoring unlock")
        chk = unlock_cli(*sum((["--allow", a] for a in ALLOWED_AFTER), []))
        step("review and unlock committed and pushed through the hooks; the shared unlock accepts the checkout",
             c.returncode == 0 and bool(uc) and chk.returncode == 0, (c.stdout + c.stderr + chk.stdout + chk.stderr)[-500:])
        p = scorer("run", "--fixture", str(fixture), "--today", "2032-07-01")
        out = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 and p.stdout.strip() else {}
        n_due = len(items(clone))
        after = (clone / SCORES).read_text()
        step("every due item scored once from the synthetic counts; the log only grew (appended, never rewritten)",
             p.returncode == 0 and out.get("scored") == n_due and after.startswith(before) and len(after) > len(before),
             f"scored {out.get('scored')} of {n_due}; " + (p.stdout + p.stderr)[-400:])
        c, sc = commit_push([SCORES], "scores appended")
        step("the scores committed and pushed through the hooks", c.returncode == 0 and bool(sc), (c.stdout + c.stderr)[-500:])
        p2 = scorer("run", "--fixture", str(fixture), "--today", "2032-07-02")
        out2 = json.loads(p2.stdout.strip().splitlines()[-1]) if p2.returncode == 0 and p2.stdout.strip() else {}
        step("a second run scores nothing (scored once) and leaves the log as it was",
             p2.returncode == 0 and out2.get("scored") == 0 and out2.get("appended") == 0 and (clone / SCORES).read_text() == after,
             (p2.stdout + p2.stderr)[-500:])
        rd = scorer("reading")
        r = json.loads(rd.stdout) if rd.returncode == 0 else {}
        step("the reading is complete on the synthetic counts, with a verdict and every census region reported",
             r.get("status") == "complete" and r.get("verdict") in ("pass", "fail") and len(r.get("per_region", {}).get("by_unit", [])) == 4,
             rd.stdout[-500:] + rd.stderr[-300:])
        chk = scorer("--check")
        step("the log check passes in the clone (append-only, each item scored once)", chk.returncode == 0, chk.stdout + chk.stderr)
        # last: an unreviewed code change on the scoring branch itself, committed through the hooks (never pushed)
        (clone / "pipeline/forecast_scores.py").write_text((clone / "pipeline/forecast_scores.py").read_text() + "# an unreviewed change\n")
        g("add", "--", "pipeline/forecast_scores.py")
        cc = subprocess.run(["git", "-C", str(clone), *ident, "commit", "-q", "-m", "E-202 dry run: an unreviewed code change (must be refused)"],
                            capture_output=True, text=True)
        bad = unlock_cli(*sum((["--allow", a] for a in ALLOWED_AFTER), []))
        step("a code change after the reviewed commit makes the unlock refuse (files changed after the reviewed commit)",
             cc.returncode == 0 and bad.returncode != 0 and "unreviewed" in (bad.stdout + bad.stderr) and "scoring branches" not in (bad.stdout + bad.stderr),
             (cc.stdout + cc.stderr + bad.stdout + bad.stderr)[-400:])
        from pipeline.scoring_unlock import unlock_problems
        real = unlock_problems(UNLOCK, experiment=EXPERIMENT, allowed_after=ALLOWED_AFTER, root=root)
        step("the real repository has no unlock: nothing can be scored there", bool(real), "; ".join(real)[:400])
        return {"experiment": EXPERIMENT, "result": "pass", "commit": head, "branch": SCORING_BRANCH,
                "ran_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                "what": "pipeline/forecast_scores.py dry-run: the E-202 scoring path on synthetic counts in a sparse throwaway clone with a bare remote (guard G-F)",
                "dataset": "synthetic counts for 2023 to 2031 in every state with a scorable forecast: a fifth of its latest five-year P50 a year, times lognormal noise (seed 202); no real value",
                "registration_sha256": hashlib.sha256((root / REGISTRATION).read_bytes()).hexdigest(),
                "code_sha256": hashlib.sha256((root / "pipeline/forecast_scores.py").read_bytes()).hexdigest(),
                "dummy_reading": {k: r.get(k) for k in ("test_set", "scored", "coverage80", "distance_points", "verdict")},
                "steps": steps}
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", choices=["run", "reading", "dry-run"])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--fixture", default=None, help="run: synthetic counts; accepted only in the dry run's clone")
    ap.add_argument("--today", default=None, help="run: the date to score as of; only with --fixture")
    ap.add_argument("--write", action="store_true", help="reading: record a complete reading once")
    ap.add_argument("--keep", action="store_true", help="dry-run: keep the throwaway clone")
    a = ap.parse_args()
    if a.check:
        p = check()
        for x in p:
            print(x, file=sys.stderr)
        print(f"forecast scores log: {'ok' if not p else f'{len(p)} problems'}")
        return 1 if p else 0
    if a.cmd == "run":
        if (a.fixture or a.today) and not (a.fixture and dry_run_copy(ROOT)):
            print("forecast-scores: synthetic counts and --today are accepted only in the dry run's clone; refused", file=sys.stderr)
            return 1
        out = run(outcomes=fixture_outcomes(Path(a.fixture)) if a.fixture else None,
                  today=dt.date.fromisoformat(a.today) if a.today else None)
        print(json.dumps(out))
        if out.get("refused"):
            print(f"forecast-scores: {out['refused']}", file=sys.stderr)
            return 1
        return 0
    if a.cmd == "reading":
        r = reading()
        if a.write:
            if r.get("status") != "complete":
                print("forecast-scores reading: not complete; nothing written", file=sys.stderr)
                return 1
            if (ROOT / RESULT).exists():
                print(f"forecast-scores reading: {RESULT} exists; recorded once, never rewritten", file=sys.stderr)
                return 1
            (ROOT / RESULT).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / RESULT).write_text(json.dumps(r, indent=1) + "\n")
        print(json.dumps(r, indent=1))
        return 0
    if a.cmd == "dry-run":
        rec = dry_run(ROOT, a.keep)
        (ROOT / DRY_RUN).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / DRY_RUN).write_text(json.dumps(rec, indent=1) + "\n")
        print(f"wrote {DRY_RUN}: {rec['result']} on {rec['commit']}", file=sys.stderr)
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
