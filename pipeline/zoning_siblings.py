"""Sibling zoning — how restrictive zoning is where no zoning data exists, and how well that works.

What:   For the missing-middle scenario, the share of single-family lots in
        zones that allow only one home per lot. Counties with an open zoning
        layer use their own share; others borrow from sibling counties in the
        same (unreformed) state. This script tests the borrowing: each sibling
        county is predicted from the others (median), and the errors are
        written to validation/zoning_validation.json.
Why:    D-045 — borrowed values must carry their tested error.
Usage:  uv run python -m pipeline.zoning_siblings
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIBLINGS = ROOT / "validation/zoning_siblings.json"
OUT = ROOT / "validation/zoning_validation.json"


def validate() -> dict:
    rows = [r for r in json.loads(SIBLINGS.read_text())["rows"] if r["use_as_sibling"]]
    errors = []
    for i, r in enumerate(rows):
        rest = [q["share_sf_only"] for j, q in enumerate(rows) if j != i]
        pred = statistics.median(rest)
        errors.append({"geoid": r["geoid"], "county": r["jurisdiction"], "actual": r["share_sf_only"],
                       "predicted_from_others": round(pred, 3), "error": round(r["share_sf_only"] - pred, 3),
                       "confidence": r["classification_confidence"].split(" ")[0]})
    abs_err = sorted(abs(e["error"]) for e in errors)
    return {
        "method": "leave-one-out: each Pennsylvania sibling county's single-family-only share predicted by the median of the others",
        "n": len(rows),
        "sibling_median": round(statistics.median(r["share_sf_only"] for r in rows), 3),
        "sibling_min": min(r["share_sf_only"] for r in rows),
        "sibling_max": max(r["share_sf_only"] for r in rows),
        "typical_abs_error": round(statistics.median(abs_err), 3),
        "worst_abs_error": abs_err[-1],
        "counties": errors,
    }


def main() -> int:
    result = validate()
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    print(f"Sibling zoning: n={result['n']}, median share {result['sibling_median']} (range {result['sibling_min']}–{result['sibling_max']}); "
          f"leave-one-out typical error {result['typical_abs_error']}, worst {result['worst_abs_error']}")
    for e in sorted(result["counties"], key=lambda e: -abs(e["error"])):
        print(f"  {e['county']:24s} actual {e['actual']:.3f}  from others {e['predicted_from_others']:.3f}  error {e['error']:+.3f}  ({e['confidence']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
