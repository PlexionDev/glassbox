"""E-100 (D-137) golden field diff: every field that moved between two sets of golden run outputs, classified.

What:   Flattens each pair of run_<fips>.json files (before = the golden runs on the base commit, after = this branch),
        lists every changed path with its before and after value, and puts each in one class fixed in the E-100
        pre-registration before any result:
          adu_path      — a path naming the ADU benchmark or its variants (any key containing "adu", the
                          adu_benchmark scenario entry, adu_types_variant, the ADU sensitivity panel);
          bookkeeping   — run_id, reproduce, assumptions_versions;
          other         — anything else. Each must be explained in the close as a downstream total of the ADU path
                          (a figure computed from ADU results, e.g. a sum over scenarios) or E-100 fails its golden rule.
        Writes counts per class and state, and the full list of `other` paths, to the output JSON.
Usage:  uv run --frozen python -m pipeline.e100_golden_diff --before <dir> --after <dir> --out <json>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

BOOKKEEPING = ("run_id", "reproduce", "assumptions_versions")


def flatten(x, prefix=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from flatten(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(x, list):
        # Scenario lists are keyed by their scenario name so a reorder never hides a change.
        for i, v in enumerate(x):
            key = v.get("scenario") if isinstance(v, dict) and "scenario" in v else (v.get("id") if isinstance(v, dict) and "id" in v else str(i))
            yield from flatten(v, f"{prefix}[{key}]")
    else:
        yield prefix, x


def classify(path: str) -> str:
    head = path.split(".")[0].split("[")[0]
    if head in BOOKKEEPING:
        return "bookkeeping"
    if "adu" in path.lower():
        return "adu_path"
    if head == "sensitivity" and ".adu" in path:
        return "adu_path"
    return "other"


def same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return a == b or (a != 0 and abs(a - b) <= 1e-9 * abs(a))
    return a == b


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    report: dict = {"experiment": "E-100", "before": a.before, "after": a.after, "states": {}}
    for fb in sorted(Path(a.before).glob("run_*.json")):
        fa = Path(a.after) / fb.name
        if not fa.exists():
            report["states"][fb.stem] = {"missing_after": True}
            continue
        b = dict(flatten(json.loads(fb.read_text())))
        f = dict(flatten(json.loads(fa.read_text())))
        changed = [p for p in sorted(set(b) | set(f)) if not same(b.get(p), f.get(p))]
        classes: dict[str, list] = {"adu_path": [], "bookkeeping": [], "other": []}
        for p in changed:
            classes[classify(p)].append({"path": p, "before": b.get(p), "after": f.get(p)})
        report["states"][fb.stem] = {
            "changed": len(changed),
            "by_class": {k: len(v) for k, v in classes.items()},
            "other": classes["other"],
            "bookkeeping": classes["bookkeeping"][:20],
            "adu_path_examples": classes["adu_path"][:15],
        }
    report["other_total"] = sum(len(s.get("other", [])) for s in report["states"].values())
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(json.dumps({k: {"changed": v.get("changed"), "by_class": v.get("by_class")} for k, v in report["states"].items()}, indent=1))
    print("other paths:", report["other_total"])


if __name__ == "__main__":
    main()
