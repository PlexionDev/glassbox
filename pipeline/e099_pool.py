"""E-099: partial pooling of lot-split rates across places with published split counts (Paul's principle, 2026-10-17).

What:   One mechanism everywhere, with place-specific inputs. Each evidence place i has a count of lot splits y_i and an
        exposure E_i in mature eligible lot-years (the model's own units: the rate the lot-split mechanism applies before
        demand absorption is splits per eligible lot per year at maturity, so E_i = eligible lots x sum of the ramp over
        the years counted x demand absorption). Rates are Gamma(alpha, beta) across places and counts Poisson given the
        rate (empirical Bayes, negative-binomial marginal likelihood, fitted by grid search). A place's estimate is its
        posterior Gamma(alpha + y_i, beta + E_i): the shrinkage weight toward its own data is w_i = E_i / (beta + E_i).
        A place with no local count borrows the prior Gamma(alpha, beta) of SIMILAR places.
Similar: by home value relative to the U.S. median of the same ACS vintage: "lower-value" below 1.5 x, "higher-value" at or
        above (defined before any run). A band with fewer than 3 evidence places borrows the full pool's prior.
Places: Houston inner Loop (Wegmann, Baqai and Conrad 2023: 96.6% of 1,392 splits 2007-2020; mature since 1998, 14 years;
          eligible lots 282,770 x 0.75 not deed-restricted x 0.215 inside the Loop; absorption as the T5 run);
        Houston beyond the Inner Loop (T5's own count, like-for-like 116.3 homes / 3.85 homes per split, permits
          2014-2020; lots 282,770 x 0.75 x 0.785; the model's mean ramp sum over 2015-2020 x absorption) - a disclosed
          tuning input;
        13 California cities, SB 9 lot-split applications January-November 2022 (Terner Center Table 1; first year:
          single-family detached homes x binding share 0.5 x E[min(1, 1/R)] for R ~ U(2, 6) x 11/12 x the county's
          absorption p50 from the lever run on California).
        Values: Houston areas = city median (ACS 2017-2021 B25077) x the area's ratio of mean values
        (validation/experiments/e096/houston_values.json); California cities = their ACS 2017-2021 B25077 medians; both
        relative to the U.S. median 244,900 (same file).
Output: per band the prior (alpha, beta), its mean, and a lognormal matched to it (the lever draws
        rate = exp(mu + sigma z), z ~ N(0, 1)); per place the posterior and w_i; for each California city the
        leave-one-out prior of its band (for the SB 9 gate). Rates are splits per 1,000 eligible lot-years at maturity.
Usage:  uv run --frozen python -m pipeline.e099_pool --b25077 <acsdt5y2021-b25077.dat> --ca-run outputs/w9f/ca_e095/run_06.json \
            --out validation/experiments/e099/pool.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import polars as pl

from pipeline.e093_diagnosis import PAPER
from pipeline.e093_sb9_check import CITIES, MONTHS

ROOT = Path(__file__).resolve().parent.parent
CITY_COUNTY = {"0602000": "06059", "0603526": "06029", "0606000": "06001", "0608954": "06037", "0617988": "06013", "0643000": "06037",
               "0644000": "06037", "0664000": "06067", "0666000": "06073", "0667000": "06075", "0668000": "06085", "0669196": "06083", "0670280": "06085"}
BAND_RATIO = 1.5
MIN_PLACES = 3
BINDING_MEAN = 0.5
FIRST_YEAR_RAMP = math.log(3) / 4  # E[min(1, 1/R)], R ~ U(2, 6) (always 1/R here)
HOUSTON_RAMP_SUM = 4.47  # mean sum of ramp(t, R) over the 6 active years 2015-2020 (e099/attribution.json)


def nb_loglik(alpha: float, beta: float, places: list[dict]) -> float:
    s = 0.0
    for p in places:
        y, e = p["y"], p["E"]
        s += math.lgamma(alpha + y) - math.lgamma(alpha) - math.lgamma(y + 1) + alpha * math.log(beta / (beta + e)) + y * math.log(e / (beta + e))
    return s


def fit(places: list[dict]) -> dict:
    """Grid search on log alpha in [-3, 4.6] and log mean around the pooled rate (max likelihood)."""
    pooled = sum(p["y"] for p in places) / sum(p["E"] for p in places)
    best = None
    for i in range(0, 153):
        la = -3 + i * 0.05
        a = math.exp(la)
        for j in range(0, 241):
            lm = math.log(max(pooled, 1e-9)) - 6 + j * 0.05
            m = math.exp(lm)
            ll = nb_loglik(a, a / m, places)
            if best is None or ll > best[0]:
                best = (ll, a, a / m)
    ll, a, b = best
    return {"alpha": a, "beta": b, "mean_per_1000": a / b * 1000, "loglik": ll, "places": [p["name"] for p in places]}


def lognormal(a: float, b: float) -> dict:
    mean, var = a / b, a / b ** 2
    s2 = math.log(1 + var / mean ** 2)
    return {"mu_ln_per_1000": math.log(mean * 1000) - s2 / 2, "sigma_ln": math.sqrt(s2)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--b25077", required=True)
    ap.add_argument("--ca-run", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    med = {}
    with open(a.b25077) as f:
        f.readline()
        for line in f:
            g, v = line.split("|")[:2]
            if g == "0100000US" or g.startswith("1600000US06") or g == "1600000US4835000":
                med[g] = float(v)
    us = med["0100000US"]
    hv = json.loads((ROOT / "validation/experiments/e096/houston_values.json").read_text())["ratios"]
    city = med["1600000US4835000"]
    att = json.loads((ROOT / "validation/experiments/e099/attribution.json").read_text())
    absorb_h = att["stages"]["ramp_and_absorption"]["absorption_p50"]
    lots = PAPER["unprotected_sf_parcels_2007"] * (1 - PAPER["deed_restricted_share_of_parcels"])
    events = PAPER["sf2th_events_2007_2020"]
    hpe = PAPER["sf2th_units_2007_2020"] / events
    lfl = att["totals"]["paper_like_for_like_2014_2020_permits_central"]
    places = [
        {"name": "Houston inner Loop", "kind": "houston", "y": events * (1 - PAPER["share_units_beyond_inner_loop"]), "E": lots * 0.215 * 14 * absorb_h,
         "value_ratio": city * hv["inner_loop_to_city_mean"] / us},
        {"name": "Houston beyond the Inner Loop (T5)", "kind": "houston", "y": lfl / hpe, "E": lots * 0.785 * HOUSTON_RAMP_SUM * absorb_h,
         "value_ratio": city * hv["beyond_loop_to_city_mean"] / us},
    ]
    ca = json.loads(Path(a.ca_run).read_text())["demand_absorption"]["counties"]
    ab = {c["geoid"]: c["absorption"]["p50"] for c in ca}
    acs = pl.read_parquet(ROOT / "data" / "processed" / "acs5_place_housing.parquet").filter(pl.col("geoid").is_in(list(CITIES)))
    det = {r["geoid"]: r["units_1_detached"] for r in acs.to_dicts()}
    for g, (name, apps) in CITIES.items():
        places.append({"name": name, "kind": "sb9", "geoid": g, "y": float(apps), "E": det[g] * BINDING_MEAN * FIRST_YEAR_RAMP * MONTHS / 12 * ab[CITY_COUNTY[g]],
                       "value_ratio": med["1600000US" + g] / us, "sf_detached": det[g], "absorption": ab[CITY_COUNTY[g]]})
    for p in places:
        p["band"] = "higher" if p["value_ratio"] >= BAND_RATIO else "lower"
        p["raw_per_1000"] = p["y"] / p["E"] * 1000

    def band_prior(band: str, exclude: str | None = None) -> dict:
        ps = [p for p in places if p["band"] == band and p["name"] != exclude]
        if len(ps) < MIN_PLACES:
            ps = [p for p in places if p["name"] != exclude]
            r = fit(ps)
            r["fallback"] = "full pool (band has fewer than 3 places)"
            return r
        return fit(ps)

    priors = {b: band_prior(b) for b in ("lower", "higher")}
    for b, r in priors.items():
        r["lognormal"] = lognormal(r["alpha"], r["beta"])
    for p in places:
        pr = priors[p["band"]]
        pa, pb = pr["alpha"] + p["y"], pr["beta"] + p["E"]
        p["shrinkage_weight"] = p["E"] / (pr["beta"] + p["E"])
        p["posterior_mean_per_1000"] = pa / pb * 1000
        p["posterior_lognormal"] = lognormal(pa, pb)
        if p["kind"] == "sb9":
            loo = band_prior(p["band"], exclude=p["name"])
            p["loo_prior"] = {"alpha": loo["alpha"], "beta": loo["beta"], "mean_per_1000": loo["mean_per_1000"], "lognormal": lognormal(loo["alpha"], loo["beta"]),
                              **({"fallback": loo["fallback"]} if "fallback" in loo else {})}
    rnd = lambda x: round(x, 6) if isinstance(x, float) else x
    out = {
        "experiment": "E-099", "decision": "D-135",
        "units": "splits per 1,000 eligible lot-years at maturity, before demand absorption (the lot-split mechanism's rate / homes per split)",
        "similarity": f"home value relative to the U.S. median of the same ACS vintage: lower-value < {BAND_RATIO}, higher-value >= {BAND_RATIO}; bands with fewer than {MIN_PLACES} places borrow the full pool",
        "us_median_2017_2021": us, "houston_city_median_2017_2021": city,
        "priors": {b: {k: (rnd(v) if not isinstance(v, dict) else {kk: rnd(vv) for kk, vv in v.items()}) for k, v in r.items()} for b, r in priors.items()},
        "places": [{k: (rnd(v) if not isinstance(v, dict) else {kk: (rnd(vv) if not isinstance(vv, dict) else {k3: rnd(v3) for k3, v3 in vv.items()}) for kk, vv in v.items()}) for k, v in p.items()} for p in places],
        "disclosures": ["T5's own count is the Houston beyond-Loop place's local evidence (tuning input); the SB 9 counts set the higher-value prior and are held out city by city in the gate (leave-one-out).",
                        "Exposure uses the model's own binding share, ramp and absorption; applications are an upper bound on permitted splits."],
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"priors": {b: {k: out["priors"][b][k] for k in ("alpha", "beta", "mean_per_1000", "places", "lognormal")} for b in out["priors"]},
                      "places": [(p["name"], p["band"], round(p["raw_per_1000"], 3), round(p["shrinkage_weight"], 3), round(p["posterior_mean_per_1000"], 3)) for p in places]}, indent=1))


if __name__ == "__main__":
    main()
