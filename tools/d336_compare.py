"""D-336 check (docs/DECISIONS.md D-336): compare a run made with the D-336 ranges against the same run with freeze-3's.

What:   Walks two run JSON files (cli/run.ts outputs) field by field. Every median (a key "p50", inside or outside a
        "quantiles" object) must be byte-identical (the same JSON number). Reports how many range ends (p05-p45, p55-p95,
        p10, p90) changed, the state five-year range before and after, and every other field that differs (expected:
        run IDs, the reproduce block, the new baseline.ranges block and the yearly checks' counters).
Usage:  uv run --frozen python tools/d336_compare.py <freeze3 run.json> <d336 run.json> [--json out.json]
        Prints field paths and counts only for the four previously masked states (53, 37, 26, 30): no values.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

QKEY = re.compile(r"^p\d\d$")
IGNORE = re.compile(r"^(run_id|reproduce|provenance|timings|live_status|model_code_sha256)|\.ranges(\.|$)|checks|run_id|generated_at")
QUIET = {"53", "37", "26", "30"}


def walk(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            p = f"{path}.{k}" if path else k
            if k not in a or k not in b:
                out["only_one_side"].append(p)
                continue
            walk(a[k], b[k], p, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out["other_diffs"].append(f"{path} (list length {len(a)} vs {len(b)})")
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}[{i}]", out)
    else:
        key = path.rsplit(".", 1)[-1]
        if key == "p50":
            out["medians_compared"] += 1
            if json.dumps(a) != json.dumps(b):
                out["median_mismatches"].append(path)
        elif QKEY.match(key):
            out["range_ends_compared"] += 1
            if a != b:
                out["range_ends_changed"] += 1
        elif a != b and not IGNORE.search(path):
            out["other_diffs"].append(path)


def compare(f3: Path, d336: Path) -> dict:
    a, b = json.loads(f3.read_text()), json.loads(d336.read_text())
    out = {"medians_compared": 0, "median_mismatches": [], "range_ends_compared": 0, "range_ends_changed": 0, "other_diffs": [], "only_one_side": []}
    walk(a, b, "", out)
    st = str(b.get("state_fips", ""))
    out["state_fips"] = st
    out["medians_byte_identical"] = not out["median_mismatches"]
    if st not in QUIET:
        out["state_five_year_total"] = {"freeze3": {k: a["baseline"]["five_year_total"][k] for k in ("p10", "p50", "p90")},
                                         "d336": {k: b["baseline"]["five_year_total"][k] for k in ("p10", "p50", "p90")}}
    return out


def main(argv: list[str]) -> int:
    res = compare(Path(argv[1]), Path(argv[2]))
    if "--json" in argv:
        Path(argv[argv.index("--json") + 1]).write_text(json.dumps(res, indent=1) + "\n")
    short = {k: (v if not isinstance(v, list) else (len(v), v[:8])) for k, v in res.items()}
    print(json.dumps(short, indent=1))
    return 0 if res["medians_byte_identical"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
