"""E-192 (F2) G-E development reading (D-394 follow-up ruling, 2026-11-11; rule fixed in the registration before reading).

What:   Measured shares on the D-042/D-046 truth counties with lot-size bins (validation/eligible_lots_truth.json; already
        seen, development use allowed): S(>= 0.115) exact at the bin edge; S(>= T_adu) log-uniform within the 0.115 to
        0.25 acre bin, approximate. They are scored with the registered scorer (tools/f2_score.py score) against the
        development ranges (validation/accuracy/e192/dev_ranges.json, tools/f2_model_ranges.ts --dev); the counts the
        scorer takes are the bin totals and the shares times them, rounded to whole parcels. Never the evidence counties.
Caveat: the log-uniform split shares the model's own within-bin assumption, so the reading checks the base share and the
        bins more than the within-bin shape.
Output: validation/accuracy/e192/dev_reading.json
Usage:  uv run --frozen python tools/f2_dev_reading.py
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from f2_score import score  # noqa: E402

TRUTH = ROOT / "validation/eligible_lots_truth.json"
DEV = ROOT / "validation/accuracy/e192/dev_ranges.json"
OUT = ROOT / "validation/accuracy/e192/dev_reading.json"
BINS = ("lt_0115", "b0115_025", "b025_1", "b1_10", "ge_10")


def shares(bins: dict, t_adu: float) -> tuple[int, float, float]:
    total = sum(int(bins.get(b) or 0) for b in BINS)
    ge_025 = sum(int(bins.get(b) or 0) for b in ("b025_1", "b1_10", "ge_10"))
    mid = int(bins.get("b0115_025") or 0)
    s_mm = (mid + ge_025) / total
    s_adu = (ge_025 + mid * math.log(0.25 / t_adu) / math.log(0.25 / 0.115)) / total
    return total, s_mm, s_adu


def main() -> int:
    dev = json.loads(DEV.read_text())
    ranges = dev["sets"]["development"]
    t_adu = dev["thresholds"]["adu"]["acres"]
    rows = {r["geoid"]: r for r in json.loads(TRUTH.read_text())["rows"] if r.get("lot_bins_acres")}
    evidence = {c for s in json.loads((ROOT / "validation/accuracy/e192/model_ranges.json").read_text())["sets"].values() for c in s}
    counts, measured = {}, {}
    for g in sorted(set(ranges) & set(rows)):
        if g in evidence:
            raise SystemExit(f"f2 dev reading: {g} is an evidence county")
        total, s_mm, s_adu = shares(rows[g]["lot_bins_acres"], t_adu)
        if total <= 0:
            continue
        counts[g] = {"adu": {"usable": total, "at_least": round(s_adu * total)}, "mm": {"usable": total, "at_least": round(s_mm * total)}}
        measured[g] = {"adu": round(s_adu, 6), "mm": round(s_mm, 6)}
    res = score(counts, {"sets": {"first_set": ranges}})
    out = {"what": "E-192 G-E development reading: the registered scorer on the D-042/D-046 truth counties (already seen; development only); "
                   "S(>= 0.115) exact, S(>= T_adu) log-uniform within the 0.115 to 0.25 acre bin (approximate)",
           "rule": "registration guards.G-E.development_reading_rule", "t_adu_acres": t_adu,
           "caveat": "the log-uniform split shares the model's own within-bin assumption, so the reading checks the base share and the bins more than the within-bin shape",
           "inputs_sha256": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (TRUTH, DEV)},
           "counties": len(counts), "measured": measured, "readings": res}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    for t in ("adu", "mm"):
        c = res["thresholds"][t]["components"]
        print(t, c["F2_n"]["value"], c["F2_coverage"]["value"], c["F2_log_ratio"]["value"], {k: (v["coverage80"], v["median_log_ratio"], v["n"]) for k, v in c["F2_by_class"]["value"].items()})
    print("result", res["result"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
