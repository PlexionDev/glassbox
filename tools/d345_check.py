"""D-345 check (docs/DECISIONS.md D-345): production ranges back to freeze-3 after E-189, medians and state ranges unchanged.

What:   For each state, three runs of cli/run.ts at the same settings:
          d341 = the integration commit before D-345 (county ranges D-336, state ranges freeze-3), default settings;
          f3   = the same commit with --baseline-ranges freeze3 (freeze-3's ranges at post-D-342 settings);
          new  = this branch, default settings (range_model_d336 0).
        Checks, field by field (tools/d336_compare.py walk): new vs d341, every median (every "p50") byte-identical and the
        state's published baseline ranges (five-year total with quantiles, and by year) byte-identical; new vs f3, every
        median and every range end identical and no other field different (run IDs, reproduce, timings and the ranges
        block aside): the county ranges equal freeze-3's. Same pattern as validation/d336/median_check.json (D-341).
Usage:  uv run --frozen python tools/d345_check.py --pair <label> <d341 run.json> <f3 run.json> <new run.json> [--pair ...]
            --json validation/d345/median_check.json
        Prints counts only for the four previously masked states (53, 37, 26, 30): no values.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from d336_compare import QUIET, compare  # noqa: E402


def _state_ranges(r: dict) -> str:
    b = r["baseline"]
    return json.dumps({"five_year_total": b["five_year_total"], "by_year": b["by_year"]}, sort_keys=True)


def _county_ranges(r: dict) -> list:
    return [(c["geoid"], c["five_year_total"], c["by_year"]) for c in r["baseline"]["counties"]]


def check(d341: Path, f3: Path, new: Path) -> dict:
    a, b, n = (json.loads(p.read_text()) for p in (d341, f3, new))
    vs_d341, vs_f3 = compare(d341, new), compare(f3, new)
    st = str(n.get("state_fips", ""))
    out = {
        "medians_compared": vs_d341["medians_compared"],
        "median_mismatches_vs_d341": len(vs_d341["median_mismatches"]),
        "state_baseline_ranges_byte_identical_vs_d341": _state_ranges(a) == _state_ranges(n),
        "county_five_year_ranges_changed_vs_d341": sum(x[1] != y[1] for x, y in zip(_county_ranges(a), _county_ranges(n))),
        "range_ends_changed_vs_d341": vs_d341["range_ends_changed"],
        "counties": len(n["baseline"]["counties"]),
        "median_mismatches_vs_freeze3": len(vs_f3["median_mismatches"]),
        "range_ends_compared_vs_freeze3": vs_f3["range_ends_compared"],
        "range_ends_changed_vs_freeze3": vs_f3["range_ends_changed"],
        "county_ranges_equal_freeze3": _county_ranges(b) == _county_ranges(n),
        "state_baseline_ranges_byte_identical_vs_freeze3": _state_ranges(b) == _state_ranges(n),
        "other_fields_different_vs_freeze3": vs_f3["other_diffs"] + vs_f3["only_one_side"],
        "ranges_block_in_new_run": "ranges" in n["baseline"],
    }
    if st not in QUIET:
        out["state_five_year_total"] = {k: n["baseline"]["five_year_total"][k] for k in ("p10", "p50", "p90")}
    out["ok"] = (out["median_mismatches_vs_d341"] == 0 and out["state_baseline_ranges_byte_identical_vs_d341"] and out["median_mismatches_vs_freeze3"] == 0
                 and out["range_ends_changed_vs_freeze3"] == 0 and out["county_ranges_equal_freeze3"] and out["state_baseline_ranges_byte_identical_vs_freeze3"]
                 and not out["ranges_block_in_new_run"])
    return out


def main(argv: list[str]) -> int:
    runs: dict = {}
    i = 1
    while i < len(argv):
        if argv[i] == "--pair":
            runs[argv[i + 1]] = check(Path(argv[i + 2]), Path(argv[i + 3]), Path(argv[i + 4]))
            i += 5
        elif argv[i] == "--json":
            i += 2
        else:
            raise SystemExit(f"unknown argument {argv[i]}")
    rec = {
        "decision": "D-345",
        "what": ("Checks for D-345 (production ranges back to freeze-3 after E-189): runs of this branch (range_model_d336 0) against the same runs "
                 "of integration commit 4a70cdf0, once at its default (D-341: county ranges D-336, state ranges freeze-3) and once with "
                 "--baseline-ranges freeze3 (freeze-3's ranges at post-D-342 settings). Every median byte-identical to both; the state's published "
                 "baseline ranges byte-identical to both; every range end, county and state, identical to the freeze-3 run, so county ranges equal "
                 "freeze-3's; no ranges block (no label, no sum note) in the new runs (tools/d345_check.py and this record). Washington's state figures are not printed."),
        "base_commit": "4a70cdf0",
        "all_ok": all(r["ok"] for r in runs.values()),
        "runs": runs,
    }
    if "--json" in argv:
        out = Path(argv[argv.index("--json") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({k: (v if k != "runs" else {n: r["ok"] for n, r in v.items()}) for k, v in rec.items()}, indent=1))
    return 0 if rec["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
