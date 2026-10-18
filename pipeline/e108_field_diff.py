"""E-108 (D-146): field diff of golden run outputs before and after the output-only quantile change.

What:   Compares every run_<fips>.json in a before folder with the same file in an after folder, path by path. Passes
        only if every field present before is present after with an identical value (run_id and reproduce, which
        hash the model source, excepted) and every added path lies inside a `quantiles` object whose p10/p50/p90
        equal the sibling range's.
Usage:  uv run --frozen python -m pipeline.e108_field_diff --before outputs/e108/golden_before/live --after outputs/golden/live
            [--out validation/experiments/e108/golden_field_diff_live.json]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

VOLATILE = {"run_id", "reproduce"}


def flatten(x, path="", out=None) -> dict:
    out = {} if out is None else out
    if isinstance(x, dict):
        for k, v in x.items():
            if not path and k in VOLATILE:
                continue
            flatten(v, f"{path}/{k}", out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            flatten(v, f"{path}[{i}]", out)
    else:
        out[path] = x
    return out


def quantile_objects(x, path="", out=None) -> list[tuple[str, dict, dict]]:
    out = [] if out is None else out
    if isinstance(x, dict):
        if isinstance(x.get("quantiles"), dict):
            out.append((path, x, x["quantiles"]))
        for k, v in x.items():
            quantile_objects(v, f"{path}/{k}", out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            quantile_objects(v, f"{path}[{i}]", out)
    return out


def diff(before: dict, after: dict) -> dict:
    fb, fa = flatten(before), flatten(after)
    changed = [p for p in fb if p in fa and fa[p] != fb[p]]
    removed = [p for p in fb if p not in fa]
    added = [p for p in fa if p not in fb]
    outside = [p for p in added if "/quantiles/" not in p]
    qs = quantile_objects(after)
    disagree = [p for p, rng, q in qs if any(k in rng and q.get(k) != rng[k] for k in ("p10", "p50", "p90"))]
    return {"existing_fields": len(fb), "changed": changed, "removed": removed, "added_fields": len(added),
            "added_outside_quantiles": outside, "quantile_objects_added": len(qs), "quantiles_disagreeing_with_range": disagree,
            "pass": not (changed or removed or outside or disagree)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    res = {}
    for f in sorted(Path(a.before).glob("run_*.json")):
        g = Path(a.after) / f.name
        if not g.exists():
            raise SystemExit(f"{g} missing")
        res[f.stem] = diff(json.loads(f.read_text()), json.loads(g.read_text()))
    doc = {"experiment": "E-108", "rule": "existing fields identical (run_id, reproduce excepted); additions only inside quantiles objects whose p10/p50/p90 equal the range",
           "pass": all(r["pass"] for r in res.values()) and bool(res), "runs": res}
    for k, r in res.items():
        print(f"{k}: pass {r['pass']}; existing {r['existing_fields']}, changed {len(r['changed'])}, removed {len(r['removed'])}, "
              f"added {r['added_fields']} in {r['quantile_objects_added']} quantile objects, outside {len(r['added_outside_quantiles'])}")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(doc, indent=1) + "\n")
    return 0 if doc["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
