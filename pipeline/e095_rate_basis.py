"""E-095: restate the lot-split rate on the model's own eligible-lot denominator (follow-up to E-093, D-131).

What:   E-093 set the split rate's mean to 1.35 = 5,359 homes / 282,770 parcels / 14 years (Wegmann, Baqai and Conrad
        2023). That denominator is broader than the lots the model applies the rate to:
          (a) it includes deed-restricted parcels, which the model's eligible lots already exclude (lever 2's binding
              share; the Houston case's eligible share); the paper cites deed restrictions on about one-fourth of
              private parcels (Kapur 2004, p. 176);
          (b) it counts every parcel for all 14 years, but parcels beyond the Inner Loop became eligible only with the
              2013 extension (Ordinance 2013-343, Section 5 phase-in outside Loop 610 to about May 2015).
        This script recomputes the rate per 1,000 eligible lots a year on that basis:
          mean  = homes 2007-2020 / [parcels x (1 - deed share) x (inner share x 14 + beyond share x Y_beyond)]
          max   = the busiest year (2015) on the same basis (all areas eligible)
          min   = the slowest year with all areas eligible (2015-2020) on the same basis.
        Exhibit 2's chart read (it sums to about 1,220) is rescaled to the text's 1,392 events; homes per event 3.85.
        Ranges: beyond-Loop parcel share 0.72-0.85 (central 0.785; the model's own outside-Loop range), Y_beyond 6-7
        eligible years (2015-2020 or 2014-2020; central 6.5), deed share 0.25 (the paper's single figure). The
        beyond-Loop count (T5) is not used anywhere: every figure is citywide.
Why:    E-093 review finding (basis mismatch); the coordinator registered the follow-up as routine.
Usage:  uv run --frozen python -m pipeline.e095_rate_basis --out validation/experiments/e095/rate_basis.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pipeline.e093_diagnosis import EXHIBIT2, PAPER

DEED = PAPER["deed_restricted_share_of_parcels"]
BEYOND = {"low": 0.72, "central": 0.785, "high": 0.85}
Y_BEYOND = {"low": 6.0, "central": 6.5, "high": 7.0}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    homes, events, parcels = PAPER["sf2th_units_2007_2020"], PAPER["sf2th_events_2007_2020"], PAPER["unprotected_sf_parcels_2007"]
    hpe = homes / events
    scale = events / sum(EXHIBIT2.values())
    eligible_parcels = parcels * (1 - DEED)

    def mean_rate(b: float, y: float) -> float:
        return homes / (eligible_parcels * ((1 - b) * 14 + b * y)) * 1000

    means = {f"beyond {b}, years {y}": round(mean_rate(b, y), 3) for b in BEYOND.values() for y in Y_BEYOND.values()}
    central = mean_rate(BEYOND["central"], Y_BEYOND["central"])
    yearly_all_eligible = {y: EXHIBIT2[y] * scale * hpe / eligible_parcels * 1000 for y in range(2015, 2021)}
    peak = max(yearly_all_eligible.values())
    low = min(yearly_all_eligible.values())
    lo, hi = round(low, 2), round(peak, 2)
    m = round(central, 2)
    mode = round(3 * m - lo - hi, 2)
    if not (lo <= mode <= hi):
        raise SystemExit(f"no triangular with mean {m} on [{lo}, {hi}]")
    out = {
        "experiment": "E-095", "decision": "D-131",
        "source": PAPER["citation"], "copy_sha256": PAPER["copy_sha256"],
        "basis": "homes on split lots per 1,000 eligible lots a year: unprotected single-family parcels not deed-restricted, counted only in years each area was eligible (inner Loop 2007-2020; beyond the Loop 2014/2015-2020)",
        "inputs": {"homes": homes, "events": events, "homes_per_event": round(hpe, 3), "unprotected_parcels_2007": parcels,
                   "deed_restricted_share": DEED, "eligible_parcels": round(eligible_parcels), "beyond_loop_parcel_share": BEYOND,
                   "beyond_loop_eligible_years": Y_BEYOND, "exhibit2_rescale_to_text_total": round(scale, 3)},
        "e093_rate_mean_for_comparison": round(homes / parcels / 14 * 1000, 3),
        "deed_only_restatement": round(homes / eligible_parcels / 14 * 1000, 3),
        "mean_rate_by_assumption": means,
        "mean_rate_central": round(central, 3),
        "yearly_rate_all_areas_eligible_2015_2020": {y: round(v, 3) for y, v in yearly_all_eligible.items()},
        "triangular": {"min": lo, "mode": mode, "max": hi, "mean": m},
        "t5_used": "no: the beyond-Loop count is not an input; the minimum is the slowest citywide year with all areas eligible (E-093's minimum, T5's own count, is dropped)",
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("deed_only_restatement", "mean_rate_by_assumption", "mean_rate_central", "yearly_rate_all_areas_eligible_2015_2020", "triangular")}, indent=1))


if __name__ == "__main__":
    main()
