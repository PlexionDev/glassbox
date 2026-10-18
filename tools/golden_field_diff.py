"""Field-by-field diff of two sets of golden run outputs (E-088: only new fields may differ; E-090: only listed fields
may change).

What:   For each run_<fips>.json in BEFORE and AFTER (outputs/golden/<mode>/ copies), canonicalises both as
        cli/golden.ts does (numbers to 6 significant digits; run_id and reproduce dropped) and lists every field path
        that changed, was removed, or is new. Exit 1 if any existing field changed or was removed, or a new field is
        outside the allowed patterns.
        No-inspection states (D-157): OK/FAIL and counts only (it never prints values for any state).
Why:    A golden re-accept that adds a line must show that every number already there is unchanged.
Usage:  uv run python tools/golden_field_diff.py BEFORE_DIR AFTER_DIR [--allow 'glob' ...] [--allow-changed 'glob' ...]
        default allowed new fields: the E-088 manufactured-placements line; no existing field may change unless it
        matches an --allow-changed glob (--e090: the manufactured-placements line, its total and per-county split).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline.no_inspection import is_masked  # noqa: E402

DROP = {"run_id", "reproduce"}
E088_NEW = [
    "value_gap.net_homes_five_year.manufactured_homes_placed_not_in_permit_counts*",
    "value_gap.net_homes_five_year.total_with_manufactured_homes_placed*",
    "value_gap.net_homes_five_year.manufactured_lever_increment*",
    "value_gap.counties[*].manufactured_homes_placed_five_year_not_in_permit_counts*",
]
# E-090: the placements line (and the total that includes it) may change; nothing else, permit fields included.
E090_CHANGED = [
    "value_gap.net_homes_five_year.manufactured_homes_placed_not_in_permit_counts.*",
    "value_gap.net_homes_five_year.total_with_manufactured_homes_placed.*",
    "value_gap.counties[*].manufactured_homes_placed_five_year_not_in_permit_counts.*",
]
E090_NEW = ["value_gap.net_homes_five_year.manufactured_homes_placed_not_in_permit_counts.*"]


def _pats(globs: list[str]) -> list[re.Pattern]:
    # '[*]' matches one literal '[*]' (paths are normalised to it); any other '*' is the only wildcard.
    return [re.compile(re.escape(g).replace(r"\[\*\]", "\0").replace(r"\*", ".*").replace("\0", r"\[\*\]") + r"\Z") for g in globs]


def _matches(k: str, pats: list[re.Pattern]) -> bool:
    return any(p.match(re.sub(r"\[\d+\]", "[*]", k)) for p in pats)


def canon(x):
    if isinstance(x, bool) or x is None or isinstance(x, str):
        return x
    if isinstance(x, (int, float)):
        return float(f"{x:.6g}") if x == x and abs(x) != float("inf") else str(x)
    if isinstance(x, list):
        return [canon(v) for v in x]
    return {k: canon(v) for k, v in sorted(x.items()) if k not in DROP}


def leaves(x, path=""):
    """Path → value for every leaf (lists by index)."""
    if isinstance(x, dict):
        if not x:
            yield path, {}
        for k, v in x.items():
            yield from leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(x, list):
        if not x:
            yield path, []
        for i, v in enumerate(x):
            yield from leaves(v, f"{path}[{i}]")
    else:
        yield path, x


def diff(before: dict, after: dict, allow: list[str], allow_changed: list[str] | None = None) -> dict:
    """`changed` lists only fields outside allow_changed; `changed_allowed` counts the listed ones that moved."""
    b, a = dict(leaves(canon(before))), dict(leaves(canon(after)))
    moved = sorted(k for k in b.keys() & a.keys() if b[k] != a[k])
    cpats = _pats(allow_changed or [])
    changed = [k for k in moved if not _matches(k, cpats)]
    removed = sorted(b.keys() - a.keys())
    new = sorted(a.keys() - b.keys())
    disallowed = [k for k in new if not _matches(k, _pats(allow))]
    return {"existing_fields": len(b), "changed": changed, "changed_allowed": len(moved) - len(changed),
            "changed_allowed_examples": [k for k in moved if _matches(k, cpats)][:6], "removed": removed, "new": len(new),
            "new_examples": new[:6], "new_disallowed": disallowed}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("--allow", action="append", help="glob of allowed new field paths ([*] for any index)")
    ap.add_argument("--allow-changed", action="append", help="glob of existing field paths that may change")
    ap.add_argument("--e090", action="store_true", help="the E-090 lists: only the placements line may change or gain fields")
    a = ap.parse_args()
    allow = a.allow or (E090_NEW if a.e090 else E088_NEW)
    allow_changed = a.allow_changed or (E090_CHANGED if a.e090 else [])
    bad = 0
    report = {}
    for f in sorted(Path(a.before).glob("run_*.json")):
        g = Path(a.after) / f.name
        if not g.exists():
            print(f"{f.name}: missing in {a.after}")
            bad += 1
            continue
        d = diff(json.loads(f.read_text()), json.loads(g.read_text()), allow, allow_changed)
        report[f.name] = d
        ok = not (d["changed"] or d["removed"] or d["new_disallowed"])
        bad += not ok
        print(f"{f.name}: {d['existing_fields']} existing fields, changed {len(d['changed'])} (listed fields moved {d['changed_allowed']}), removed {len(d['removed'])}, "
              f"new {d['new']} (disallowed {len(d['new_disallowed'])}) -> {'OK' if ok else 'FAIL'}")
        if is_masked(f.stem.removeprefix("run_")):  # D-157: pass/fail and counts only, no field list
            print("    (no-inspection state, D-157: field list not shown)")
            continue
        for k in (d["changed"] + d["removed"] + d["new_disallowed"])[:20]:
            print(f"    {k}")
    print(json.dumps({"files": len(report), "all_ok": bad == 0}))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
