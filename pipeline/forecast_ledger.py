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
        own (D-320).
Why:    A forecast can be checked against its outcome later only if what was published, and when, is fixed in a record
        that cannot be quietly rewritten. Git history already holds every run file; the ledger lists them in one place
        with their hashes, and history rewrites are refused (D-262).
Inputs: docs/generated/runs/*.json (published run extracts), git (the date a file was last committed, and HEAD's ledger).
Output: validation/forecast_ledger.jsonl.
Usage:  uv run --frozen python -m pipeline.forecast_ledger append   # after publishing runs (make briefs-runs), before committing
        uv run --frozen python -m pipeline.forecast_ledger --check  # make test runs the same check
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

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "docs/generated/runs"
LEDGER = ROOT / "validation/forecast_ledger.jsonl"
REL = "validation/forecast_ledger.jsonl"


def published(root: Path = ROOT) -> list[dict]:
    """Published run extracts: run files in docs/generated/runs/ that carry a run_id."""
    out = []
    for f in sorted((root / "docs/generated/runs").glob("*.json")):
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


def _show(root: Path, rev: str) -> str | None:
    v = subprocess.run(["git", "show", f"{rev}:{REL}"], cwd=root, capture_output=True, text=True)
    return v.stdout if v.returncode == 0 else None


def merge_parent_texts(root: Path, h: str) -> list[str] | None:
    """The ledger in each parent of commit h when h is a merge; None for an ordinary commit."""
    r = subprocess.run(["git", "rev-list", "--parents", "-n", "1", h], cwd=root, capture_output=True, text=True)
    parents = r.stdout.split()[1:] if r.returncode == 0 else []
    return [_show(root, p) or "" for p in parents] if len(parents) > 1 else None


def committed_versions(root: Path, head: str = "HEAD") -> list[tuple[str, str]]:
    """(commit, text) for every commit that touched the ledger, in `head`'s history; empty outside git."""
    try:
        r = subprocess.run(["git", "log", "--format=%H", head, "--", REL], cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            return []
        out = []
        for h in r.stdout.split():
            v = subprocess.run(["git", "show", f"{h}:{REL}"], cwd=root, capture_output=True, text=True)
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
    for r in rows:
        if set(r) != {"run_id", "file", "date", "sha256", "model_code_sha256"}:
            problems.append(f"{REL}: row {r.get('run_id')} has fields {sorted(r)}")
    for p in published(root):
        if (p["run_id"], p["sha256"]) not in set(keys):
            problems.append(f"{p['file']} (run {p['run_id']}) is published but not in {REL}: run python -m pipeline.forecast_ledger append")
    versions = committed_versions(root)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    known = {ln for _h, old in versions for ln in old.splitlines() if ln.strip()}
    # A merge in progress (git merge --no-commit): the incoming line's committed rows count as known, so its rows may
    # sit after or among this line's; its versions are checked once the merge is committed.
    if (root / ".git").exists() and subprocess.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=root,
                                                    capture_output=True).returncode == 0:
        known |= {ln for _h, old in committed_versions(root, "MERGE_HEAD") for ln in old.splitlines() if ln.strip()}
    present = set(lines)
    for h, old in versions:
        if text.startswith(old):
            continue
        mine = [ln for ln in old.splitlines() if ln.strip()]
        parents = merge_parent_texts(root, h)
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
            problems.append(f"{REL} is append-only: rows committed at {h[:12]} were edited or removed")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", nargs="?", choices=["append"])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.action == "append":
        for r in append():
            print(f"added {r['run_id']} {r['file']} {r['date']} {r['sha256'][:16]}")
    if not (a.check or a.action):
        ap.print_usage()
        return 2
    problems = check()
    for p in problems:
        print(p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
