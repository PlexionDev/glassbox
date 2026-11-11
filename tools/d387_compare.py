"""D-387 checks, written before any lever result was read: a run made after the F5 lever wiring against a published one.

What:   Compares a fresh full run with a committed run file (docs/generated/runs/<run>.json, which keeps only the
        pointers the briefs read, or a full run made before the wiring). Every value present in the published file must
        be present and equal in the fresh run. Ignored, as a model/src change must move them: the run ID, the reproduce
        block's hashes and the sensitivity cache file name, and the assumption versions list when only the
        lever-lot-size-caps version moves (D-380). --allow lists path prefixes expected to move (D-380's stated
        lot-share moves); each moved path under them is printed, not failed. --full also fails on paths only in the
        fresh run (for two full runs).
        --cites checks a committed bundle instead: every {run, ptr, q} cite whose run is given must equal the fresh run's
        P10, P50 and P90 at that pointer (as app/scripts/build-levers.ts checks the official lever runs).
Usage:  uv run --frozen python tools/d387_compare.py <published.json> <fresh.json> [--allow <prefix> ...] [--full]
        uv run --frozen python tools/d387_compare.py --cites <bundle.json> <run key>=<fresh.json> ... [--allow <pointer> ...]
Exit 1 when anything else differs, so "identical in value" is a test, not a reading.
"""

from __future__ import annotations

import json
import sys

IGNORED_TOP = {"run_id", "_extract"}
# D-383 (coordinator ruling): the "disagrees with published evidence" label and its limits line are added to every result
# read through parking_share_dropped; they are new fields, never a changed value.
ADDED_LABELS = {"evidence_label", "evidence_limit", "lever_settings"}  # lever_settings: D-387 record of every lever setting (lane U/F)  # _extract: the pruned file's own record of what it kept


def walk(a, b, path: str, out: list[str], full: bool) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        keys = set(a) | set(b) if full else set(a)
        for k in sorted(keys):
            if not path and k in IGNORED_TOP:
                continue
            p = f"{path}/{k}"
            if p == "/sensitivity/cache":
                continue
            if k not in b:
                out.append(f"{p}: missing in fresh run")
            elif k not in a:
                out.append(f"{p}: {'label added (D-383)' if k in ADDED_LABELS else 'only in fresh run'}")
            elif p == "/reproduce":
                for kk in sorted(set(a[k]) | set(b[k])):
                    if kk.endswith("sha256") or kk in ("command", "run_id"):
                        continue
                    if kk == "assumptions_versions" and json.dumps(a[k].get(kk)).replace("lever-lot-size-caps-v3", "lever-lot-size-caps-v4") == json.dumps(b[k].get(kk)):
                        continue  # D-380: the lot-size lever file is now v4
                    if a[k].get(kk) != b[k].get(kk):
                        if kk == "optional_tables" or kk == "inputs":
                            continue  # table hashes only (checked by the run ID)
                        out.append(f"/reproduce/{kk}: {json.dumps(a[k].get(kk))[:80]} -> {json.dumps(b[k].get(kk))[:80]}")
            else:
                walk(a[k], b[k], p, out, full)
    elif isinstance(a, list) and isinstance(b, list):
        if path == "/approval_clock_scenario/other_variants" and not any(isinstance(x, dict) and x.get("variant") == "ks_hb2088" for x in a):  # D-375 added two Kansas variants (tools/d375_compare.py)
            b = [x for x in b if not (isinstance(x, dict) and x.get("variant") in ("ks_hb2088", "ks_sb418_hb2088"))]
        # a pruned run keeps a list's first entries only (the pointers the briefs read), so in subset mode a longer
        # list in the fresh run is not a difference; every kept entry is compared
        if len(a) != len(b) and (full or len(a) > len(b)):
            out.append(f"{path}: length {len(a)} -> {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}/{i}", out, full)
    elif a != b:
        if isinstance(a, str) and isinstance(b, str) and a.replace("lever-lot-size-caps-v3", "lever-lot-size-caps-v4") == b:
            return
        out.append(f"{path}: {json.dumps(a)[:80]} -> {json.dumps(b)[:80]}")


def pointer(doc, ptr: str):
    for part in ptr.strip("/").split("/") if ptr.strip("/") else []:
        doc = doc[int(part)] if isinstance(doc, list) else doc.get(part) if isinstance(doc, dict) else None
        if doc is None:
            return None
    return doc


def cites(argv: list[str]) -> int:
    allow = [argv[i + 1] for i, x in enumerate(argv) if x == "--allow"]
    words = [x for i, x in enumerate(argv) if x != "--allow" and (i == 0 or argv[i - 1] != "--allow")]
    bundle = json.load(open(words[0]))
    fresh = {k: json.load(open(v)) for k, v in (w.split("=", 1) for w in words[1:])}
    found: list[tuple[str, dict]] = []

    def walk(x, path: str) -> None:
        if isinstance(x, dict):
            if "run" in x and "ptr" in x and "q" in x:
                found.append((path, x))
                return
            for k, v in x.items():
                if k != "runs":
                    walk(v, f"{path}/{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}/{i}")

    walk(bundle, "")
    bad, ok, moved = [], 0, []
    for path, c in found:
        if c["run"] not in fresh:
            continue
        v = pointer(fresh[c["run"]], c["ptr"])
        tri = lambda x: [x["p10"], x["p50"], x["p90"]] if isinstance(x, dict) and "p50" in x else x  # noqa: E731
        q = [tri(x) for x in v] if isinstance(v, list) else tri(v)
        if q == c["q"]:
            ok += 1
        elif c["ptr"] in allow:
            moved.append(f"{c['run']}{c['ptr']}: {c['q']} -> {q}")
        else:
            bad.append(f"{path} ({c['run']}{c['ptr']}): {c['q']} -> {json.dumps(q)[:80]}")
    for m in moved:
        print("allowed:", m)
    for b in bad[:40]:
        print("DIFF:", b)
    print(f"{words[0]}: {ok} cites equal, {len(bad)} unexpected differences, {len(moved)} allowed")
    return 1 if bad else 0


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--cites":
        return cites(argv[1:])
    allow = [argv[i + 1] for i, x in enumerate(argv) if x == "--allow"]
    full = "--full" in argv
    files = [x for i, x in enumerate(argv) if x not in ("--allow", "--full") and (i == 0 or argv[i - 1] != "--allow")]
    published, fresh = (json.load(open(f)) for f in files[:2])
    out: list[str] = []
    walk(published, fresh, "", out, full)
    allowed = [d for d in out if any(d.startswith(p) for p in allow) or d.endswith("label added (D-383)")]
    bad = [d for d in out if d not in allowed]
    for d in allowed:
        print("allowed:", d)
    for d in bad:
        print("DIFF:", d)
    print(f"{files[1]}: {len(bad)} unexpected differences, {len(allowed)} allowed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
