"""Score the locked test set once and publish the accuracy figure (D-057; freeze checklist item 11).

What:   Refuses until the freeze tag exists (an annotated model-freeze-<n> tag on HEAD; D-229), before anything is
        read. Then runs every cross-validated family in final mode — each locked unit is estimated from the tuning
        units only — and scores the ADU uptake final test set (D-082: the 21 hold-out counties in 2020–2023 and every
        California county in 2024–2025) with the adopted method under the rule stated in advance in
        validation/locked_test_set.json (adu_uptake_final_rule), through `node cli/calibrate-sigma.ts --final-test`.
        Writes validation/final_accuracy.json. Refuses if that file exists: the locked set is scored once, after all
        tuning is done.
Usage:  make final-accuracy
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from pipeline import crossval
from pipeline.freeze_tag import require_freeze_tag

ROOT = Path(__file__).resolve().parent.parent
ADU_SCORER = ("node", "cli/calibrate-sigma.ts", "--final-test")


def score_adu_final(run=subprocess.run) -> dict:
    """The one-time ADU score (D-082 set, D-229 rule), from the TypeScript scorer (a failed run raises)."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "adu_final.json"
        run([*ADU_SCORER, str(out)], cwd=ROOT, check=True)
        res = json.loads(out.read_text())
    return res  # county-years that could not be scored are listed in test_set.not_scored, with the reason


def main(run=subprocess.run) -> int:
    tag = require_freeze_tag("make final-accuracy (freeze checklist item 11)")
    rule = json.loads((ROOT / "validation/locked_test_set.json").read_text()).get("adu_uptake_final_rule", {})
    if (rule.get("approved") or {}).get("before_scoring") is not True:  # D-232: approval recorded before any scoring
        raise SystemExit("make final-accuracy: the locked ADU pass band has no approval recorded before scoring (D-232)")
    if crossval.FINAL.exists():
        raise SystemExit(f"{crossval.FINAL.name} exists: the locked test set has already been scored once (D-057)")
    from pipeline import eligible_lots, fee_validation, zoning_siblings
    lots = eligible_lots.validate(ROOT / "data", final=True)
    zoning = zoning_siblings.validate(final=True)
    fees = fee_validation.validate(final=True)
    adu = score_adu_final(run)  # last: nothing after it can fail before the file is written (scored once)
    lock = crossval.load_lock()
    results = {
        "description": "Accuracy on the locked ~20% test set, scored once after tuning (D-057). These are the published accuracy figures.",
        "freeze_tag": tag,
        "locked_counts": {k: len(v) for k, v in lock.items()},
        "eligible_lots": lots["lot_count"]["test"],
        "lot_room": lots["lot_room"]["test"],
        "sibling_zoning": zoning["locked"],
        "fees": fees["locked"],
        "adu_uptake": adu,
        "demand": "no observable truth yet (D-057)",
    }
    n_missing = len(adu.get("test_set", {}).get("not_scored", []))
    if n_missing:
        print(f"ADU final test: {n_missing} county-year(s) of the D-082 set could not be scored (listed with reasons in the file)")
    crossval.final(results)
    print(f"Written: {crossval.FINAL.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
