"""Cross-validation of documented-fee estimates (D-054, D-057).

What:   The fee companion gives each county a fee level by county type (urban /
        suburban / rural). This tests that: each sampled municipality with a
        COMPLETE fee total is estimated from the other complete tuning rows of
        its type (median), and the error is recorded; municipalities with only
        a PARTIAL total (a lower bound) check that the estimate is not below
        what is already known to be charged. Locked municipalities (~20%) are
        scored once with --final.
Caveat: the D-054 fee parameters (fees_now_pa_*) were set from all 16 rows
        before the lock existed (D-054, D-057). Since E-101 (D-138) the model's
        fee levels come from the pooled prior in pipeline/fee_pool.py, which
        excludes locked rows; its own cross-validation is pipeline/fee_pool.py cv.
Usage:  uv run python -m pipeline.fee_validation [--final]
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from pipeline import crossval

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "validation/pa_fee_sample.json"
OUT = ROOT / "validation/fee_validation.json"


def county_type(r: dict) -> str:
    return "rural" if r["type"].startswith("rural") else r["type"]


def estimate(r: dict, pool: list[dict]) -> float | None:
    same = [q["total"] for q in pool if q["municipality"] != r["municipality"] and not q["total_is_partial"] and county_type(q) == county_type(r)]
    return statistics.median(same) if same else None


def score(rows: list[dict], pool: list[dict]) -> tuple[list[dict], list[dict]]:
    complete, partial = [], []
    for r in rows:
        est = estimate(r, pool)
        if est is None:
            continue
        rec = {"municipality": r["municipality"], "class": county_type(r), "actual": r["total"], "estimate": round(est), "error_usd": round(r["total"] - est)}
        if r["total_is_partial"]:
            rec["estimate_below_known_lower_bound"] = est < r["total"]
            partial.append(rec)
        else:
            complete.append(rec)
    return complete, partial


def validate(final: bool = False) -> dict:
    rows = json.loads(SAMPLE.read_text())["rows"]
    tune = crossval.tuning(rows, "fees", key="municipality")
    crossval.assert_untouched([r["municipality"] for r in tune], "fees")
    complete, partial = score(tune, tune)
    out = {
        "method": "D-057: hide-one-municipality; estimate = median of the other complete tuning rows of the same county type; partial totals are lower bounds",
        "complete_rows": {"summary": crossval.by_type([dict(e, error=e["error_usd"]) for e in complete]), "errors": complete},
        "partial_rows": {"n": len(partial), "estimate_below_known_lower_bound": sum(p["estimate_below_known_lower_bound"] for p in partial), "rows": partial},
        "locked": "scored once with --final (D-057)",
        "note": "Only 6 complete rows (2 per type): errors are indicative, not a distribution",
    }
    if final:
        c, p = score(crossval.held_out(rows, "fees", key="municipality"), tune)
        out["locked"] = {"complete": c, "partial": p}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--final", action="store_true")
    r = validate(final=ap.parse_args().final)
    OUT.write_text(json.dumps(r, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(r["complete_rows"]["summary"]), "| partial rows below known floor:", r["partial_rows"]["estimate_below_known_lower_bound"], "of", r["partial_rows"]["n"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
