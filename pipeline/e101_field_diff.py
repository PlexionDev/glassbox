"""E-101 golden field diff: every output field that moved between two golden run sets, grouped by block and scenario.

Usage:  uv run --frozen python -m pipeline.e101_field_diff --before <dir> --after <dir> --out <json>
        (dirs hold run_<fips>.json from cli/golden.ts: outputs/golden/<mode>/)
Rule:   numbers compared at 6 significant digits (the golden canonical form); run ids and timings ignored.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

IGNORE = {"run_id", "reproduce", "timings_ms", "seconds", "profile", "generated", "elapsed_ms", "scenario_ms"}


def canon(x):
    if isinstance(x, float) or isinstance(x, int) and not isinstance(x, bool):
        return float(f"{x:.6g}")
    return x


def walk(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k in IGNORE:
                continue
            if k not in a or k not in b:
                out.append({"path": f"{path}.{k}", "change": "added" if k not in a else "removed"})
                continue
            walk(a[k], b[k], f"{path}.{k}", out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append({"path": path, "change": f"length {len(a)} -> {len(b)}"})
        for i, (x, y) in enumerate(zip(a, b)):
            key = x.get("scenario") or x.get("geoid") or x.get("variant") or i if isinstance(x, dict) else i
            walk(x, y, f"{path}[{key}]", out)
    elif canon(a) != canon(b):
        out.append({"path": path, "before": a, "after": b})


def group(path: str) -> str:
    p = path.split(".")
    if len(p) > 1 and p[1].startswith("scenarios["):
        return p[1][len("scenarios["):].rstrip("]").split("]")[0]
    return p[1].split("[")[0] if len(p) > 1 else path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", type=Path, required=True)
    ap.add_argument("--after", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    res = {}
    for f in sorted(a.after.glob("run_*.json")):
        b = json.loads((a.before / f.name).read_text())
        n = json.loads(f.read_text())
        diffs: list[dict] = []
        walk(b, n, "", diffs)
        by: dict[str, list] = {}
        for d in diffs:
            by.setdefault(group(d["path"]), []).append(d)
        res[f.stem] = {"fields_moved": len(diffs), "by_block": {k: {"n": len(v), "fields": sorted({x["path"] for x in v})[:400]} for k, v in sorted(by.items())}}
    a.out.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    for k, v in res.items():
        print(k, v["fields_moved"], {b: x["n"] for b, x in v["by_block"].items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
