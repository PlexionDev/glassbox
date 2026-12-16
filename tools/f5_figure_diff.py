"""Freeze-5 published-figure diff (D-405): every published number that changed from the freeze-3.3 tag, with its reason.

What:   `build` compares every published JSON file (docs/generated/runs, app/public/bundles, bills/results,
        bills/definitions) as committed at the freeze-3.3 tag against the same file in the working tree, number by number
        (JSON Pointer per value; reproduce metadata, run IDs and timings set aside, as tools/phaseb_before_after.py
        does). Each changed number, each new file and each removed file is given its decision row from REASONS (the first
        rule whose file pattern and pointer pattern match). Writes validation/freeze5/figure_diff.json (the summary, with every change in figure_diff_changes_<n>.json shards) and
        validation/freeze5/figure_diff.md (the summary by reason, then the largest changes of each reason). A change no
        rule explains is listed under "no recorded reason" and the command exits 1: the regeneration stops there and the
        change is reported, never explained after the fact by widening a rule.
        It reads only published files and git; no validation record, sealed file or run is opened.
Usage:  uv run --frozen python tools/f5_figure_diff.py build [--before freeze-3.3]
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

try:
    from tools.published_names import held_back
except ImportError:  # run as a script (python tools/<name>.py)
    from published_names import held_back


def _sealed(f: str) -> bool:
    """D-536 follow-up: a held-back state's run file is sealed; skipped by name, never opened."""
    return f.startswith("docs/generated/runs/") and held_back(f)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/freeze5"
PUBLISHED = ("docs/generated/runs", "app/public/bundles", "bills/results", "bills/definitions")
SKIP = {"reproduce", "run_id", "scenario_ms", "timings_ms", "timing_ms", "runtime_seconds", "profile", "generated_at", "built_at",
        "model_code_sha256", "sha256", "run_sha256", "full_run_bytes", "bytes", "size_bytes"}

# (reason id, file glob, pointer regex, decision rows, plain reason). First match wins; order from narrow to broad.
REASONS: list[tuple[str, str, str, str, str]] = []


def rule(rid: str, files: str, ptr: str, rows: str, why: str) -> None:
    REASONS.append((rid, files, ptr, rows, why))


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def files_at(ref: str) -> list[str]:
    return [x for x in git("ls-tree", "-r", "--name-only", ref, "--", *PUBLISHED).split("\n") if x.endswith(".json")]


def esc(k) -> str:
    return str(k).replace("~", "~0").replace("/", "~1")


