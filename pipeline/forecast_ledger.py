"""Forecast ledger (D-273): an append-only, committed record of every published forecast.

What:   validation/forecast_ledger.jsonl holds one JSON row per published forecast: the run ID, the published run file,
        the date it was recorded, the file's SHA-256 and the model code hash. A published forecast is a run extract in
        docs/generated/runs/ that carries a run_id (the runs behind the briefs, the Policy Scenario Comparison and the
        Overview). The date is the UTC date of the run file's last commit (today's date for a file not yet committed).
        `append` adds a row for each published run whose file hash is not yet in the ledger; it never edits or removes
        a row. `--check` fails if a published run is missing from the ledger, if a row repeats or does not parse, or if
        any committed version of the ledger (every commit that touched it, HEAD included) is not an unchanged prefix of
        the working file (rows were edited or removed). Where two lines of history each appended rows and were merged,
        a version may instead appear unchanged and in order with only rows from other committed versions among its
        own (D-320). A row may carry "replaces" (the run ID, file and SHA-256 of an earlier row it supersedes, and why;
        D-450); the earlier row stays unchanged.
Why:    A forecast can be checked against its outcome later only if what was published, and when, is fixed in a record
        that cannot be quietly rewritten. Git history already holds every run file; the ledger lists them in one place
        with their hashes, and history rewrites are refused (D-262).
Inputs: docs/generated/runs/*.json (published run extracts), git (the date a file was last committed, and HEAD's ledger).
Output: validation/forecast_ledger.jsonl.
Usage:  uv run --frozen python -m pipeline.forecast_ledger append   # after publishing runs (make briefs-runs), before committing
        uv run --frozen python -m pipeline.forecast_ledger --check  # make test runs the same check
Scoring terms (D-362): validation/forecast_ledger_scoring.jsonl, append-only like the ledger, says for each ledger row
        that can be scored what would be scored (the target and its JSON Pointer in the published file), when it
        resolves, from which outcome file and under which rule; and records, in one note row, that the prospective
        entry planned under D-348 was dropped. Rows that cannot be scored (a bill's or lever's added homes are a
        difference against a path that will not be observed; lens and durability files carry no forecast) get no
        terms. The terms are not a registration: a score counts only under a registration with guards G-A to G-G
        (docs/TEST-GUARDS.md). `terms` appends terms for the current published state runs and the E-189 forecast rows
        not yet covered; `--check` also fails if a terms row does not name a ledger row, lacks a field, repeats, or an
        earlier committed version of the file was edited.
No-inspection rule (D-157): only file hashes and identifiers are recorded; masked states are never published here.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from tools.published_names import held_back

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "docs/generated/runs"
LEDGER = ROOT / "validation/forecast_ledger.jsonl"
REL = "validation/forecast_ledger.jsonl"


def published(root: Path = ROOT) -> list[dict]:
    """Published run extracts: run files in docs/generated/runs/ that carry a run_id."""
    out = []
    for f in sorted((root / "docs/generated/runs").glob("*.json")):
        if held_back(f.name):  # D-536 follow-up: a held-back state's run file is sealed; skipped by name, never opened
            continue
        doc = json.loads(f.read_text())
        if isinstance(doc, dict) and doc.get("run_id"):
            out.append({"run_id": doc["run_id"], "file": f.relative_to(root).as_posix(),
                        "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
                        "model_code_sha256": (doc.get("reproduce") or {}).get("model_code_sha256")})
    return out


def read_rows(text: str) -> list[dict]:
    return [json.loads(ln) for ln in text.splitlines() if ln.strip()]


def parse_problems(text: str) -> list[str]:
    out = []
    for k, ln in enumerate(text.splitlines(), 1):
        if ln.strip():
            try:
                json.loads(ln)
            except json.JSONDecodeError as e:
                out.append(f"{REL}:{k}: not JSON ({e.msg})")
    return out


def committed_date(root: Path, rel: str) -> str | None:
    """UTC date of the last commit that touched `rel` with its current content, or None if it is uncommitted or changed."""
    try:
        if subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=root).returncode != 0:
            return None
        r = subprocess.run(["git", "log", "-1", "--format=%cI", "--", rel], cwd=root, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    s = r.stdout.strip()
    return dt.datetime.fromisoformat(s).astimezone(dt.timezone.utc).date().isoformat() if s else None


def append(root: Path = ROOT) -> list[dict]:
    path = root / REL
    rows = read_rows(path.read_text()) if path.exists() else []
    seen = {(r["run_id"], r["sha256"]) for r in rows}
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    new = []
    for p in published(root):
        if (p["run_id"], p["sha256"]) in seen:
            continue
        new.append({"run_id": p["run_id"], "file": p["file"], "date": committed_date(root, p["file"]) or today,
                    "sha256": p["sha256"], "model_code_sha256": p["model_code_sha256"]})
    if new:
        if path.exists() and path.read_bytes() and not path.read_bytes().endswith(b"\n"):
            raise SystemExit(f"{REL} does not end in a newline: fix the last row by hand before appending")
        with path.open("a") as fh:
            for r in new:
                fh.write(json.dumps(r, sort_keys=True) + "\n")
    return new


def _show(root: Path, rev: str, rel: str = REL) -> str | None:
    v = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=root, capture_output=True, text=True)
    return v.stdout if v.returncode == 0 else None


def merge_parent_texts(root: Path, h: str, rel: str = REL) -> list[str] | None:
    """The ledger in each parent of commit h when h is a merge; None for an ordinary commit."""
    r = subprocess.run(["git", "rev-list", "--parents", "-n", "1", h], cwd=root, capture_output=True, text=True)
    parents = r.stdout.split()[1:] if r.returncode == 0 else []
    return [_show(root, p, rel) or "" for p in parents] if len(parents) > 1 else None


def committed_versions(root: Path, head: str = "HEAD", rel: str = REL) -> list[tuple[str, str]]:
    """(commit, text) for every commit that touched the ledger, in `head`'s history; empty outside git."""
    try:
        r = subprocess.run(["git", "log", "--format=%H", head, "--", rel], cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            return []
        out = []
        for h in r.stdout.split():
            v = subprocess.run(["git", "show", f"{h}:{rel}"], cwd=root, capture_output=True, text=True)
            if v.returncode == 0:  # a commit that deleted the file has no version
                out.append((h, v.stdout))
            else:
                out.append((h, ""))
        return out
    except OSError:
        return []


def check(root: Path = ROOT) -> list[str]:
    path = root / REL
    if not path.exists():
        return [f"{REL} is missing: run python -m pipeline.forecast_ledger append"]
    text = path.read_text()
    problems = parse_problems(text)
    if problems:
        return problems
    rows = read_rows(text)
    keys = [(r["run_id"], r["sha256"]) for r in rows]
    if len(keys) != len(set(keys)):
        problems.append(f"{REL}: a row is repeated")
    base = {"run_id", "file", "date", "sha256", "model_code_sha256"}
    for r in rows:
        # D-450: a row may also say which earlier row it replaces ("replaces": that row's run ID, file and SHA-256, and
        # why); the earlier row stays in the ledger, unchanged, and must be present
        if set(r) != base and set(r) != base | {"replaces"}:
            problems.append(f"{REL}: row {r.get('run_id')} has fields {sorted(r)}")
        elif "replaces" in r:
            rep = r["replaces"]
            if not isinstance(rep, dict) or set(rep) != {"run_id", "file", "sha256", "reason"}:
                problems.append(f"{REL}: row {r.get('run_id')} has a malformed replaces field")
            elif (rep["run_id"], rep["sha256"]) not in set(keys) or rep["run_id"] == r["run_id"]:
                problems.append(f"{REL}: row {r.get('run_id')} replaces a row that is not in the ledger")
    for p in published(root):
        if (p["run_id"], p["sha256"]) not in set(keys):
            problems.append(f"{p['file']} (run {p['run_id']}) is published but not in {REL}: run python -m pipeline.forecast_ledger append")
    return problems + append_only_problems(root, REL, text) + terms_problems(root, rows)


def append_only_problems(root: Path, rel: str, text: str) -> list[str]:
    """Every committed version of `rel` is an unchanged prefix of `text` (or, after a merge of two appending lines, its
    rows stand unchanged and in order with only rows of other committed versions among them; D-320)."""
    problems: list[str] = []
    versions = committed_versions(root, rel=rel)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    known = {ln for _h, old in versions for ln in old.splitlines() if ln.strip()}
    # A merge in progress (git merge --no-commit): the incoming line's committed rows count as known, so its rows may
    # sit after or among this line's; its versions are checked once the merge is committed.
    if (root / ".git").exists() and subprocess.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=root,
                                                    capture_output=True).returncode == 0:
        known |= {ln for _h, old in committed_versions(root, "MERGE_HEAD", rel) for ln in old.splitlines() if ln.strip()}
    present = set(lines)
    for h, old in versions:
        if text.startswith(old):
            continue
        mine = [ln for ln in old.splitlines() if ln.strip()]
        parents = merge_parent_texts(root, h, rel)
        if parents is not None and set(mine) == {ln for t in parents for ln in t.splitlines() if ln.strip()} \
                and set(mine) <= present:
            # A merge commit's ledger only combines its parents' rows (nothing new, nothing lost); the order it chose
            # between the two lines carries no record of its own, and each parent's version is checked itself (D-320).
            continue
        # A merge of two lines that each appended rows (D-320): the version still stands if every row it committed is
        # in the file unchanged and in the same order, and every row placed among them came from another committed
        # version (the other line), so nothing was edited, removed or slipped in.
        mine = [ln for ln in old.splitlines() if ln.strip()]
        k, ok = 0, True
        for ln in lines:
            if k < len(mine) and ln == mine[k]:
                k += 1
            elif k < len(mine) and ln not in known:
                ok = False
                break
        if k < len(mine) or not ok:
            problems.append(f"{rel} is append-only: rows committed at {h[:12]} were edited or removed")
    return problems


