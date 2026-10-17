"""E-103: similarity-weighted pooling of per-place shrunk split rates (follow-up to E-102, D-140).

What:   E-102's prior mean m = sum k y / sum k E weighted places by similarity x exposure, so Houston's two areas (528k and
        616k lot-years against 1k-69k for the SB 9 cities) set most of every county's prior. E-103:
          per-place rate  each place's own rate, partially pooled toward the full pool (E-099's negative-binomial
                          Gamma(alpha, beta) over the 15 places): r_i = (alpha + y_i) / (beta + E_i). A place with little
                          exposure (Danville, Saratoga) is pulled toward the pool; one with much (Houston) keeps its own.
          prior           place-level random effects on the log scale: mu_t = sum_i k_ti ln(1000 r_i) / sum_i k_ti and
                          sigma_t^2 = sum_i k_ti (ln(1000 r_i) - mu_t)^2 / sum_i k_ti (similarity weights only, no exposure
                          weight; the target place is never in its own prior). Logs keep a small place with an extreme rate
                          (Danville, Saratoga: little shrinkage at alpha 0.33) from dominating an arithmetic mean, and
                          large exposure no longer buys weight.
          kernel          heavy-tailed (Cauchy) k = 1 / (1 + d^2 / h^2) in place of E-102's Gaussian, so a place far from
                          every evidence place (most PA and NH counties are less dense than all 15) borrows broadly
                          instead of from the single nearest place: the evidence cannot tell which of them is most
                          similar out there. Nearby places still weigh most.
          features, weights, scales: as E-102 (log home value / U.S. median, log density of the tract holding the
                          median home; 0.5 / 0.5; the features' SDs across the 15 places); bandwidth h = 0.5 SD (see BANDWIDTH).
          draws           exp(mu_t + sigma_t z), z shared by every county in a draw (as E-099/E-102). A place with its
                          own counts: the lognormal prior is moment-matched to a Gamma(a, b), updated to Gamma(a + y, b + E)
                          and matched back to a lognormal (as E-099).
Output: validation/split_rate_evidence.json (read by the lever) and validation/experiments/e103/evidence.json.
Usage:  uv run --frozen python -m pipeline.e103_evidence --out validation/experiments/e103/evidence.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from pipeline.e099_pool import fit
from pipeline.e102_evidence import lognormal

ROOT = Path(__file__).resolve().parent.parent
KERNEL = "cauchy"
# Half a feature SD: with the Cauchy kernel a place 1 SD away weighs 0.2 of an identical one and 2 SD away 0.06, so
# similar markets dominate near the evidence; far from it the 1/d^2 tail spreads weight over several places. (At E-102's
# h = 1 the Cauchy weights were nearly flat across the 15 places: similarity would barely matter.)
BANDWIDTH = 0.5


def shrunk_rates(places: list[dict]) -> tuple[dict, dict]:
    g = fit(places)
    return {p["name"]: (g["alpha"] + p["y"]) / (g["beta"] + p["E"]) for p in places}, g


def kernel_weight(d2: float, h: float) -> float:
    return 1.0 / (1.0 + d2 / h ** 2)


def prior(target: dict, places: list[dict], rates: dict, settings: dict, exclude: str | None = None) -> dict:
    ws = {}
    for p in places:
        if p["name"] == exclude:
            continue
        d2 = sum(w * ((target[k] - p[k]) / settings["scales"][k]) ** 2 for k, w in settings["weights"].items())
        ws[p["name"]] = kernel_weight(d2, settings["bandwidth"])
    den = sum(ws.values())
    mu = sum(w * math.log(1000 * rates[n]) for n, w in ws.items()) / den
    var = sum(w * (math.log(1000 * rates[n]) - mu) ** 2 for n, w in ws.items()) / den
    sigma = math.sqrt(var)
    mean = math.exp(mu + var / 2)
    return {"mean_per_1000": mean, "median_per_1000": math.exp(mu), "lognormal": {"mu_ln_per_1000": mu, "sigma_ln": sigma},
            "weight_shares": {n: w / den for n, w in ws.items()}}


def gamma_from_lognormal(mu: float, sigma: float) -> tuple[float, float]:
    """Gamma(a, b) per lot-year with the lognormal's mean and variance (rates per 1,000 converted)."""
    mean = math.exp(mu + sigma ** 2 / 2) / 1000
    var = (math.exp(sigma ** 2) - 1) * mean ** 2
    return mean ** 2 / var, mean / var


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    e102 = json.loads((ROOT / "validation/experiments/e102/evidence.json").read_text())
    settings = {k: e102["settings"][k] for k in ("features", "weights", "scales", "bandwidth")}
    settings["kernel"] = KERNEL
    settings["bandwidth"] = BANDWIDTH
    places = [{k: v for k, v in p.items() if k not in ("prior_excluding_self", "posterior", "shrinkage_weight")} for p in e102["places"]]
    rates, g = shrunk_rates(places)
    settings["pool_alpha"] = g["alpha"]
    settings["pool_beta"] = g["beta"]
    for p in places:
        p["shrunk_rate_per_lot_year"] = rates[p["name"]]
    for p in places:
        pr = prior(p, places, rates, settings, exclude=p["name"])
        p["prior_excluding_self"] = pr
        a0, b0 = gamma_from_lognormal(pr["lognormal"]["mu_ln_per_1000"], pr["lognormal"]["sigma_ln"])
        pa, pb = a0 + p["y"], b0 + p["E"]
        p["shrinkage_weight"] = p["E"] / (b0 + p["E"])
        p["posterior"] = {"mean_per_1000": pa / pb * 1000, "lognormal": lognormal(pa, pb)}
    out = {"experiment": "E-103", "decision": "D-140", "units": "splits per 1,000 eligible lot-years at maturity, before demand absorption",
           "settings": settings, "rate_basis": "per-place shrunk rates (alpha + y) / (beta + E) under E-099's full-pool Gamma; similarity weights only",
           "land_prices": "not used (FHFA terms not stated; question for Paul)", "places": places}
    txt = json.dumps(out, indent=1) + "\n"
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(txt)
    (ROOT / "validation" / "split_rate_evidence.json").write_text(txt)
    print(json.dumps({"alpha": g["alpha"], "beta": g["beta"], "shrunk_per_1000": {p["name"]: round(rates[p["name"]] * 1000, 3) for p in places}}, indent=1))


if __name__ == "__main__":
    main()
