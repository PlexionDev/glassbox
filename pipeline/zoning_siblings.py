"""Sibling zoning — how restrictive zoning is where no zoning data exists, and how well that works.

What:   For the missing-middle scenario, the share of single-family lots in
        zones that allow only one home per lot. Counties with an open zoning
        layer use their own share; others borrow from sibling counties in the
        same (unreformed) state. This script tests the borrowing: each sibling
        county is predicted from the others (median), and the errors are
        written to validation/zoning_validation.json.
Why:    D-045 — borrowed values must carry their tested error.
CV:     D-057 standard — ~20% of sibling places are locked (pipeline/crossval.py)
        and scored only with --final; hide-one-place (same state) and
        hide-one-state (predicted from the other states' places, the case of a
        state with no zoning data) errors on the rest.
Usage:  uv run python -m pipeline.zoning_siblings [--final]
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from pipeline import crossval
from pipeline.crossval_units import zoning_key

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


def in_test_pool(r: dict) -> bool:
    """Places whose zoning can test the borrowing METHOD (D-057, zoning iteration 1): the model's siblings,
    plus counties measured after a statewide reform (WA) — not siblings for unreformed places, but a fair test
    of how far one county's share sits from its state's median. Restricted, ambiguous and generic-classification
    layers stay out."""
    if r["share_sf_only"] is None:
        return False
    return bool(r["use_as_sibling"]) or "statewide middle-housing reform" in (r.get("sibling_note") or "") and r.get("unit") == "county"


NOT_AVAILABLE = {
    "NH": ("not available since D-342 (2026-11-07): Keene and Peterborough, New Hampshire's two reliable town anchors, are "
           "removed (no licence stated on either layer; the SWRPC regional swap cannot be fetched under the guard, robots "
           "HTTP 403), and too few New Hampshire tuning places remain for a hide-one-place or hide-one-state town check. "
           "New Hampshire counties borrow from the remaining New Hampshire sibling with the observed borrowing errors of the "
           "states that still have checks as their range (low confidence). The earlier NH figures (2 towns, typical error "
           "0.947 hiding one place; 0.708 hiding the state) rested on the removed layers and are withdrawn."),
}


def _err(r: dict, pred: float, how: str) -> dict:
    return {"key": zoning_key(r), "place": r.get("town") or r["jurisdiction"], "state": r["state"], "unit": r.get("unit", "county"),
            "actual": r["share_sf_only"], "predicted": round(pred, 3), "error": round(r["share_sf_only"] - pred, 3), "test": how}


def validate(final: bool = False) -> dict:
    rows = [dict(r, key=zoning_key(r)) for r in json.loads(SIBLINGS.read_text())["rows"] if in_test_pool(r)]
    tune = crossval.tuning(rows, "sibling_zoning", key="key")
    crossval.assert_untouched([r["key"] for r in tune], "sibling_zoning")
    other_states = [_err(r, statistics.median(q["share_sf_only"] for q in tune if q["state"] != r["state"]), "hide-one-state")
                    for r in tune if any(q["state"] != r["state"] for q in tune)]
    out = {
        "method": "D-057: locked ~20% of places held out; hide-one-place = median of the other tuning siblings in the same state; hide-one-state = median of the other states' tuning siblings (no data in the state)",
        "by_state": {st: _loo([r for r in tune if r["state"] == st]) for st in sorted({r["state"] for r in tune})},
        "hide_one_state": crossval.by_type(other_states, type_key="unit"),
        "hide_one_state_errors": other_states,
        "locked": "scored once with --final (D-057)",
    }
    # D-342: New Hampshire's two reliable town anchors (Keene, Peterborough) are removed (no stated licence), so its
    # same-state and hide-one-state town checks can no longer be run. Recorded as not available, never filled in.
    gone = {st: why for st, why in NOT_AVAILABLE.items() if st not in out["by_state"]}
    if gone:
        out["not_available"] = gone
    if final:
        test = [_err(r, statistics.median(q["share_sf_only"] for q in tune if q["state"] == r["state"]), "locked, same-state median")
                for r in crossval.held_out(rows, "sibling_zoning", key="key") if any(q["state"] == r["state"] for q in tune)]
        out["locked"] = {"summary": crossval.by_type(test, type_key="unit"), "errors": test}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--final", action="store_true")
    result = validate(final=ap.parse_args().final)
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    for st, r in result["by_state"].items():
        print(f"{st}: n={r['n']}, median share {r['sibling_median']} (range {r['sibling_min']}–{r['sibling_max']}); "
              f"leave-one-out typical error {r['typical_abs_error']}, worst {r['worst_abs_error']}")
    print("hide-one-state:", result["hide_one_state"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
