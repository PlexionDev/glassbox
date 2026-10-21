"""Owner-commissioned 'wanting to build' rate (D-240; Paul, 2026-10-20).

What:   The yearly share of income-qualified households that commission a new single-family home, for the Northeast:
        owner-commissioned single-family starts (Census Survey of Construction, contractor-built + owner-built, mean of the
        last three years; validation/turbo/builder_split.json) ÷ households able to carry a new home's payment, summed
        over the region's counties (ACS 5-year occupied units, median and 80th-percentile household income, median value
        of homes built 2020 or later, else 1.3 × the median value; the T1 owner terms at their stated centres: mortgage at
        the 10-year Treasury + 1.8 points, 10% down, 28% of income, property tax at the county's effective rate).
        Writes validation/turbo/owner_rate.json. Derived from published data; the T1 range around it is judgment.
Usage:  uv run python tools/turbo_owner_rate.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import NormalDist

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/turbo/owner_rate.json"
NORTHEAST = ["09", "23", "25", "33", "34", "36", "42", "44", "50"]


def afford_share(cost: float, value: float, ptax: float, inc_med: float, inc_p80: float, treasury: float,
                 spread=0.018, down=0.1, limit=0.28) -> float:
    r = (treasury + spread) / 12
    pay = cost * (1 - down) * r / (1 - (1 + r) ** -360) * 12 + ptax * value
    need = pay / limit
    mu, sd = math.log(inc_med), (math.log(inc_p80) - math.log(inc_med)) / 0.8416
    return 1 - NormalDist().cdf((math.log(need) - mu) / sd)


def build() -> dict:
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet")
    acs = acs.filter(pl.col("geoid").str.len_chars() == 5).filter(pl.col("geoid").str.slice(0, 2).is_in(NORTHEAST))
    ty = pl.read_parquet(ROOT / "data/processed/treasury_yields_annual.parquet").filter(~pl.col("partial_year")).sort("year")
    treasury = float(ty["ust_10y_pct"].drop_nulls()[-1]) / 100
    qualified, households = 0.0, 0.0
    for r in acs.iter_rows(named=True):
        med, p80, occ, val = r.get("median_household_income_usd"), r.get("household_income_p80_usd"), r.get("occupied"), r.get("median_value_usd")
        if not (med and p80 and occ and val) or p80 <= med:
            continue
        new = r.get("median_value_built_2020_later_usd") or 1.3 * val
        ptax = (r.get("median_real_estate_taxes_usd") or 0) / val
        qualified += occ * afford_share(new, new, ptax, med, p80, treasury)
        households += occ
    split = json.loads((ROOT / "validation/turbo/builder_split.json").read_text())["regions"]["Northeast"]
    yrs = sorted(split)[-3:]
    owner_starts = sum((split[y]["contractor_built"] + split[y]["owner_built"]) * 1000 for y in yrs) / len(yrs)
    return {"decision": "D-240", "region": "Northeast", "years": yrs, "owner_commissioned_starts_per_year": round(owner_starts),
            "households": round(households), "income_qualified_households": round(qualified),
            "rate_per_qualified_household_per_year": round(owner_starts / qualified, 6),
            "treasury_10y": treasury, "owner_terms": {"mortgage_spread": 0.018, "down_share": 0.1, "payment_to_income": 0.28},
            "method": "owner-commissioned SF starts (contractor-built + owner-built, Census SOC) ÷ households able to carry a new home at the county's new-home value (ACS), Northeast",
            "grade": "derived from published data (Census SOC; ACS); the owner terms are the T1 judgment centres"}


def main() -> int:
    OUT.write_text(json.dumps(build(), indent=1) + "\n")
    print(json.dumps(json.loads(OUT.read_text()), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
