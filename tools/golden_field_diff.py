"""Field-by-field diff of two sets of golden run outputs (E-088: only new fields may differ).

What:   For each run_<fips>.json in BEFORE and AFTER (outputs/golden/<mode>/ copies), canonicalises both as
        cli/golden.ts does (numbers to 6 significant digits; run_id and reproduce dropped) and lists every field path
        that changed, was removed, or is new. Exit 1 if any existing field changed or was removed, or a new field is
        outside the allowed patterns.
Why:    A golden re-accept that adds a line must show that every number already there is unchanged.
Usage:  uv run python tools/golden_field_diff.py BEFORE_DIR AFTER_DIR [--allow 'glob' ...]
        default allowed new fields: the E-088 manufactured-placements line.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DROP = {"run_id", "reproduce"}
E088_NEW = [
    "value_gap.net_homes_five_year.manufactured_homes_placed_not_in_permit_counts*",
    "value_gap.net_homes_five_year.total_with_manufactured_homes_placed*",
    "value_gap.net_homes_five_year.manufactured_lever_increment*",
    "value_gap.counties[*].manufactured_homes_placed_five_year_not_in_permit_counts*",
]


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


def diff(before: dict, after: dict, allow: list[str]) -> dict:
    b, a = dict(leaves(canon(before))), dict(leaves(canon(after)))
    changed = sorted(k for k in b.keys() & a.keys() if b[k] != a[k])
    removed = sorted(b.keys() - a.keys())
    new = sorted(a.keys() - b.keys())
    pats = [re.compile(re.escape(g).replace(r"\*", ".*") + r"\Z") for g in allow]  # '*' is the only wildcard
    disallowed = [k for k in new if not any(p.match(re.sub(r"\[\d+\]", "[*]", k)) for p in pats)]
    return {"existing_fields": len(b), "changed": changed, "removed": removed, "new": len(new),
            "new_examples": new[:6], "new_disallowed": disallowed}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("before")
    ap.add_argument("after")
    ap.add_argument("--allow", action="append", help="glob of allowed new field paths ([*] for any index)")
    a = ap.parse_args()
    allow = a.allow or E088_NEW
    bad = 0
    report = {}
    for f in sorted(Path(a.before).glob("run_*.json")):
        g = Path(a.after) / f.name
        if not g.exists():
            print(f"{f.name}: missing in {a.after}")
            bad += 1
            continue
        d = diff(json.loads(f.read_text()), json.loads(g.read_text()), allow)
        report[f.name] = d
        ok = not (d["changed"] or d["removed"] or d["new_disallowed"])
        bad += not ok
        print(f"{f.name}: {d['existing_fields']} existing fields, changed {len(d['changed'])}, removed {len(d['removed'])}, "
              f"new {d['new']} (disallowed {len(d['new_disallowed'])}) -> {'OK' if ok else 'FAIL'}")
        for k in (d["changed"] + d["removed"] + d["new_disallowed"])[:20]:
            print(f"    {k}")
    print(json.dumps({"files": len(report), "all_ok": bad == 0}))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
