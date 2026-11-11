"""D-375 checks, written before the reruns: a run file made after the HB 2088 change against the published one.

What:   Compares two run JSON files value by value and lists every path that differs, ignoring only what a model/src
        change must move: the run ID, the code hash and the reproduce block's hashes, and (in an approval clock run)
        the two Kansas variants D-375 adds to approval_clock_scenario.other_variants (every other entry must be equal).
        Exit 1 when anything else differs, so "identical in value" is a test, not a reading.
Usage:  uv run python tools/d375_compare.py <before/run_XX.json> <after/run_XX.json> [--allow <path prefix> ...] [--summary]
        --allow lists paths expected to move (the Kansas law line); each moved path under them is printed, not failed.
"""

from __future__ import annotations

import json
import sys

IGNORED = {"run_id", "reproduce"}
NEW_VARIANTS = {"ks_hb2088", "ks_sb418_hb2088"}


def walk(a, b, path: str, out: list[str]) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if not path and k in IGNORED:
                continue
            p = f"{path}/{k}"
            if k not in a or k not in b:
                out.append(f"{p}: only in {'after' if k in b else 'before'}")
            elif p == "/sensitivity/cache":  # the cache file name is keyed on the code hash
                continue
            elif p == "/approval_clock_scenario/other_variants":
                aa = [x for x in a[k]]
                bb = [x for x in b[k] if x.get("variant") not in NEW_VARIANTS]
                if aa != bb:
                    out.append(f"{p}: existing entries differ")
            else:
                walk(a[k], b[k], p, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: length {len(a)} -> {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}/{i}", out)
    elif a != b:
        out.append(f"{path}: {json.dumps(a)[:80]} -> {json.dumps(b)[:80]}")


def compare(before: dict, after: dict) -> list[str]:
    out: list[str] = []
    walk(before, after, "", out)
    rb, ra = before.get("reproduce", {}), after.get("reproduce", {})
    for k in set(rb) | set(ra):  # only hashes may move in the reproduce block
        if k not in ("model_code_sha256",) and not k.endswith("sha256") and rb.get(k) != ra.get(k):
            out.append(f"/reproduce/{k}: {json.dumps(rb.get(k))[:80]} -> {json.dumps(ra.get(k))[:80]}")
    return out


def main(argv: list[str]) -> int:
    allow = [argv[i + 1] for i, x in enumerate(argv) if x == "--allow"]
    files = [x for i, x in enumerate(argv) if x not in ("--allow", "--summary") and (i == 0 or argv[i - 1] != "--allow")]
    before, after = (json.load(open(f)) for f in files[:2])
    diffs = compare(before, after)
    moved = [d for d in diffs if any(d.startswith(a) for a in allow)]
    bad = [d for d in diffs if d not in moved]
    if "--summary" in argv:  # allowed moves counted by their first two path parts (the committed summaries)
        from collections import Counter
        groups = Counter("/".join(d.split(":")[0].split("/")[:3]) for d in moved)
        for g, n in sorted(groups.items()):
            print(f"moved (allowed): {g}: {n} values")
    else:
        for d in moved:
            print("moved (allowed):", d)
    for d in bad:
        print("DIFFERS:", d)
    print(f"{files[1]}: {len(bad)} unexpected differences, {len(moved)} allowed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
