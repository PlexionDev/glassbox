"""Cross-validation of the fee estimates the model uses (D-057; estimator since E-101, D-138).

What:   Since E-101 every county's fee level starts from the pooled fee prior (pipeline/fee_pool.py). This scores that
        prior on the fee tuning rows: each municipality is estimated by the prior median for its state and county class,
        refitted without every row of its county (hide-one-county); complete totals give an error in dollars, partial
        totals (lower bounds) check that the estimate is not below what is already known to be charged. Locked
        municipalities (~20%) are scored once with --final against a prior fitted on the tuning rows only.
Caveat: the earlier D-054 class medians (superseded) were set from all 16 rows before the lock existed (D-057). Locked
        towns' own recorded totals are applied to their own counties at run time (E-101 disclosure), so the locked
        score measures the prior's estimate for an unsampled town, not the model's county level in those counties.
Usage:  uv run python -m pipeline.fee_validation [--final]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from pipeline import crossval, fee_pool

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/fee_validation.json"


def _record(r: dict, est: float) -> dict:
    rec = {"municipality": r["unit"], "state": r["state"], "class": r["cls"], "actual": r["total"], "estimate": round(est), "error_usd": round(r["total"] - est)}
    if r["partial"]:
        rec["estimate_below_known_lower_bound"] = est < r["total"]
    return rec


def score(rows: list[dict], fit_rows: list[dict], hide_county: bool) -> tuple[list[dict], list[dict]]:
    complete, partial = [], []
    ft_all = None if hide_county else fee_pool.fit(fit_rows)
    for r in rows:
        ft = fee_pool.fit([q for q in fit_rows if q["county"] != r["county"]]) if hide_county else ft_all
        est = math.exp(fee_pool.level_prior(ft, r["state"], r["cls"])[0])
        (partial if r["partial"] else complete).append(_record(r, est))
    return complete, partial


def validate(final: bool = False, data_dir: Path = ROOT / "data") -> dict:
    rows = fee_pool.with_classes(fee_pool.raw_rows(), fee_pool.county_classes(data_dir))
    tune = fee_pool.tuning_rows(rows)
    complete, partial = score(tune, tune, hide_county=True)
    out = {
        "method": "E-101 (D-138): hide-one-county; estimate = median of the pooled fee prior (pipeline/fee_pool.py) for the row's state and county class, refitted without the row's county; partial totals are lower bounds",
        "complete_rows": {"summary": crossval.by_type([dict(e, error=e["error_usd"]) for e in complete]), "errors": complete},
        "partial_rows": {"n": len(partial), "estimate_below_known_lower_bound": sum(p["estimate_below_known_lower_bound"] for p in partial), "rows": partial},
        "locked": "scored once with --final (D-057)",
        "note": "Few complete rows (5 in Pennsylvania): errors are indicative, not a distribution. Superseded: the D-054 same-type median of complete rows.",
    }
    if final:
        c, p = score(crossval.held_out(rows, "fees", key="unit"), tune, hide_county=False)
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
