"""Score the locked test set once and publish the accuracy figure (D-057).

What:   Runs every cross-validated family in final mode — each locked unit is
        predicted from the tuning units only — and writes
        validation/final_accuracy.json. Refuses to run if that file exists:
        the locked set is scored once, after all tuning is done.
Usage:  make final-accuracy
"""

from __future__ import annotations

from pathlib import Path

from pipeline import crossval, eligible_lots, fee_validation, zoning_siblings

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    if crossval.FINAL.exists():
        raise SystemExit(f"{crossval.FINAL.name} exists: the locked test set has already been scored once (D-057)")
    lots = eligible_lots.validate(ROOT / "data", final=True)
    zoning = zoning_siblings.validate(final=True)
    fees = fee_validation.validate(final=True)
    lock = crossval.load_lock()
    results = {
        "description": "Accuracy on the locked ~20% test set, scored once after tuning (D-057). These are the published accuracy figures.",
        "locked_counts": {k: len(v) for k, v in lock.items()},
        "eligible_lots": lots["lot_count"]["test"],
        "lot_room": lots["lot_room"]["test"],
        "sibling_zoning": zoning["locked"],
        "fees": fees["locked"],
        "adu_uptake": "scored once on the D-082 test set (the 21 D-051 hold-out counties in 2020–2023 and every California county in 2024–2025; validation/locked_test_set.json adu_uptake_final_test)",
        "demand": "no observable truth yet (D-057)",
    }
    crossval.final(results)
    print(f"Written: {crossval.FINAL.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