def numbers(x, ptr=""):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in SKIP:
                yield from numbers(v, f"{ptr}/{esc(k)}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from numbers(v, f"{ptr}/{i}")
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        yield ptr, x


def reason(f: str, ptr: str) -> tuple[str, str, str] | None:
    for rid, fg, pr, rows, why in REASONS:
        if fnmatch.fnmatch(f, fg) and re.search(pr, ptr):
            return rid, rows, why
    return None


def build(a) -> int:
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from f5_figure_reasons import load  # the rule table, kept beside this script
    load(rule)
    before = set(files_at(a.before))
    now = {str(q.relative_to(ROOT)) for d in PUBLISHED for q in (ROOT / d).rglob("*.json")}
    before, now = {f for f in before if not _sealed(f)}, {f for f in now if not _sealed(f)}
    changes, by = [], defaultdict(lambda: {"rows": "", "why": "", "numbers": 0, "files": set(), "added_files": 0, "removed_files": 0})
    unexplained = []
    for f in sorted(before | now):
        if f not in before or f not in now:
            r = reason(f, "/(file added)" if f not in before else "/(file removed)")
            key = "added_files" if f not in before else "removed_files"
            if r is None:
                unexplained.append({"file": f, "pointer": "/(file added)" if f not in before else "/(file removed)"})
                continue
            b = by[r[0]]; b["rows"], b["why"] = r[1], r[2]; b[key] += 1; b["files"].add(f)
            continue
        nb = dict(numbers(json.loads(git("show", f"{a.before}:{f}"))))
        na = dict(numbers(json.loads((ROOT / f).read_text())))
        for q in sorted(set(nb) | set(na)):
            x, y = nb.get(q), na.get(q)
            if x == y:
                continue
            r = reason(f, q)
            row = {"file": f, "pointer": q, "freeze_3_3": x, "freeze_5": y, "difference": None if x is None or y is None else round(y - x, 6)}
            if r is None:
                unexplained.append(row)
                continue
            row["reason"] = r[0]
            changes.append(row)
            b = by[r[0]]; b["rows"], b["why"] = r[1], r[2]; b["numbers"] += 1; b["files"].add(f)
    summary = [{"reason": k, "decision_rows": v["rows"], "why": v["why"], "numbers_changed": v["numbers"], "files": len(v["files"]),
                "files_added": v["added_files"], "files_removed": v["removed_files"]} for k, v in sorted(by.items())]
    OUT.mkdir(parents=True, exist_ok=True)
    doc = {"decision": "D-405", "what": "every published number changed from the freeze-3.3 tag, with its reason (tools/f5_figure_diff.py)",
           "before": a.before, "before_commit": git("rev-list", "-n", "1", a.before).strip(), "summary": summary,
           "no_recorded_reason": unexplained, "changes": changes}
    # the full list in shards under 4.5 MB (the Rules Gate keeps every committed file under 5 MB): one row per change,
    # [file, pointer, freeze-3.3 value, freeze-5 value, reason]
    for old in OUT.glob("figure_diff_changes_*.json"):
        old.unlink()
    rows = [[c["file"], c["pointer"], c["freeze_3_3"], c["freeze_5"], c["reason"]] for c in changes]
    shards, cur, size = [], [], 0
    for r in rows:
        n = len(json.dumps(r)) + 2
        if size + n > 4_500_000:
            shards.append(cur); cur, size = [], 0
        cur.append(r); size += n
    if cur:
        shards.append(cur)
    names = []
    for i, sh in enumerate(shards):
        name = f"figure_diff_changes_{i:02d}.json"
        (OUT / name).write_text(json.dumps({"columns": ["file", "pointer", "freeze_3_3", "freeze_5", "reason"], "rows": sh}, ensure_ascii=False) + "\n")
        names.append(name)
    doc["changes"] = {"files": names, "rows": len(rows)}
    (OUT / "figure_diff.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    md = ["# Freeze-5 published-figure diff", "", f"Against the freeze-3.3 tag ({doc['before_commit'][:9]}). Every changed number, added file and removed file in "
          "docs/generated/runs, app/public/bundles, bills/results and bills/definitions, with its decision row; the full list is in figure_diff_changes_<n>.json (one row per change).", "",
          "| Reason | Decision rows | Numbers changed | Files | Files added | Files removed |", "|---|---|---|---|---|---|"]
    md += [f"| {s['why']} | {s['decision_rows']} | {s['numbers_changed']:,} | {s['files']:,} | {s['files_added']:,} | {s['files_removed']:,} |" for s in summary]
    md += ["", f"No recorded reason: {len(unexplained)}."]
    for s in summary:
        top = sorted((c for c in changes if c["reason"] == s["reason"] and c["difference"] is not None), key=lambda c: -abs(c["difference"]))[:5]
        if top:
            md += ["", f"## {s['why']}", "", "| File | Pointer | Freeze-3.3 | Freeze-5 |", "|---|---|---|---|"]
            md += [f"| {c['file']} | {c['pointer']} | {c['freeze_3_3']} | {c['freeze_5']} |" for c in top]
    (OUT / "figure_diff.md").write_text("\n".join(md) + "\n")
    print(f"figure diff: {sum(s['numbers_changed'] for s in summary):,} numbers, {sum(s['files_added'] for s in summary):,} files added, "
          f"{len(unexplained)} with no recorded reason")
    for u in unexplained[:20]:
        print("NO RECORDED REASON:", u)
    return 1 if unexplained else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--before", default="freeze-3.3")
    a = ap.parse_args()
    raise SystemExit(build(a))
