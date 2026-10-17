"""E-104: land price joins the lot-split similarity measure (follow-up to E-103, D-141; Paul, 2026-10-17).

What:   E-103's prior (per-place shrunk rates, log scale, similarity weights only, Cauchy kernel h = 0.5 SD) with a third
        feature, x3 = log(FHFA standardized land value of a quarter-acre lot; pooled cross-section, all single-family
        parcels). The standardized value is used rather than the as-is value per acre because it holds lot size fixed,
        so it measures the price of land and does not repeat the density feature.
          weights   1/3 each for value, density and land price (no evidence that one matters more; the paper's logit has
                    value and location effects, and land price is the closest observable to what a split buys);
          kernel    Cauchy, h = 0.5 SD (unchanged from E-103, so only the added feature differs); scales = each
                    feature's SD across the 15 places.
Mapping (finest FHFA geography available):
        Houston inner Loop / beyond the Loop: tracts (FHFA tract tab, 2010 tracts) of Harris County inside / outside the
          Loop 610 polygon, the land value of the tract holding the area's median home (homes from the model's tract
          table, ACS 2020-2024 on 2020 tracts; FHFA tracts are 2010's and are matched by ID, so only unchanged tracts
          count: 36% of Harris homes - disclosed, E-104 review); Houston beyond the Loop includes Harris suburbs (as E-102).
        California cities: their county's value (no tract-to-place table; as the density feature).
        Counties (every county of the national tables, for the lever): the FHFA county value; a county FHFA does not
          cover takes the mean log land value of its 5 most similar FHFA counties on standardized log home value and log
          density (scales over all FHFA counties) - filled from similar places, never a fixed default; flagged.
Inputs: the FHFA tables (pipeline fhfa_land_county / fhfa_land_tract; --land-dir), data/processed acs5_housing and
        tract_housing, validation/experiments/e103/evidence.json (places, y, E, features, shrunk-rate basis).
Output: validation/experiments/e104/evidence.json and validation/split_rate_evidence.json (read by the lever), with the
        county land-price map.
Usage:  uv run --frozen python -m pipeline.e104_evidence --land-dir data/processed --out validation/experiments/e104/evidence.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import polars as pl

from pipeline.e099_pool import CITY_COUNTY
from pipeline.e102_evidence import median_home_density
from pipeline.e103_evidence import gamma_from_lognormal, prior, shrunk_rates
from pipeline.e102_evidence import lognormal
from pipeline.houston_loop610_share import LOOP_610, inside

ROOT = Path(__file__).resolve().parent.parent
WEIGHTS = {"log_value_ratio": 1 / 3, "log_density": 1 / 3, "log_land_price": 1 / 3}
BANDWIDTH = 0.5
K_FILL = 5
US_MEDIAN_LIVE = 332700  # lsc_us_median_value (ACS 2020-2024), as the lever


def median_home_land(tracts: list[dict], land: dict[str, float]) -> float:
    """Land value of the tract holding the median home (model tract table homes), among tracts whose ID has an FHFA value."""
    ts = sorted(((t["housing_units"], land[t["tract"]]) for t in tracts if (t["housing_units"] or 0) > 0 and t["tract"] in land), key=lambda x: x[1])
    total, cum = sum(h for h, _ in ts), 0.0
    for h, v in ts:
        cum += h
        if cum >= total / 2:
            return v
    raise ValueError("no tracts with land values")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--land-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ld = Path(a.land_dir)
    lc = {r["geoid"]: r["land_value_quarter_acre_std"] for r in pl.read_parquet(ld / "fhfa_land_county.parquet").to_dicts() if r["land_value_quarter_acre_std"]}
    lt = {r["geoid"]: r["land_value_quarter_acre_std"] for r in pl.read_parquet(ld / "fhfa_land_tract.parquet").to_dicts() if r["land_value_quarter_acre_std"]}
    tr = pl.read_parquet(ROOT / "data/processed/tract_housing.parquet").to_dicts()
    byc: dict[str, list[dict]] = {}
    for t in tr:
        byc.setdefault(t["geoid"], []).append(t)
    harris = byc["48201"]
    inner = [t for t in harris if inside(t["lat"], t["lon"], LOOP_610)]
    outer = [t for t in harris if not inside(t["lat"], t["lon"], LOOP_610)]
    e103 = json.loads((ROOT / "validation/experiments/e103/evidence.json").read_text())
    places = [{k: v for k, v in p.items() if k not in ("prior_excluding_self", "posterior", "shrinkage_weight", "shrunk_rate_per_lot_year")} for p in e103["places"]]
    land_place = {"Houston inner Loop": median_home_land(inner, lt), "Houston beyond the Inner Loop (T5)": median_home_land(outer, lt)}
    for p in places:
        p["log_land_price"] = math.log(land_place[p["name"]] if p["kind"] == "houston" else lc[CITY_COUNTY[p["geoid"]]])
        p["land_source"] = "FHFA tracts (median home's tract)" if p["kind"] == "houston" else f"FHFA county {CITY_COUNTY[p['geoid']]}"
    # County map for the lever: FHFA county value, or the mean log value of the 5 most similar FHFA counties.
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet").filter(pl.col("geoid").str.len_chars() == 5).to_dicts()
    feats = {}
    for r in acs:
        g = r["geoid"]
        d = median_home_density(byc[g]) if g in byc and any((t["housing_units"] or 0) > 0 and t["land_sqmi"] > 0 for t in byc[g]) else None
        if r["median_value_usd"] and d:
            feats[g] = (math.log(r["median_value_usd"] / US_MEDIAN_LIVE), math.log(d))
    have = [g for g in feats if g in lc]
    sv = (sum((feats[g][0] - sum(feats[h][0] for h in have) / len(have)) ** 2 for g in have) / (len(have) - 1)) ** 0.5
    sd = (sum((feats[g][1] - sum(feats[h][1] for h in have) / len(have)) ** 2 for g in have) / (len(have) - 1)) ** 0.5
    county = {}
    for g, (v, d) in feats.items():
        if g in lc:
            county[g] = {"log_land_price": math.log(lc[g]), "filled": False}
        else:
            near = sorted(have, key=lambda h: ((feats[h][0] - v) / sv) ** 2 + ((feats[h][1] - d) / sd) ** 2)[:K_FILL]
            county[g] = {"log_land_price": sum(math.log(lc[h]) for h in near) / K_FILL, "filled": True, "from": near}
    sdv = lambda k: (sum((p[k] - sum(q[k] for q in places) / len(places)) ** 2 for p in places) / (len(places) - 1)) ** 0.5
    settings = {"features": list(WEIGHTS), "weights": WEIGHTS, "scales": {k: sdv(k) for k in WEIGHTS}, "bandwidth": BANDWIDTH, "kernel": "cauchy"}
    rates, g = shrunk_rates(places)
    settings["pool_alpha"], settings["pool_beta"] = g["alpha"], g["beta"]
    for p in places:
        p["shrunk_rate_per_lot_year"] = rates[p["name"]]
    for p in places:
        pr = prior(p, places, rates, settings, exclude=p["name"])
        p["prior_excluding_self"] = pr
        a0, b0 = gamma_from_lognormal(pr["lognormal"]["mu_ln_per_1000"], pr["lognormal"]["sigma_ln"])
        pa, pb = a0 + p["y"], b0 + p["E"]
        p["shrinkage_weight"] = p["E"] / (b0 + p["E"])
        p["posterior"] = {"mean_per_1000": pa / pb * 1000, "lognormal": lognormal(pa, pb)}
    out = {"experiment": "E-104", "decision": "D-141", "units": "splits per 1,000 eligible lot-years at maturity, before demand absorption",
           "settings": settings, "rate_basis": "per-place shrunk rates (E-103), similarity weights only, log scale",
           "land_prices": {"source": "FHFA, The Price of Residential Land for Counties, ZIP Codes, and Census Tracts in the United States, v4.0 (June 2024); FHFA Working Paper 19-01 (Davis, Larson, Oliner and Shui)",
                           "terms": "no explicit terms of use are posted; treated as a U.S. federal agency publication (Paul, 2026-10-17)",
                           "measure": "standardized land value of a quarter-acre lot (pooled cross-section, all single-family parcels)",
                           "county_fill": f"{K_FILL} most similar FHFA counties on standardized log home value and log density (mean log land value)",
                           "counties_mapped": len(county), "counties_filled": sum(1 for v in county.values() if v["filled"])},
           "places": places, "county_log_land_price": {k: county[k] for k in sorted(county)}}
    txt = json.dumps(out, indent=1) + "\n"
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(txt)
    (ROOT / "validation" / "split_rate_evidence.json").write_text(txt)
    pa_nh = {k: v for k, v in county.items() if k[:2] in ("42", "33")}
    print(json.dumps({"scales": settings["scales"], "places": [(p["name"][:24], round(p["log_land_price"], 2)) for p in places],
                      "pa_nh_filled": [k for k, v in pa_nh.items() if v["filled"]], "counties": len(county), "filled": out["land_prices"]["counties_filled"]}, indent=1))


if __name__ == "__main__":
    main()
