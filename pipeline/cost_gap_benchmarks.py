"""Public benchmarks beside the 2-4 unit cost-gap analysis (D-314). DISCLOSED ANALYSIS, NOT A VALIDATED FORECAST.

What:   From files already in the repository, the figures docs/COST-GAP-2-4.md sets beside the layer's terms, to show
        where benchmarks agree or disagree:
          - RHFS 2021 public use file, 2-4 unit rental properties (NUMCAT_R 01) with rent collected in 2020: weighted
            medians of operating expenses excluding taxes over rent collected (OPEX_R / TOTCOLL) and of income before
            property tax over market value ((TOTCOLL - OPEX_R) / MRKTVAL_R), national. The public file carries property
            taxes only as bands (OPTAX_R), so no figure here includes them;
          - BPS permit valuation against the Survey of Construction Northeast contract price per square foot
            (validation/cost_floor_check.json, Allegheny and York);
          - HMDA PA owner-occupied 2-4 unit purchase loans (validation/builder_econ/r2_inputs.json hmda_crosscheck).
Output: validation/builder_econ/cost_gap_benchmarks.json
Run:    uv run --frozen python -m pipeline.cost_gap_benchmarks
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RHFS = ROOT / "data/raw/census_rhfs_puf/2021_rhfspuf2021_v1_1.csv"
OUT = ROOT / "validation/builder_econ/cost_gap_benchmarks.json"


def wmedian(pairs: list[tuple[float, float]]) -> float | None:
    if not pairs:
        return None
    pairs.sort()
    tot, acc = sum(w for _, w in pairs), 0.0
    for v, w in pairs:
        acc += w
        if acc >= tot / 2:
            return v
    return pairs[-1][0]


def rhfs() -> dict:
    opex, cap = [], []
    with RHFS.open(encoding="latin-1", newline="") as f:
        for row in csv.DictReader(f):
            try:
                cat, w = int(row["NUMCAT_R"]), float(row["WEIGHT"])
                rent, ox, val = (float(row[k]) for k in ("TOTCOLL", "OPEX_R", "MRKTVAL_R"))
            except (KeyError, ValueError):
                continue
            if cat != 1 or rent <= 0 or ox < 0:
                continue
            opex.append((ox / rent, w))
            if val > 0:
                cap.append(((rent - ox) / val, w))
    return {"file": "data/raw/census_rhfs_puf/2021_rhfspuf2021_v1_1.csv (RHFS 2021 PUF v1.1, 2020 accounts)",
            "properties": len(opex), "opex_excl_tax_share_of_rent": wmedian(opex),
            "income_before_tax_over_market_value": wmedian(cap), "properties_with_value": len(cap)}


def main() -> int:
    cf = json.loads((ROOT / "validation/cost_floor_check.json").read_text())
    inp = json.loads((ROOT / "validation/builder_econ/r2_inputs.json").read_text())
    out = {"label": "disclosed analysis, not a validated forecast; illustrative (D-314): public benchmarks beside the cost-gap analysis",
           "made_by": "pipeline/cost_gap_benchmarks.py", "rhfs_2021_2_4_units": rhfs(),
           "bps_vs_soc_northeast": {"source": "validation/cost_floor_check.json", "allegheny": cf["counties"]["Allegheny"]["valuation_to_soc_contract_ratio"],
                                    "york": cf["counties"]["York"]["valuation_to_soc_contract_ratio"]},
           "hmda_pa_owner_occupied_2_4": inp["hmda_crosscheck"]}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["rhfs_2021_2_4_units"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
