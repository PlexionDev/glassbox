"""E-082: log spread of single-family permit durations from D'Amico, Soltas & Wang (2026), aggregate figures only.

Source: "Where Is Housing Slow to Build, And Is It Getting Slower?", working paper, September 2026 (PDF SHA-256
0548c70e...ceb). Only national or pooled results are used: the introduction's text, Figure 3(a.i) (mean permitting
duration by submission year) and Figure A18(a) (covariate-adjusted shares of single-family permits issued within 2
weeks, 1, 2 and 4 months). No city-level table or figure is read. Figure values are read off the plots by eye
(about +/- 1-2 percentage points, +/- 0.1 month); the readings are the inputs below.

Three derivations of s, the standard deviation of log months (the model's ac_permit_months_log_sd):
  1. quantile fit: probit of the four shares regressed on log months (slope = 1/s). Shares are among ISSUED permits
     (no censoring adjustment), so the slow tail is cut off: a lower bound.
  2. median + mean: median from fit 1, mean from Figure 3 (lognormal AFT, censoring-adjusted; and PPML, completed
     projects only): s = sqrt(2 ln(mean / median)).
  3. effective spread at the clock (the quantity the lever uses): E[(T - C)+] = mean - integral_0^C S(t) dt, with S from
     the shares (piecewise linear CDF through 0 at t = 0) and the AFT mean; s solves the model's closed form
     M Phi(d1) - C Phi(d1 - s) = that excess, for clocks C of 14 days (SB 1346), 1, 1.45 (WY) and 2 months.
Also the two text pairs (mean and share approved within two months; introduction and Fact 3), which mix estimators and
years and, for 2000, have two roots.

Run: uv run --frozen python validation/experiments/e082/spread_derivation.py  (writes derivation.json next to it).
"""
import json
import math
from pathlib import Path
from statistics import NormalDist, median

N = NormalDist()
DPM = 365.25 / 12
HORIZONS = [14 / DPM, 1.0, 2.0, 4.0]
# year: (Fig A18a shares at HORIZONS, Fig 3a.i AFT mean months, Fig 3a.i PPML mean months)
READINGS = {
    2000: ([0.59, 0.795, 0.90, 0.97], 1.65, 1.40),
    2005: ([0.535, 0.725, 0.855, 0.94], 1.75, 1.30),
    2010: ([0.53, 0.735, 0.85, 0.93], 1.90, 1.45),
    2015: ([0.45, 0.64, 0.775, 0.89], 2.25, 1.65),
    2019: ([0.37, 0.575, 0.74, 0.865], 3.30, 2.20),
    2023: ([0.24, 0.42, 0.64, 0.80], 4.90, 2.45),
}
CLOCKS = [14 / DPM, 1.0, (30 + 14) / DPM, 2.0]


def excess(m, c, s):
    d1 = (math.log(m / c) + s * s / 2) / s
    return m * N.cdf(d1) - c * N.cdf(d1 - s)


def solve_s(m, c, target):
    lo, hi = 1e-3, 6.0
    if not (excess(m, c, lo) <= target <= excess(m, c, hi)):
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if excess(m, c, mid) < target else (lo, mid)
    return (lo + hi) / 2


def area_below(c, shares):
    pts = [(0.0, 0.0)] + list(zip(HORIZONS, shares))
    tot = 0.0
    for (t0, f0), (t1, f1) in zip(pts, pts[1:]):
        if t0 >= c:
            break
        b = min(c, t1)
        fb = f0 + (f1 - f0) * (b - t0) / (t1 - t0)
        tot += (b - t0) * (1 - (f0 + fb) / 2)
    return tot


def fit(shares):
    z = [N.inv_cdf(f) for f in shares]
    x = [math.log(t) for t in HORIZONS]
    mx, mz = sum(x) / len(x), sum(z) / len(z)
    slope = sum((a - mx) * (b - mz) for a, b in zip(x, z)) / sum((a - mx) ** 2 for a in x)
    return 1 / slope, math.exp(mx - mz / slope)


def pair(mean, c, p):
    z = N.inv_cdf(p)
    disc = z * z - 2 * math.log(c / mean)
    return [r for r in (z - math.sqrt(disc), z + math.sqrt(disc)) if r > 0] if disc >= 0 else []


def derive(readings):
    rows = []
    for y, (sh, aft, ppml) in readings.items():
        s_q, med = fit(sh)
        rows.append({
            "year": y, "quantile_fit_s": s_q, "median_months": med,
            "median_and_aft_mean_s": math.sqrt(2 * math.log(aft / med)),
            "median_and_ppml_mean_s": math.sqrt(2 * math.log(ppml / med)),
            "effective_s_at_clock": {f"{c:.2f}": solve_s(aft, c, aft - area_below(c, sh)) for c in CLOCKS},
        })
    return rows


def rounded(v):
    if isinstance(v, float):
        return round(v, 3)
    if isinstance(v, dict):
        return {k: rounded(x) for k, x in v.items()}
    if isinstance(v, list):
        return [rounded(x) for x in v]
    return v


def main():
    rows = derive(READINGS)
    eff = sorted(v for r in rows for v in r["effective_s_at_clock"].values() if v is not None)
    # Reading error: all shares shifted together by +/- 2 points (capped inside (0, 1)) and all means by +/- 0.1 month
    # (a joint shift, not independent errors per reading).
    shifted = []
    for ds in (-0.02, 0.02):
        for dm in (-0.1, 0.1):
            alt = {y: ([min(0.995, max(0.005, f + ds)) for f in sh], aft + dm, ppml + dm) for y, (sh, aft, ppml) in READINGS.items()}
            shifted += [v for r in derive(alt) for v in r["effective_s_at_clock"].values() if v is not None]
    out = {
        "experiment": "E-082",
        "source": "D'Amico, Soltas & Wang (2026), Figure 3(a.i), Figure A18(a), introduction and Fact 3 text; aggregate results only",
        "readings": {str(y): {"shares_within_2wk_1mo_2mo_4mo": sh, "aft_mean_months": a, "ppml_mean_months": p} for y, (sh, a, p) in READINGS.items()},
        "by_year": rows,
        "summary": {
            "quantile_fit_s_range": [min(r["quantile_fit_s"] for r in rows), max(r["quantile_fit_s"] for r in rows)],
            "median_and_aft_mean_s_range": [min(r["median_and_aft_mean_s"] for r in rows), max(r["median_and_aft_mean_s"] for r in rows)],
            "effective_s_at_clock_range": [eff[0], eff[-1]],
            "effective_s_at_clock_median": median(eff),
            "effective_s_reading_error_range": [min(shifted), max(shifted)],
            "text_pair_2000_mean_1.6_share_0.88_roots": pair(1.6, 2, 0.88),
            "text_pair_2023_mean_4.9_2025_share_0.70_roots": pair(4.9, 2, 0.70),
        },
    }
    path = Path(__file__).with_name("derivation.json")
    path.write_text(json.dumps(rounded(out), indent=1) + "\n")
    print(json.dumps(out["summary"], indent=1))


if __name__ == "__main__":
    main()
