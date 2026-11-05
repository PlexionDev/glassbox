"""York removal from the D-042 lot-count truth set: diagnostic, not applied (D-297 item 14, D-299 item 1).

What:   Reruns the eligible-lot validation (pipeline/eligible_lots.validate, tuning split only, never --final)
        twice: on the committed truth file, and on a temporary copy without York (42133), whose PASDA parcel
        terms say internal use and illustration and demonstration purposes only. Writes the before/after
        figures to validation/accuracy/york_removal_diagnostic.json.
Why:    Freeze-3 keeps York (Paul, 2026-10-25); the next version, shown beside freeze-3, removes it. The
        disclosure cites these figures, so they come from a committed file and a committed script.
Checks: the "before" run must reproduce validation/eligible_lots_validation.json exactly (lot count and lot room
        parts), or the script stops. Nothing in the repository is changed except the output JSON; the truth copy
        lives in a temporary directory. The locked test set is not scored.
Usage:  uv run python -m validation.accuracy.york_removal_diagnostic   (or: uv run python validation/accuracy/york_removal_diagnostic.py)
"""

from __future__ import annotations

import json
import math
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline import eligible_lots  # noqa: E402

YORK = "42133"
OUT = ROOT / "validation/accuracy/york_removal_diagnostic.json"


def figures(r: dict) -> dict:
    lc, lr = r["lot_count"], r["lot_room"]
    b = lc["coefficients"]
    loo, hos = lc["train_leave_one_out"], lc["train_hide_one_state"]
    return {
        "lot_count_tuning_counties": r["counts"]["train"],
        "hide_one_county_typical_abs_all": loo["all"]["typical_abs"],
        "hide_one_county_p10_all": loo["all"]["p10"],
        "hide_one_county_p90_all": loo["all"]["p90"],
        "hide_one_county_typical_abs_suburban": loo["suburban"]["typical_abs"],
        "suburban_n": loo["suburban"]["n"],
        "hide_one_state_typical_abs_all": hos["all"]["typical_abs"],
        "eligible_k_rural": round(math.exp(b[0]), 4),
        "eligible_k_suburban": round(math.exp(b[0] + b[1]), 4),
        "eligible_k_urban": round(math.exp(b[0] + b[2]), 4),
        "between_state_variance": lc["state_pooling"]["between_state_variance"],
        "lot_room_n_with_acreage": lr["n_with_acreage"],
        "lot_room_coefficients": lr["coefficients"],
        "lot_room_hide_one_county_typical_abs_all": lr["train_leave_one_out"]["all"]["typical_abs"],
    }


def main() -> int:
    data_dir = ROOT / "data"
    committed = json.loads((ROOT / "validation/eligible_lots_validation.json").read_text())
    before = eligible_lots.validate(data_dir)
    for part in ("lot_count", "lot_room"):
        if json.loads(json.dumps(before[part])) != committed[part]:
            raise SystemExit(f"before run does not reproduce the committed {part}; stopping")
    truth = json.loads(eligible_lots.TRUTH.read_text())
    rows = [t for t in truth["rows"] if t["geoid"] != YORK]
    if len(rows) != len(truth["rows"]) - 1:
        raise SystemExit("York (42133) not found exactly once in the truth file")
    original = eligible_lots.TRUTH
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "eligible_lots_truth_without_york.json"
        copy.write_text(json.dumps({**truth, "rows": rows}))
        eligible_lots.TRUTH = copy
        try:
            after = eligible_lots.validate(data_dir)
        finally:
            eligible_lots.TRUTH = original
    out = {
        "label": "diagnostic, not applied",
        "decision": "D-299 item 1 (Paul, 2026-10-25): freeze-3 keeps York; York is disclosed as a known terms problem and removed in the next version, shown beside freeze-3",
        "what": "eligible-lot validation (pipeline/eligible_lots.validate, tuning split, no --final) on the committed truth file and on a copy without York (42133)",
        "york_terms": "PASDA metadata for York County parcels (2022 layer): developed for internal use, for illustration and demonstration purposes only (D-297 item 14)",
        "script": "validation/accuracy/york_removal_diagnostic.py",
        "inputs": ["validation/eligible_lots_truth.json", "validation/eligible_lots_validation.json", "data/processed/acs5_housing.parquet", "data/processed/county_land_area.parquet"],
        "before_reproduces_committed": True,
        "before": figures(before),
        "after_without_york": figures(after),
        "not_changed": "freeze-3 records, the locked set, registered scores, assumptions/eligibility.yaml and validation/eligible_lots_validation.json",
    }
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(out["before"]), json.dumps(out["after_without_york"]), sep="\n")
    print(f"Written: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
