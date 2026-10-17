"""E-102: similarity-weighted pooling of lot-split rates (Paul, 2026-10-17; follow-up to E-099, D-139).

What:   Replaces E-099's two value bands. Every place's split-rate prior is the similarity-weighted average of the places
        with split counts, then shrunk toward its own data by strength, as in E-099:
          features   x1 = log(median home value / U.S. median of the same ACS vintage)  (home values)
                     x2 = log(density of the tract holding the place's median home, homes per sq mi, 2010 Census
                          tracts; the model's own density measure, medianHomeDensity)     (lot size: land per home, inverted)
                     Land prices: the FHFA residential land-price data (Davis, Larson, Oliner and Shui) state no terms
                     of use, so they are not used (a question for Paul); x2 stands in for lot size only.
          distance   d^2 = sum_k w_k ((x_k,t - x_k,i) / s_k)^2, w = (0.5, 0.5) (no evidence that one matters more; the
                     paper's logit has both value and location effects), s_k = the SD of x_k across the 15 places.
          kernel     k = exp(-d^2 / (2 h^2)), h = 1 (one standard deviation: a place at 2 SD gets weight 0.14).
          prior mean m_t = sum_i k_ti y_i / sum_i k_ti E_i (exposure-weighted, so tiny places with extreme raw rates do
                     not dominate: E-099 review finding 4); a place is never in its own prior.
          dispersion alpha from the E-099 full-pool negative-binomial fit (one alpha for every place; conservative:
                     dispersion around a common mean, not around the similarity mean).
          prior      Gamma(alpha, alpha / m_t); posterior with own counts Gamma(alpha + y, alpha / m_t + E);
                     lognormal-matched for drawing (sigma^2 = ln(1 + 1/a), mu = ln(mean x 1000) - sigma^2 / 2).
Places: the 15 of E-099 (validation/experiments/e099/pool.json: y, E, value ratio), with x2 from the model's tract table
        (data/processed/tract_housing.parquet, 2010 Census homes and land): Houston inner Loop = Harris County tracts
        with internal points inside the Loop 610 polygon; Houston beyond the Loop = Harris County tracts outside it (this
        includes suburbs outside the city: a disclosed approximation); a California city = its county's tracts (no
        tract-to-place table is used; disclosed). Counties in a lever run use the same measure over their own tracts.
Output: validation/experiments/e102/evidence.json (places, features, settings) read by cli/run.ts for the lever; the
        Houston beyond-Loop place's posterior (T5 overlay); each SB 9 city's leave-one-out prior (the gate).
Usage:  uv run --frozen python -m pipeline.e102_evidence --out validation/experiments/e102/evidence.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import polars as pl

from pipeline.e099_pool import CITY_COUNTY, fit
from pipeline.houston_loop610_share import LOOP_610, inside

ROOT = Path(__file__).resolve().parent.parent
WEIGHTS = {"log_value_ratio": 0.5, "log_density": 0.5}
BANDWIDTH = 1.0




def median_home_density(tracts: list[dict]) -> float:
    """Density of the tract holding the median home (as model/src/eligibility.ts medianHomeDensity)."""
    ts = sorted(((t["housing_units"], t["housing_units"] / t["land_sqmi"]) for t in tracts if (t["housing_units"] or 0) > 0 and t["land_sqmi"] > 0), key=lambda x: x[1])
    total, cum = sum(h for h, _ in ts), 0.0
    for h, dd in ts:
        cum += h
        if cum >= total / 2:
            return dd
    raise ValueError("no tracts")


def kernel_prior(target: dict, places: list[dict], scales: dict, alpha: float) -> dict:
    num = den = wsum = 0.0
    for p in places:
        d2 = sum(w * ((target[k] - p[k]) / scales[k]) ** 2 for k, w in WEIGHTS.items())
        kk = math.exp(-d2 / (2 * BANDWIDTH ** 2))
        num += kk * p["y"]
        den += kk * p["E"]
        wsum += kk
    m = num / den
    return {"mean_per_1000": m * 1000, "alpha": alpha, "beta": alpha / m, "kernel_weight_sum": wsum}


def lognormal(a: float, b: float) -> dict:
    s2 = math.log(1 + 1 / a)
    return {"mu_ln_per_1000": math.log(a / b * 1000) - s2 / 2, "sigma_ln": math.sqrt(s2)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    pool = json.loads((ROOT / "validation/experiments/e099/pool.json").read_text())
    tr = pl.read_parquet(ROOT / "data" / "processed" / "tract_housing.parquet").to_dicts()
    by_county: dict[str, list[dict]] = {}
    for t in tr:
        by_county.setdefault(t["geoid"], []).append(t)
    harris = by_county["48201"]
    inner = [t for t in harris if inside(t["lat"], t["lon"], LOOP_610)]
    outer = [t for t in harris if not inside(t["lat"], t["lon"], LOOP_610)]
    dens = {"Houston inner Loop": median_home_density(inner), "Houston beyond the Inner Loop (T5)": median_home_density(outer)}
    places = []
    for p in pool["places"]:
        if p["kind"] == "sb9":
            dens[p["name"]] = median_home_density(by_county[CITY_COUNTY[p["geoid"]]])
        places.append({"name": p["name"], "kind": p["kind"], "y": p["y"], "E": p["E"], "log_value_ratio": math.log(p["value_ratio"]),
                       "log_density": math.log(dens[p["name"]]), **({"geoid": p["geoid"], "sf_detached": p["sf_detached"], "absorption": p["absorption"]} if p["kind"] == "sb9" else {})})
    sd = lambda k: (sum((p[k] - sum(q[k] for q in places) / len(places)) ** 2 for p in places) / (len(places) - 1)) ** 0.5
    scales = {k: sd(k) for k in WEIGHTS}
    alpha = fit(places)["alpha"]
    for p in places:
        others = [q for q in places if q["name"] != p["name"]]
        pr = kernel_prior(p, others, scales, alpha)
        p["prior_excluding_self"] = {**pr, "lognormal": lognormal(pr["alpha"], pr["beta"])}
        pa, pb = pr["alpha"] + p["y"], pr["beta"] + p["E"]
        p["shrinkage_weight"] = p["E"] / (pr["beta"] + p["E"])
        p["posterior"] = {"mean_per_1000": pa / pb * 1000, "lognormal": lognormal(pa, pb)}
    out = {"experiment": "E-102", "decision": "D-139",
           "units": "splits per 1,000 eligible lot-years at maturity, before demand absorption (as E-099)",
           "settings": {"features": list(WEIGHTS), "weights": WEIGHTS, "scales": scales, "bandwidth": BANDWIDTH, "kernel": "gaussian exp(-d^2/(2h^2))",
                        "alpha": alpha, "alpha_source": "E-099 full-pool negative-binomial fit (all 15 places)", "prior_mean": "exposure-weighted kernel mean, own place excluded"},
           "land_prices": "not used: FHFA residential land-price data state no terms of use (question for Paul)",
           "places": places}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    # The lever reads the same file at a stable path (cli/run.ts SPLIT_EVIDENCE).
    (ROOT / "validation" / "split_rate_evidence.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"scales": scales, "alpha": alpha, "places": [(p["name"], round(p["log_value_ratio"], 2), round(p["log_density"], 2), round(p["prior_excluding_self"]["mean_per_1000"], 3), round(p["shrinkage_weight"], 3)) for p in places]}, indent=1))


if __name__ == "__main__":
    main()
