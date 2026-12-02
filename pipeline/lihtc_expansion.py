"""Federal LIHTC expansion line (current law from 2026) and its check against HUD's LIHTC database (E-116, D-149).

What:   Two outputs:
          validation/lihtc_expansion.json        what a run reads: per state, the added 9% credits a year from 2026,
                                                 the credits per home that convert them to homes (with a spread), the
                                                 allocation-to-placed-in-service lags, the recent bond-financed (4%)
                                                 homes a year and the judgment uptake of the 25% bond test, and each
                                                 county's share of the state's LIHTC homes;
          validation/lihtc_expansion_check.json  the check of the credits-to-homes conversion against the 2018-2021
                                                 12.5% increase, with the pre-registered pass rule (E-116).
Why:    Pub. L. 119-21 sec. 70422 (statute register US-PL119-21-2025) raises every state's 9% credit ceiling by 12%
        from 2026, permanently, and lowers the bond test for 4% credits from 50% to 25% of basis for bonds issued after
        2025. It is current law, but the permit baseline is fit on years with the earlier amounts. The run shows the
        added homes on their own labelled line, never in permit counts or the baseline number.
Method: Ceiling (26 U.S.C. 42(h)(3)(C)(ii); register US-IRC42-H3-2024): state s, year y = max(pc_y × pop_s, min_y),
        pop_s = Census July 1 estimate of year y-1 (Vintage 2019 for 2010-2018; Vintage 2025 for 2025); pc, min from
        the IRS revenue procedures (registers US-RP-LIHTC-2011-2019, US-RP2025-32), × 1.125 for 2018 (42(h)(3)(I));
        the 2019 amounts already include it. 50 states and DC. Only component (ii) (no carryovers, returns or pool).
        HUD records (one per project): 9% = CREDIT 2 (70% present value) and BOND not 1 (no tax-exempt bond);
        bond-financed 4% = BOND 1; new construction = TYPE 1; homes = N_UNITS (else LI_UNITS); years 1987-2030 valid.
        homes3(y) = new-construction 9% homes allocated in y and placed in service within 0-3 years. AMENDMENT (E-116,
        before any comparison): the reachable extract is complete only through placed-in-service 2019, so the line is
        fit on allocation years 2011-2016, lags come from allocation years 2009-2013, bond homes from placed-in-service
        2015-2019 and county shares from 2007-2019; the check below is not evaluable unless 2019 + 3 is covered.
        c(y) = national ceiling(y) ÷ homes3(y): ceiling credits per new home.
        Check (2018 increase; fit before it): OLS ln c(y) = a + g (y - 2015), y = 2012-2017; estimate 2018 and 2019
        by Monte Carlo (20,000 draws, seed 116: (a, g) bivariate normal from the OLS covariance, plus a residual
        Normal(0, s) per year); homes_est = Σ_y ceiling(y) ÷ c_d(y); without the increase the same with ceiling ÷ 1.125.
        PASS only if observed homes3(2018) + homes3(2019) is within the with-increase P10-P90 AND closer in log to the
        with-increase median than to the without-increase median. Not evaluable if any year 2012-2019 has fewer than
        100 qualifying projects.
        Line (fit on the complete allocation years): ln c at the last fit year from the same OLS; all-lag
        credits per home = c × f3, f3 = the share of homes placed within 0-3 years (lags 0-6 observed); carried to
        2025 by the BLS multifamily residential-inputs PPI ratio 2025 / last fit year
        (data/processed/ppi_residential_inputs_annual.parquet); state level ln r_s = w_s ln R_s, R_s = the state's
        pooled fit-years ceiling per homes3 ÷ the national one, w_s = n_s ÷ (n_s + 20), n_s its qualifying projects
        (partial pooling, D-136); spread sd = sqrt(se(ln c)² + s² + 0.10² + sd_s²), 0.10 a judgment term for labour
        and land costs the materials index leaves out, sd_s = w_s × the year-to-year SD of ln R_s,y ÷ sqrt(years);
        growth after 2025 = g with its standard error. Lags (homes-weighted, lag 6 = 6 or more): 9% new construction and 4% new construction. Added credits a year = (0.12 ÷ 1.12) × the state's 2026
        amount ($3.416 per person, $3,953,600 minimum, Vintage 2025 population), held at the 2026 amount. 4% component:
        the state's bond-financed new-construction homes placed in service a year (mean over the bond window), × u, u ~
        triangular(0, 0.15, 0.5) (judgment: no published estimate the repo may use). Counties: each county's share of
        the state's LIHTC new-construction homes (TYPE 1 or 3) placed in service in the county window (2010 county codes).
Sources (US government works, public domain):
        HUD LIHTC database, HUD eGIS map service "Low_Income_Housing_Tax_Credit_Properties"
          https://services.arcgis.com/VTyQ9soqVukalItT/arcgis/rest/services/LIHTC/FeatureServer/0 (selected fields only:
          no contact, company or address fields are requested)
        Census state population totals: https://www2.census.gov/programs-surveys/popest/datasets/2010-2019/national/totals/nst-est2019-alldata.csv,
          https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/state/totals/NST-EST2025-ALLDATA.csv
        IRS revenue procedures (amounts, docs/STATUTE-REGISTER.md).
Usage:  uv run python -m pipeline.lihtc_expansion [--hud PATH --nst2019 PATH --nst2025 PATH --ppi PATH] [--check-only]
        (without the paths HUD and Census files are downloaded to outputs/hud_lihtc/, git-ignored)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import random
import statistics
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/lihtc_expansion.json"
CHECK = ROOT / "validation/lihtc_expansion_check.json"
CACHE = ROOT / "outputs/hud_lihtc"
LAYER = "https://services.arcgis.com/VTyQ9soqVukalItT/arcgis/rest/services/LIHTC/FeatureServer/0"
FIELDS = ["HUD_ID", "PROJ_ST", "STATE2KX", "CNTY2KX", "ALLOCAMT", "N_UNITS", "LI_UNITS", "YR_PIS", "YR_ALLOC", "BOND", "CREDIT", "TYPE"]
NST2019 = "https://www2.census.gov/programs-surveys/popest/datasets/2010-2019/national/totals/nst-est2019-alldata.csv"
NST2025 = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/state/totals/NST-EST2025-ALLDATA.csv"
PPI = ROOT / "data/processed/ppi_residential_inputs_annual.parquet"

# 42(h)(3)(C)(ii) amounts by calendar year (per person, minimum), from the IRS revenue procedures in the statute
# register; 2018 × 1.125 by 42(h)(3)(I) (Rev. Proc. 2017-58 predates the 2018 law); 2019 already includes it.
AMOUNTS = {2011: (2.15, 2_465_000), 2012: (2.20, 2_525_000), 2013: (2.25, 2_590_000), 2014: (2.30, 2_635_000), 2015: (2.30, 2_680_000),
           2016: (2.35, 2_690_000), 2017: (2.35, 2_710_000), 2018: (2.40 * 1.125, 2_765_000 * 1.125),
           2019: (2.75625, 3_166_875)}
AMOUNT_2026 = (3.416, 3_953_600)  # Rev. Proc. 2025-32 sec. 4.08: indexed amounts × 1.12 (Pub. L. 119-21 sec. 70422(a))
ADDED_SHARE = 0.12 / 1.12  # the added part of each 2026 amount
FIT_CHECK, CHECK_YEARS = list(range(2012, 2018)), [2018, 2019]
# E-116 amendment (registered before any comparison was computed): the reachable HUD extract (eGIS layer, last edited
# 2024-12-09) is complete through placed-in-service 2019 (2020 partial: 593 projects against 905-1,274 a year in
# 2013-2019; 2021-2022 a handful), not 2022 as first assumed. So every window ends at placed-in-service 2019:
COMPLETE_PIS = 2019
FIT_LINE = list(range(2011, 2017))  # allocation years complete to lag 3 (2016 + 3 = 2019)
LAG_YEARS = list(range(2009, 2014))  # lags 0-6 observable (2013 + 6 = 2019)
MAX_LAG3 = 3
BOND_PIS = list(range(2015, 2020))
COUNTY_PIS = list(range(2007, 2020))
DIAG_FIT, DIAG_YEAR, DIAG_LAG = list(range(2011, 2018)), 2018, 1  # reported, not gating: lag 0-1, complete for 2018
POOL_K = 20  # partial-pooling constant (projects), D-136
SD_COST = 0.10  # judgment: labour and land costs outside the materials PPI, last fit year to 2025
BOND_UPTAKE = {"min": 0.0, "mode": 0.15, "max": 0.5, "basis": "judgment"}
MIN_PROJECTS = 100
DRAWS, SEED = 20_000, 116

POSTAL = {"AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10", "DC": "11", "FL": "12",
          "GA": "13", "HI": "15", "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21", "LA": "22", "ME": "23",
          "MD": "24", "MA": "25", "MI": "26", "MN": "27", "MS": "28", "MO": "29", "MT": "30", "NE": "31", "NV": "32", "NH": "33",
          "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39", "OK": "40", "OR": "41", "PA": "42", "RI": "44",
          "SC": "45", "SD": "46", "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53", "WV": "54", "WI": "55",
          "WY": "56"}
STATES = sorted(POSTAL.values())


# --------------------------------------------------------------------------- inputs

def _int(v) -> int | None:
    try:
        x = int(float(v))
    except (TypeError, ValueError):
        return None
    return x


def _float(v) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    return x if math.isfinite(x) else 0.0


def clean(rec: dict) -> dict | None:
    """One HUD project record -> the fields used, or None outside the 50 states and DC."""
    st = POSTAL.get(str(rec.get("PROJ_ST") or "").strip().upper())
    if st is None:
        return None
    yr = lambda k: (lambda x: x if x is not None and 1987 <= x <= 2030 else None)(_int(rec.get(k)))  # noqa: E731
    n, li = _int(rec.get("N_UNITS")) or 0, _int(rec.get("LI_UNITS")) or 0
    cty = _int(rec.get("CNTY2KX"))
    st2k = _int(rec.get("STATE2KX"))
    return {"state": st, "county": f"{st2k:02d}{cty:03d}" if st2k is not None and cty is not None and f"{st2k:02d}" == st else None,
            "homes": n if n > 0 else max(li, 0), "alloc": yr("YR_ALLOC"), "pis": yr("YR_PIS"),
            "allocamt": max(_float(rec.get("ALLOCAMT")), 0.0),
            "nine": _int(rec.get("CREDIT")) == 2 and _int(rec.get("BOND")) != 1, "bond": _int(rec.get("BOND")) == 1,
            "new": _int(rec.get("TYPE")) == 1, "new_any": _int(rec.get("TYPE")) in (1, 3)}


def parse_nst(raw: bytes, years: list[int]) -> dict[str, dict[int, int]]:
    """Census NST-EST alldata CSV -> {state FIPS: {year: July 1 population}} for the 50 states and DC."""
    rows = csv.DictReader(io.StringIO(raw.decode("latin-1")))
    out = {}
    for r in rows:
        if r.get("SUMLEV") != "040":
            continue
        st = f"{int(r['STATE']):02d}"
        if st in STATES:
            out[st] = {y: int(r[f"POPESTIMATE{y}"]) for y in years}
    missing = sorted(set(STATES) - set(out))
    if missing:
        raise ValueError(f"NST file has no row for states {missing}")
    return out


def ceiling(year: int, pop: int) -> float:
    pc, mn = AMOUNTS[year]
    return max(pc * pop, mn)


# --------------------------------------------------------------------------- statistics

def ols(xs: list[float], ys: list[float]) -> dict:
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    g = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - g * mx
    res = [y - a - g * x for x, y in zip(xs, ys)]
    s2 = sum(r * r for r in res) / (n - 2)
    var_g = s2 / sxx
    var_a = s2 * (1 / n + mx * mx / sxx)
    cov = -mx * s2 / sxx
    return {"a": a, "g": g, "s": math.sqrt(s2), "var_a": var_a, "var_g": var_g, "cov_ag": cov, "n": n}


def pred_sd(fit: dict, x: float) -> float:
    """Standard error of the fitted mean a + g x."""
    return math.sqrt(max(fit["var_a"] + x * x * fit["var_g"] + 2 * x * fit["cov_ag"], 0.0))


def quantiles(xs: list[float]) -> dict:
    s = sorted(xs)
    q = lambda p: s[min(len(s) - 1, max(0, round(p * (len(s) - 1))))]  # noqa: E731
    return {"p10": q(0.10), "p50": q(0.50), "p90": q(0.90)}


def simulate(fit: dict, ceilings: dict[int, float], t0: int = 2015, draws: int = DRAWS, seed: int = SEED, divisor: float = 1.0) -> list[float]:
    """Homes estimated for the years in `ceilings`: Σ_y ceiling_y ÷ divisor ÷ exp(a_d + g_d (y - t0) + e_dy)."""
    rng = random.Random(seed)
    la = math.sqrt(fit["var_a"])
    rho_term = fit["cov_ag"] / la if la > 0 else 0.0
    lg = math.sqrt(max(fit["var_g"] - rho_term ** 2, 0.0))
    out = []
    for _ in range(draws):
        z1, z2 = rng.gauss(0, 1), rng.gauss(0, 1)
        a, g = fit["a"] + la * z1, fit["g"] + rho_term * z1 + lg * z2
        out.append(sum(c / divisor / math.exp(a + g * (y - t0) + rng.gauss(0, fit["s"])) for y, c in ceilings.items()))
    return out


# --------------------------------------------------------------------------- computations

def series(recs: list[dict], pops: dict[str, dict[int, int]], years: list[int], state: str | None = None, max_lag: int = MAX_LAG3) -> dict[int, dict]:
    """Per allocation year: ceiling (national or one state's), homes placed within 0..max_lag years (homes3 by default),
    projects, and allocated credits (reported)."""
    out = {}
    for y in years:
        sel = [r for r in recs if r["nine"] and r["new"] and r["alloc"] == y and r["pis"] is not None and 0 <= r["pis"] - y <= max_lag
               and (state is None or r["state"] == state)]
        ceil = sum(ceiling(y, pops[s][y - 1]) for s in ([state] if state else STATES))
        out[y] = {"ceiling": ceil, "homes3": sum(r["homes"] for r in sel), "projects": len(sel),
                  "allocamt_reported": sum(r["allocamt"] for r in sel), "homes_with_allocamt": sum(r["homes"] for r in sel if r["allocamt"] > 0)}
    return out


def lags(recs: list[dict], kind: str) -> list[float]:
    w = [0.0] * 7
    for r in recs:
        if not (r[kind] and r["new"] and r["alloc"] in LAG_YEARS and r["pis"] is not None):
            continue
        k = r["pis"] - r["alloc"]
        w[min(max(k, 0), 6)] += r["homes"]  # an allocation year after the placed-in-service year counts as lag 0 (inflates lag 0; D-149)
    t = sum(w)
    if t <= 0:
        raise ValueError(f"no {kind} new-construction homes to estimate lags")
    return [x / t for x in w]


def run_check(recs: list[dict], pops: dict[str, dict[int, int]], complete_pis: int = COMPLETE_PIS) -> dict:
    nat = series(recs, pops, FIT_CHECK + CHECK_YEARS)
    complete = max(CHECK_YEARS) + MAX_LAG3 <= complete_pis
    evaluable = complete and all(nat[y]["projects"] >= MIN_PROJECTS for y in FIT_CHECK + CHECK_YEARS)
    fit = ols([y - 2015 for y in FIT_CHECK], [math.log(nat[y]["ceiling"] / nat[y]["homes3"]) for y in FIT_CHECK]) if evaluable else None
    obs = sum(nat[y]["homes3"] for y in CHECK_YEARS)
    out = {"years_fit": FIT_CHECK, "years_check": CHECK_YEARS, "evaluable": evaluable, "min_projects_rule": MIN_PROJECTS, "complete_placed_in_service_through": complete_pis,
           "national_by_allocation_year": {str(y): {k: round(v, 1) if isinstance(v, float) else v for k, v in nat[y].items()} | {
               "ceiling_per_home3": round(nat[y]["ceiling"] / nat[y]["homes3"], 1) if nat[y]["homes3"] else None,
               "reported_allocamt_per_home": round(nat[y]["allocamt_reported"] / nat[y]["homes_with_allocamt"], 1) if nat[y]["homes_with_allocamt"] else None}
               for y in nat}, "observed_homes3_2018_2019": obs}
    if not evaluable:
        out.update(result="not evaluable", reason=(f"the HUD extract is complete only through placed-in-service {complete_pis}, so allocation years "
                   f"{CHECK_YEARS[0]}-{CHECK_YEARS[-1]} are not complete to lag {MAX_LAG3} (E-116 amendment)") if not complete
                   else f"a year in 2012-2019 has fewer than {MIN_PROJECTS} qualifying projects")
        out["diagnostic_lag_0_1_reported_not_gating"] = diagnostic(recs, pops, complete_pis)
        return out
    ceil = {y: nat[y]["ceiling"] for y in CHECK_YEARS}
    w, wo = quantiles(simulate(fit, ceil)), quantiles(simulate(fit, ceil, divisor=1.125))
    inside = w["p10"] <= obs <= w["p90"]
    closer = abs(math.log(obs / w["p50"])) < abs(math.log(obs / wo["p50"]))
    out.update(fit={k: (round(v, 6) if isinstance(v, float) else v) for k, v in fit.items()},
               estimated_with_increase=w, estimated_without_increase=wo,
               observed_over_estimated_p50=round(obs / w["p50"], 4), observed_over_no_increase_p50=round(obs / wo["p50"], 4),
               inside_p10_p90=inside, closer_to_with_increase=closer, result="PASS" if inside and closer else "FAIL",
               rule="PASS only if observed homes3(2018) + homes3(2019) is within the with-increase P10-P90 AND closer in log to the with-increase median than to the without-increase median (E-116)")
    # Reported, not gating: Pennsylvania and New Hampshire, observed vs a state version of the same estimate.
    out["states_reported"] = {}
    for st in ("42", "33"):
        ss = series(recs, pops, FIT_CHECK + CHECK_YEARS, st)
        fit_ok = all(ss[y]["homes3"] > 0 for y in FIT_CHECK)
        row = {"by_allocation_year": {str(y): {"ceiling": round(ss[y]["ceiling"]), "homes3": ss[y]["homes3"], "projects": ss[y]["projects"]} for y in ss},
               "observed_homes3_2018_2019": sum(ss[y]["homes3"] for y in CHECK_YEARS)}
        if fit_ok:
            sf = ols([y - 2015 for y in FIT_CHECK], [math.log(ss[y]["ceiling"] / ss[y]["homes3"]) for y in FIT_CHECK])
            row["estimated_with_increase"] = quantiles(simulate(sf, {y: ss[y]["ceiling"] for y in CHECK_YEARS}, draws=5000))
            row["estimated_without_increase"] = quantiles(simulate(sf, {y: ss[y]["ceiling"] for y in CHECK_YEARS}, draws=5000, divisor=1.125))
        out["states_reported"][st] = row
    return out


def diagnostic(recs: list[dict], pops: dict[str, dict[int, int]], complete_pis: int) -> dict:
    """Reported, not gating (E-116 amendment): the same comparison for homes placed within 0-1 years, fit on allocation
    years 2011-2017 and compared on 2018 (complete when placed-in-service 2019 is). Low power: one year, short lags."""
    if DIAG_YEAR + DIAG_LAG > complete_pis:
        return {"status": "not run: data incomplete"}
    nat = series(recs, pops, DIAG_FIT + [DIAG_YEAR], max_lag=DIAG_LAG)
    if any(nat[y]["homes3"] <= 0 for y in DIAG_FIT + [DIAG_YEAR]):
        return {"status": "not run: a year has no homes"}
    fit = ols([y - 2015 for y in DIAG_FIT], [math.log(nat[y]["ceiling"] / nat[y]["homes3"]) for y in DIAG_FIT])
    obs = nat[DIAG_YEAR]["homes3"]
    ceil = {DIAG_YEAR: nat[DIAG_YEAR]["ceiling"]}
    w, wo = quantiles(simulate(fit, ceil)), quantiles(simulate(fit, ceil, divisor=1.125))
    return {"years_fit": DIAG_FIT, "year_check": DIAG_YEAR, "max_lag": DIAG_LAG,
            "by_allocation_year": {str(y): {"ceiling": round(nat[y]["ceiling"]), "homes_lag_0_1": nat[y]["homes3"], "projects": nat[y]["projects"]} for y in nat},
            "fit": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in fit.items()}, "observed": obs,
            "estimated_with_increase": w, "estimated_without_increase": wo,
            "inside_p10_p90": w["p10"] <= obs <= w["p90"], "closer_to_with_increase": abs(math.log(obs / w["p50"])) < abs(math.log(obs / wo["p50"]))}


def build_line(recs: list[dict], pops: dict[str, dict[int, int]], pop2025: dict[str, int], ppi_ratio: float) -> dict:
    nat = series(recs, pops, FIT_LINE)
    fit = ols([y - 2015 for y in FIT_LINE], [math.log(nat[y]["ceiling"] / nat[y]["homes3"]) for y in FIT_LINE])
    t_last = FIT_LINE[-1] - 2015
    ln_c_last, se_last = fit["a"] + fit["g"] * t_last, pred_sd(fit, t_last)  # at the last fit year (2016 after the amendment)
    lag9, lag4 = lags(recs, "nine"), lags(recs, "bond")
    f3 = sum(lag9[: MAX_LAG3 + 1])
    nat_c = sum(nat[y]["ceiling"] for y in FIT_LINE) / sum(nat[y]["homes3"] for y in FIT_LINE)
    states = {}
    for st in STATES:
        ss = series(recs, pops, FIT_LINE, st)
        h, n = sum(ss[y]["homes3"] for y in FIT_LINE), sum(ss[y]["projects"] for y in FIT_LINE)
        w = n / (n + POOL_K)
        if h > 0:
            ln_r = w * math.log(sum(ss[y]["ceiling"] for y in FIT_LINE) / h / nat_c)
            yr = [math.log(ss[y]["ceiling"] / ss[y]["homes3"] / (nat[y]["ceiling"] / nat[y]["homes3"])) for y in FIT_LINE if ss[y]["homes3"] > 0]
            sd_s = w * (statistics.stdev(yr) if len(yr) > 1 else 0.0) / math.sqrt(len(yr))
        else:
            ln_r, sd_s, w = 0.0, 0.0, 0.0
        ln_c = ln_c_last + math.log(f3) + math.log(ppi_ratio) + ln_r
        sd = math.sqrt(se_last ** 2 + fit["s"] ** 2 + SD_COST ** 2 + sd_s ** 2)
        added = ADDED_SHARE * max(AMOUNT_2026[0] * pop2025[st], AMOUNT_2026[1])
        bond = [r for r in recs if r["bond"] and r["new"] and r["state"] == st and r["pis"] in BOND_PIS]
        cnt: dict[str, float] = {}
        for r in recs:
            if r["state"] == st and r["new_any"] and r["pis"] in COUNTY_PIS and r["county"]:
                cnt[r["county"]] = cnt.get(r["county"], 0.0) + r["homes"]
        tot = sum(cnt.values())
        states[st] = {"population_2025": pop2025[st], "added_credits_per_year": round(added, 2),
                      "ln_credits_per_home_2025": round(ln_c, 6), "credits_per_home_2025_central": round(math.exp(ln_c), 1),
                      "ln_credits_per_home_sd": round(sd, 6), "growth": round(fit["g"], 6), "growth_sd": round(math.sqrt(fit["var_g"]), 6),
                      "lag9": [round(x, 6) for x in lag9], "lag4": [round(x, 6) for x in lag4],
                      "bond_homes_per_year": round(sum(r["homes"] for r in bond) / len(BOND_PIS), 2), "bond_uptake": BOND_UPTAKE,
                      "pooling": {"projects_fit_years": n, "weight": round(w, 4), "ln_relative_level": round(ln_r, 6), "sd_relative_level": round(sd_s, 6)},
                      "allocated_homes_per_year_central_2026": round(added / math.exp(ln_c + fit["g"] * 1), 1),
                      "county_share": {k: round(v / tot, 6) for k, v in sorted(cnt.items())} if tot > 0 else {}}
    # Normalise lags to sum exactly 1 after rounding (the model checks it).
    for s in states.values():
        for k in ("lag9", "lag4"):
            s[k][0] = round(1 - sum(s[k][1:]), 6)
    return {"fit": {k: (round(v, 6) if isinstance(v, float) else v) for k, v in fit.items()}, "years_fit": FIT_LINE,
            "last_fit_year": FIT_LINE[-1], "ln_c_last_fit_year": round(ln_c_last, 6), "se_ln_c_last_fit_year": round(se_last, 6), "f3": round(f3, 6),
            f"ppi_multifamily_2025_over_{FIT_LINE[-1]}": round(ppi_ratio, 6), "complete_placed_in_service_through": COMPLETE_PIS,
            "national_ceiling_per_home3_pooled": round(nat_c, 1), "states": states}


def load_ppi(path: Path, base: int = FIT_LINE[-1]) -> float:
    import polars as pl

    d = pl.read_parquet(path).filter(~pl.col("partial_year"))
    v = {int(r["year"]): float(r["ppi_res_inputs_multifamily"]) for r in d.iter_rows(named=True)}
    return v[2025] / v[base]


def fetch_hud(cache: Path) -> tuple[Path, dict]:
    """Download the selected fields of every project (2,000 a page) and combine them, sorted by HUD_ID."""
    from pipeline import http

    pages = cache / "pages"
    meta_path = cache / "layer.json"
    http.download(f"{LAYER}?f=json", meta_path)
    count_path = cache / "count.json"
    http.download(f"{LAYER}/query?where=1%3D1&returnCountOnly=true&f=json", count_path)
    n = json.loads(count_path.read_text())["count"]
    recs = []
    for off in range(0, n, 2000):
        p = pages / f"page_{off:06d}.json"
        url = (f"{LAYER}/query?where=1%3D1&outFields={','.join(FIELDS)}&returnGeometry=false&orderByFields=OBJECTID"
               f"&resultOffset={off}&resultRecordCount=2000&f=json")
        http.download(url, p)
        recs += [f["attributes"] for f in json.loads(p.read_text())["features"]]
    if len(recs) != n:
        raise RuntimeError(f"HUD layer: {len(recs)} records read, {n} expected")
    recs.sort(key=lambda r: (str(r.get("HUD_ID")), json.dumps(r, sort_keys=True)))
    out = cache / "lihtc_projects.json"
    out.write_text(json.dumps(recs, sort_keys=True))
    m = json.loads(meta_path.read_text())
    return out, {"layer": LAYER, "name": m.get("name"), "service_item_id": m.get("serviceItemId"), "copyright": m.get("copyrightText"),
                 "data_last_edit": date.fromtimestamp(m.get("editingInfo", {}).get("dataLastEditDate", 0) / 1000).isoformat() if m.get("editingInfo") else None,
                 "records": n}


def data_quality(raw: list[dict], recs: list[dict]) -> dict:
    """Coverage and coding of the extract (reported with the check, D-149): projects by placed-in-service year, the share
    of projects placed in service 2011-2019 with no credit-type, bond or construction-type code, and allocation years
    later than placed-in-service years, nationally and for PA, NH, TX and CA."""
    pis = {}
    for r in recs:
        if r["pis"] is not None and r["pis"] >= 2010:
            pis[r["pis"]] = pis.get(r["pis"], 0) + 1
    out = {"projects_by_placed_in_service_year": {str(k): v for k, v in sorted(pis.items())}, "by_state": {}}
    blank = lambda v: v is None or str(v).strip() == ""  # noqa: E731
    for st in (None, "PA", "NH", "TX", "CA"):
        sel = [x for x in raw if (st is None or x.get("PROJ_ST") == st) and (_int(x.get("YR_PIS")) or 0) in range(2011, 2020)]
        n = len(sel)
        if not n:
            continue
        neg = sum(1 for x in sel if (a := _int(x.get("YR_ALLOC"))) and a < 3000 and a > _int(x.get("YR_PIS")))
        out["by_state"][st or "US"] = {"projects_placed_2011_2019": n, **{f"share_no_{f.lower()}_code": round(sum(blank(x.get(f)) for x in sel) / n, 3) for f in ("CREDIT", "BOND", "TYPE")},
                                       "share_allocation_after_placed_in_service": round(neg / n, 3)}
    return out


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hud"), ap.add_argument("--nst2019"), ap.add_argument("--nst2025"), ap.add_argument("--ppi", default=str(PPI))
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args(argv)
    CACHE.mkdir(parents=True, exist_ok=True)
    meta = {}
    if a.hud:
        hud = Path(a.hud)
        lj = hud.parent / "layer.json"  # the layer description saved by an earlier download, if any
        if lj.exists():
            m = json.loads(lj.read_text())
            meta = {"layer": LAYER, "name": m.get("name"), "service_item_id": m.get("serviceItemId"), "copyright": m.get("copyrightText"),
                    "data_last_edit": date.fromtimestamp(m["editingInfo"]["dataLastEditDate"] / 1000).isoformat() if m.get("editingInfo") else None}
    else:
        hud, meta = fetch_hud(CACHE)
    from pipeline import http

    paths = {}
    for k, url, given in (("nst2019", NST2019, a.nst2019), ("nst2025", NST2025, a.nst2025)):
        if given:
            paths[k] = Path(given)
        else:
            paths[k] = CACHE / url.rsplit("/", 1)[1]
            http.download(url, paths[k])
    raw = json.loads(hud.read_text())
    recs = [r for r in (clean(x) for x in raw) if r]
    pops = parse_nst(paths["nst2019"].read_bytes(), list(range(2010, 2019)))
    pop2025 = {s: v[2025] for s, v in parse_nst(paths["nst2025"].read_bytes(), [2025]).items()}
    sources = {"hud_lihtc": {"url": LAYER, "sha256": sha(hud), "fields": FIELDS, **meta},
               "hud_lihtc_records_read": len(raw),
               "census_nst_2019": {"url": NST2019, "sha256": sha(paths["nst2019"])},
               "census_nst_2025": {"url": NST2025, "sha256": sha(paths["nst2025"])},
               "irs_amounts": {"register": ["US-IRC42-H3-2024", "US-RP-LIHTC-2011-2019", "US-RP2025-32", "US-PL119-21-2025"],
                               "per_year": {str(y): list(v) for y, v in AMOUNTS.items()}, "2026": list(AMOUNT_2026)}}
    chk = run_check(recs, pops)
    chk["data_quality"] = data_quality(raw, recs)
    CHECK.write_text(json.dumps({"experiment": "E-116", "retrieved": date.today().isoformat(), "sources": sources,
                                 "definitions": __doc__.split("Method:")[1].split("Sources")[0].strip(), **chk}, indent=1) + "\n")
    print(f"check: {chk.get('result')} (observed {chk['observed_homes3_2018_2019']}, estimated {chk.get('estimated_with_increase')}, without {chk.get('estimated_without_increase')})")
    if a.check_only:
        return 0
    from pipeline.withdrawn_inputs import withdrawn_tables
    ppi_withdrawn = "ppi_residential_inputs_annual" in withdrawn_tables()  # D-444: refused source, ratio 1 (assumed)
    ppi_ratio = 1.0 if ppi_withdrawn else load_ppi(Path(a.ppi))
    line = build_line(recs, pops, pop2025, ppi_ratio)
    sources["bls_ppi"] = ({"withdrawn": "D-444: the BLS API source is refused by the access gate; 2025 cost ratio 1 (assumed), validation/d444/input_withdrawals.json"} if ppi_withdrawn
                          else {"file": str(Path(a.ppi).relative_to(ROOT)) if Path(a.ppi).is_relative_to(ROOT) else a.ppi, "series": "ppi_res_inputs_multifamily", "years": [FIT_LINE[-1], 2025]})
    OUT.write_text(json.dumps({"experiment": "E-116", "decision": "D-149", "label": "federal LIHTC expansion (current law from 2026)",
                               "retrieved": date.today().isoformat(), "sources": sources,
                               "method": "Added 9% credits (0.12/1.12 of each state's 2026 per-capita or small-state amount) ÷ ceiling credits per new-construction 9% home (HUD LIHTC database, allocation years 2011-2016 (complete through placed-in-service 2019), partially pooled by state, carried to 2025 by the multifamily input-price index, grown after at the fitted rate), placed in service by the database's allocation-to-placed-in-service lags; plus a judgment-ranged 4% bond-test component (recent bond-financed new-construction homes × triangular(0, 0.15, 0.5)). Gross of crowd-out.",
                               **line}, indent=1) + "\n")
    for st in ("42", "33"):
        s = line["states"][st]
        print(f"{st}: added credits {s['added_credits_per_year']:,.0f}/yr, credits per home 2025 {s['credits_per_home_2025_central']:,.0f}, "
              f"allocated homes 2026 {s['allocated_homes_per_year_central_2026']}, bond homes/yr {s['bond_homes_per_year']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
