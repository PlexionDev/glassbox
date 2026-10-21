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
import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/turbo/owner_rate.json"
NORTHEAST = ["09", "23", "25", "33", "34", "36", "42", "44", "50"]
# Census regions by state FIPS (Census Bureau regions and divisions).
REGIONS = {
    "Northeast": NORTHEAST,
    "Midwest": ["17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"],
    "South": ["01", "05", "10", "11", "12", "13", "21", "22", "24", "28", "37", "40", "45", "47", "48", "51", "54"],
    "West": ["02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"],
}


def afford_share(cost: float, value: float, ptax: float, inc_med: float, inc_p80: float, treasury: float,
                 spread=0.018, down=0.1, limit=0.28) -> float:
    r = (treasury + spread) / 12
    pay = cost * (1 - down) * r / (1 - (1 + r) ** -360) * 12 + ptax * value
    need = pay / limit
    mu, sd = math.log(inc_med), (math.log(inc_p80) - math.log(inc_med)) / 0.8416
    return 1 - NormalDist().cdf((math.log(need) - mu) / sd)


def _centre(pid: str) -> float:
    doc = yaml.safe_load((ROOT / "turbo/assumptions/t1_judgment.yaml").read_text())
    return float(next(p for p in doc["parameters"] if p["id"] == pid)["value"])


def region_rate(region: str) -> dict:
    spread, down, limit, ratio = (_centre(x) for x in ("t1_owner_mortgage_spread", "t1_owner_down_share", "t1_owner_payment_to_income", "t1_new_sf_value_ratio"))
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet")
    acs = acs.filter(pl.col("geoid").str.len_chars() == 5).filter(pl.col("geoid").str.slice(0, 2).is_in(REGIONS[region]))
    ty = pl.read_parquet(ROOT / "data/processed/treasury_yields_annual.parquet").filter(~pl.col("partial_year")).sort("year")
    treasury = float(ty["ust_10y_pct"].drop_nulls()[-1]) / 100
    qualified, households, skipped = 0.0, 0.0, []
    for r in acs.iter_rows(named=True):
        med, p80, occ, val = r.get("median_household_income_usd"), r.get("household_income_p80_usd"), r.get("occupied"), r.get("median_value_usd")
        if not (med and p80 and occ and val) or p80 <= med:
            skipped.append(r["geoid"])
            continue
        new = r.get("median_value_built_2020_later_usd") or ratio * val
        ptax = (r.get("median_real_estate_taxes_usd") or 0) / val
        qualified += occ * afford_share(new, new, ptax, med, p80, treasury, spread, down, limit)
        households += occ
    split = json.loads((ROOT / "validation/turbo/builder_split.json").read_text())["regions"][region]
    yrs = sorted(split)[-3:]
    owner_starts = sum((split[y]["contractor_built"] + split[y]["owner_built"]) * 1000 for y in yrs) / len(yrs)
    return {"decision": "D-240", "region": region, "years": yrs, "owner_commissioned_starts_per_year": round(owner_starts),
            "households": round(households), "income_qualified_households": round(qualified),
            "rate_per_qualified_household_per_year": round(owner_starts / qualified, 6),
            "treasury_10y": treasury, "owner_terms": {"mortgage_spread": spread, "down_share": down, "payment_to_income": limit, "new_value_ratio_where_unpublished": ratio},
            "counties_read": acs.height, "counties_skipped_missing_income_or_value": skipped,
            "basis": "ability to pay is judged on the new home's value; T1's owner channel applies the same basis (turbo/src/options.ts ownerChannelDraws), so households × share × rate summed over the region reproduces the SOC starts by construction at the centre terms and the latest Treasury, before T1's value-beats-cost gate (T1 varies the terms per draw and sets the channel to zero where value does not beat cost)",
            "method": "owner-commissioned SF starts (contractor-built + owner-built, Census SOC) ÷ households able to carry a new home at the county's new-home value (ACS), " + region,
            "grade": "derived from published data (Census SOC; ACS), with judgment in the owner terms (T1 centres, read from turbo/assumptions/t1_judgment.yaml) and a log-normal income fit through the ACS median and 80th percentile; SOC starts are rounded to thousands (about ±1.5 thousand on 22 thousand, roughly 7%)"}


def build() -> dict:
    """Every Census region. Denominators are ACS inputs (households, incomes, values) for all counties of a region, masked
    states included as inputs only (D-157 covers production outputs); no model output is read."""
    out = {r: region_rate(r) for r in REGIONS}
    return {**out["Northeast"], "regions": out}


def main() -> int:
    OUT.write_text(json.dumps(build(), indent=1) + "\n")
    for r, x in json.loads(OUT.read_text())["regions"].items():
        print(r, x["rate_per_qualified_household_per_year"], x["owner_commissioned_starts_per_year"], x["income_qualified_households"], len(x["counties_skipped_missing_income_or_value"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
