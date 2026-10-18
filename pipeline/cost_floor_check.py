"""Cost-floor check against builder elicitation and the Census Survey of Construction (D-061, Stage A3).

What:   1. Builder-implied all-in cost of the elicited home (1,200 sq ft, Allegheny County; expert elicitation,
           validation/expert_elicitation/2026-10-16_allegheny_builder.json): Monte Carlo over the elicited ranges,
           all-in = (construction + soft costs + site work + fees + land) × (1 + profit and overhead); city-infill
           and suburban land separately.
        2. Construction cost per square foot, three ways: the elicitation; the Census Survey of Construction
           (Northeast median and average contract price per sq ft of contractor-built homes, excluding the lot);
           Census permit valuation per new single-family home ÷ the Northeast average new-home size (the
           valuation the model's floor starts from). Ratios of valuation to contract price are what the floor's
           gross-up (vg_bps_share_of_structure_price, 0.88 national, 0.63 Northeast in 2015) stands for.
Why:    The floor starts from declared permit valuations; the elicitation and the SOC say whether those understate
        what building costs in Pennsylvania. A check, not a fit (D-061: no fitted cost layer).
Inputs: data/processed/permits_county_annual.parquet; SOC tables downloaded at run time (keyless, public domain):
        https://www.census.gov/construction/chars/xls/squarefeet_cust.xls and contractpricesqft_cust.xls.
Output: validation/cost_floor_check.json
Usage:  uv run --with xlrd --with pandas python -m pipeline.cost_floor_check
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from statistics import median

import polars as pl

from pipeline.sealed import read_county_permits

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/census_soc_characteristics"
SOC = "https://www.census.gov/construction/chars/xls/{}"
COUNTIES = {"42003": "Allegheny", "42133": "York"}
YEARS = range(2020, 2025)


def soc_northeast() -> dict:
    import pandas as pd

    from pipeline.http import download

    RAW.mkdir(parents=True, exist_ok=True)
    for f in ("squarefeet_cust.xls", "contractpricesqft_cust.xls"):
        if not (RAW / f).exists():
            download(SOC.format(f), RAW / f)
    size = pd.read_excel(RAW / "squarefeet_cust.xls", sheet_name="SFTotalMedAvgSqFt", header=None)
    price = pd.read_excel(RAW / "contractpricesqft_cust.xls", sheet_name="ContractMedAvgPriceSqFt", header=None)
    out = {}
    for y in (2024, 2025):
        s = size[size[0].astype(str) == str(y)].iloc[0]
        p = price[price[0].astype(str) == str(y)].iloc[0]
        # Columns: 1 US median, 2 Northeast median, ..., 6 US average, 7 Northeast average.
        out[y] = {"size_median_sqft": int(s[2]), "size_average_sqft": int(s[7]),
                  "contract_price_per_sqft_median": float(p[2]), "contract_price_per_sqft_average": float(p[7])}
    return out


def builder_all_in(e: dict, draws: int = 20000, seed: int = 20261016) -> dict:
    rng = random.Random(seed)
    c = e["construction_only_cost_usd"]
    res = {}
    for land_key in ("city_infill", "suburban"):
        land = e["land_usd"][land_key]
        xs = []
        for _ in range(draws):
            construction = rng.triangular(c["low"], c["high"], c["central"])
            soft = construction * rng.uniform(*[e["soft_costs_share_of_construction"][k] for k in ("low", "high")])
            site = rng.uniform(e["site_work_and_utilities_usd"]["low"], e["site_work_and_utilities_usd"]["high"])
            fees = rng.uniform(e["permits_and_municipal_fees_usd"]["low"], e["permits_and_municipal_fees_usd"]["high"])
            lot = rng.uniform(land["low"], land["high"])
            profit = rng.uniform(e["builder_profit_and_overhead_share"]["low"], e["builder_profit_and_overhead_share"]["high"])
            xs.append((construction + soft + site + fees + lot) * (1 + profit))
        xs.sort()
        q = lambda p: round(xs[int(p * (len(xs) - 1))], -2)
        res[land_key] = {"p10": q(0.1), "p50": q(0.5), "p90": q(0.9), "p50_per_sqft": round(q(0.5) / 1200)}
    return res


def main() -> int:
    e = json.loads((ROOT / "validation/expert_elicitation/2026-10-16_allegheny_builder.json").read_text())
    soc = soc_northeast()
    p = read_county_permits(ROOT / "data/processed/permits_county_annual.parquet").filter(  # D-151: sealed dropped
        pl.col("geoid").is_in(list(COUNTIES)), pl.col("year").is_in(list(YEARS)))
    val = {r["geoid"]: r["v"] / r["u"] for r in p.group_by("geoid").agg(u=pl.col("units_1").sum(), v=pl.col("value_1").sum()).iter_rows(named=True)}
    ne = soc[2024]
    contract_mid = median([soc[y]["contract_price_per_sqft_median"] for y in soc])
    contract_avg = median([soc[y]["contract_price_per_sqft_average"] for y in soc])
    sizes = (ne["size_median_sqft"], ne["size_average_sqft"])
    counties = {}
    for g, name in COUNTIES.items():
        per_sqft = {f"at_{s}_sqft": round(val[g] / s) for s in sizes}
        counties[name] = {
            "permit_valuation_per_new_home_2020_2024": round(val[g]),
            "valuation_per_sqft": per_sqft,
            "valuation_per_sqft_after_model_grossup_0_88": {k: round(v / 0.88) for k, v in per_sqft.items()},
            "valuation_to_soc_contract_ratio": {f"{k}_vs_median": round(v / contract_mid, 2) for k, v in per_sqft.items()}
                                               | {f"{k}_vs_average": round(v / contract_avg, 2) for k, v in per_sqft.items()},
        }
    c = e["construction_only_cost_usd"]
    out = {
        "description": __doc__.split("\n\n")[0],
        "elicitation": "validation/expert_elicitation/2026-10-16_allegheny_builder.json (Paul Martinez, local builder/investor; expert input, not a published source)",
        "builder_construction_per_sqft": {"central": round(c["central"] / 1200), "low": e["construction_only_cost_usd"]["per_sqft"]["low"], "high": e["construction_only_cost_usd"]["per_sqft"]["high"]},
        "builder_all_in_1200_sqft_home": builder_all_in(e),
        "soc_northeast": soc,
        "soc_northeast_contract_price_per_sqft_2024_2025": {"median": contract_mid, "average": contract_avg},
        "counties": counties,
        "soc_source": "U.S. Census Bureau, Characteristics of New Housing (Survey of Construction), annual 2025 release (July 1, 2026): squarefeet_cust.xls, contractpricesqft_cust.xls; public domain",
    }
    (ROOT / "validation/cost_floor_check.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