# --------------------------------------------------------------------------- scoring terms (D-362)

TERMS = "validation/forecast_ledger_scoring.jsonl"
TERMS_FIELDS = {"kind", "decision", "run_id", "sha256", "file", "target", "pointers", "resolution", "resolution_date", "outcome_source",
                "scoring_rule", "status"}
NOTE_FIELDS = {"kind", "decision", "id", "text"}
STATUS = ("terms recorded, not registered: a score counts only under a registration with guards G-A to G-G (docs/TEST-GUARDS.md), "
          "written before the outcome file is posted")
STATE_RULE = ("inside the 80% range (P10 to P90) or not, and the weighted interval score on log(units + 1) from the stored P10, P50 and P90 "
              "(as E-189, pipeline/protocol_v2.py), each beside the same scores of the three-year-average benchmark (five times the mean "
              "of the last three annual counts known when the run was made, 2023 to 2025); a forecast of current law, so a state that enacts a reform the run "
              "models is scored on current law only with that disclosed")
E189_RULE = ("county 80% coverage and the weighted interval score on log(units + 1), freeze-3 arm and D-336 arm, exactly as E-189 scored 2026 "
             "(validation/registrations/e189_registration.json), on the 2027 annual county file")
DROPPED_NOTE = {"kind": "note", "decision": "D-362", "id": "prospective-entry-dropped",
                "text": ("The one prospective-ledger entry kept under D-348, the only accuracy work left after that ruling, was dropped: it was not "
                         "built, nothing was registered for it and nothing was scored. The origin-2025 ledger of the freeze-4 candidate "
                         "(docs/FREEZE-4-IMPLEMENTATION.md item 17) was never built because the candidate failed (E-188, D-332). The only "
                         "forecasts beyond 2026 with recorded terms are the published state runs and the E-189 rows for 2027 listed here.")}


