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


def _loo(rows: list[dict]) -> dict:
    errors = []
    for i, r in enumerate(rows):
        rest = [q["share_sf_only"] for j, q in enumerate(rows) if j != i]
        pred = statistics.median(rest)
        errors.append({"geoid": r["geoid"], "county": r.get("town") or r["jurisdiction"], "actual": r["share_sf_only"],
                       "predicted_from_others": round(pred, 3), "error": round(r["share_sf_only"] - pred, 3),
                       "confidence": str(r["classification_confidence"]).split(" ")[0]})
    abs_err = sorted(abs(e["error"]) for e in errors)
    return {
        "n": len(rows),
        "sibling_median": round(statistics.median(r["share_sf_only"] for r in rows), 3),
        "sibling_min": min(r["share_sf_only"] for r in rows),
        "sibling_max": max(r["share_sf_only"] for r in rows),
        "typical_abs_error": round(statistics.median(abs_err), 3),
        "worst_abs_error": abs_err[-1],
        "counties": errors,
    }


def validate() -> dict:
    rows = [r for r in json.loads(SIBLINGS.read_text())["rows"] if r["use_as_sibling"]]
    return {
        "method": "leave-one-out within each state: each sibling's single-family-only share predicted by the median of the other siblings in the same state",
        "by_state": {st: _loo([r for r in rows if r["state"] == st]) for st in sorted({r["state"] for r in rows})},
    }


def main() -> int:
    result = validate()
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    for st, r in result["by_state"].items():
        print(f"{st}: n={r['n']}, median share {r['sibling_median']} (range {r['sibling_min']}–{r['sibling_max']}); "
              f"leave-one-out typical error {r['typical_abs_error']}, worst {r['worst_abs_error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