def scorable(root: Path, rows: list[dict]) -> list[dict]:
    """Terms for the ledger rows that can be scored: each published state run as it stands now (its current file hash),
    and the E-189 forecast rows (their 2027 county figures)."""
    cur = {(p["run_id"], p["sha256"]) for p in published(root)}
    out = []
    for r in rows:
        f = r["file"]
        name = Path(f).stem
        if f.startswith("docs/generated/runs/") and len(name) == 2 and (r["run_id"], r["sha256"]) in cur:
            doc = json.loads((root / f).read_text())
            base = doc.get("baseline") or {}
            if doc.get("forecast_years") != [2027, 2028, 2029, 2030, 2031] or "five_year_total" not in base:
                continue
            ptrs = ["/baseline/five_year_total"] + (["/baseline/by_year"] if "by_year" in base else [])
            out.append({"kind": "terms", "decision": "D-362", "run_id": r["run_id"], "sha256": r["sha256"], "file": f,
                        "target": f"housing units authorized by building permits, state {doc.get('state_fips')}, current-law path: the five-year total "
                                  "2027 to 2031" + (" and each year" if "by_year" in base else ""),
                        "pointers": ptrs,
                        "resolution": "when the annual state file for 2031 is posted (each year's figure with that year's annual file)",
                        "resolution_date": "2032-12-31",
                        "outcome_source": "U.S. Census Bureau, Building Permits Survey, annual state files (https://www2.census.gov/econ/bps/State/), "
                                          "imputed totals, units in buildings of every size, the first annual release of each year",
                        "scoring_rule": STATE_RULE, "status": STATUS})
        elif f.startswith("validation/accuracy/e189/forecast_"):
            out.append({"kind": "terms", "decision": "D-362", "run_id": r["run_id"], "sha256": r["sha256"], "file": f,
                        "target": "housing units authorized by building permits in 2027, every county (year two of the E-189 forecast)",
                        "pointers": ["/counties"], "resolution": "when the annual county file for 2027 is posted", "resolution_date": "2028-12-31",
                        "outcome_source": "U.S. Census Bureau, Building Permits Survey, annual county file for 2027 (https://www2.census.gov/econ/bps/County/), "
                                          "imputed totals",
                        "scoring_rule": E189_RULE, "status": STATUS})
    return out


def append_terms(root: Path = ROOT) -> list[dict]:
    path = root / TERMS
    have = read_rows(path.read_text()) if path.exists() else []
    seen = {(t.get("run_id"), t.get("sha256")) for t in have if t.get("kind") == "terms"}
    new = [t for t in scorable(root, read_rows((root / REL).read_text())) if (t["run_id"], t["sha256"]) not in seen]
    if not any(t.get("kind") == "note" and t.get("id") == DROPPED_NOTE["id"] for t in have):
        new.insert(0, DROPPED_NOTE)
    if new:
        with path.open("a") as fh:
            for t in new:
                fh.write(json.dumps(t, sort_keys=True) + "\n")
    return new


def terms_problems(root: Path, ledger_rows: list[dict]) -> list[str]:
    path = root / TERMS
    if not path.exists():
        return []  # a tree without terms (fixtures); the committed tree carries them (tests/python/test_forecast_ledger.py)
    text = path.read_text()
    problems = [p.replace(REL, TERMS) for p in parse_problems(text)]
    if problems:
        return problems
    rows = read_rows(text)
    keys = {(r["run_id"], r["sha256"]) for r in ledger_rows}
    seen: set = set()
    for t in rows:
        want = TERMS_FIELDS if t.get("kind") == "terms" else NOTE_FIELDS
        if set(t) != want:
            problems.append(f"{TERMS}: row {t.get('run_id') or t.get('id')} has fields {sorted(t)}")
            continue
        k = (t["run_id"], t["sha256"]) if t["kind"] == "terms" else ("note", t["id"])
        if k in seen:
            problems.append(f"{TERMS}: row {k[0]} is repeated")
        seen.add(k)
        if t["kind"] == "terms" and k not in keys:
            problems.append(f"{TERMS}: terms for {t['run_id']} name no row of {REL}")
    return problems + append_only_problems(root, TERMS, text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", nargs="?", choices=["append", "terms"])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.action == "append":
        for r in append():
            print(f"added {r['run_id']} {r['file']} {r['date']} {r['sha256'][:16]}")
    if a.action == "terms":
        for t in append_terms():
            print(f"terms {t.get('run_id') or t.get('id')} {t.get('file', '')}")
    if not (a.check or a.action):
        ap.print_usage()
        return 2
    problems = check()
    for p in problems:
        print(p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
