"""E-107 (D-147): pooled effect estimation with placebo separation — reforms of one type stacked, longer post windows,
national county donor pools. A validation analysis: no model input or output changes.

What:   Six scored tuning retrocasts, each re-posed on the national BPS county table (sealed county-years dropped at
        load, D-087) so that every case has a large donor pool and the longest post window its outcome years allow:
          ADU pool          ca_adu_2017 (California's counties, 1-unit permits), nh_adu_2017 (New Hampshire's counties);
          missing middle    mpls_2040_2019 (Hennepin County), portland_rip_2020 (Multnomah County),
                            austin_home_2023 (Travis County), all units in 2–4 unit buildings;
          lot size          houston_lot_size_2013 (Harris County, 1-unit permits) — a pool of one;
          all six           reported, not part of the rule.
        Estimator per treated county: synthetic control on the index scale (each series ÷ its own fit-period mean),
        donors preselected as the M_DONORS nearest by RMS distance of the index path over the fit years, then
        Frank–Wolfe on the simplex (pipeline.effect_estimation.simplex_fit). A case's gap in year t is the level-
        weighted mean of its treated counties' gaps (= the proportional gap of the case total); its effect is the mean
        gap over the post years (share of the pre-period level); a pool's effect is the equal-weight mean of its cases'.
        Stacked difference-in-differences on log(1 + y) (treated counties against every donor, base = the last three
        fit years) gives the event study for the D-084 pre-trend check.
        Placebo inference by permutation across placebo units and placebo dates: elements are (unit, date) pairs —
        every placebo unit at the real date, every placebo unit and the treated unit at each fake date — each run
        exactly as the real case (own donors without itself and its neighbours). Placebo units are of the treated
        unit's kind: single counties for city reforms, whole states (all their eligible counties) for state laws, so
        pooling never understates noise. A pool's placebo distribution draws one eligible element per case
        (B_DRAWS draws, seeded) and averages them as the real pool is averaged.
Rules (fixed in the E-107 pre-registration, before any result):
        donors      national counties with a full record over the case years and a fit-period mean >= MIN_PRE_MEAN of
                    the measure; excluded: treated counties; counties within NEIGHBOUR_KM (Albers centroid distance)
                    of any treated county; counties whose county or state had a listed reform (REFORMS) inside the
                    case's years; every county of a sealed prefix (validation/sealed_county_years.json), in every year;
                    counties without a centroid.
        event time  e = year − first post year (the first year after the transition year for California and New
                    Hampshire, the in-force year for the county cases); consistent inside each rule pool.
        windows     see CASES (main and anticipation-free variants, as in D-084); California 2024–2025 dropped at load and
                    never used (D-082: every California county in 2024–25 is in the ADU final test, and BPS 1-unit permits count
                    detached ADUs in part); New Hampshire 2025 not used (HB 577, 2025 ADU law).
        placebo units  same kind, fit-period mean inside BAND × the treated unit's (widened by BAND_WIDEN on each side
                    until at least MIN_PLACEBO_UNITS qualify).
        fake dates  F with at least FAKE_MIN_FIT fit years before it and a fake post window of min(L, FAKE_MAX_LEN)
                    years ending by the variant's last fit year (no real post-reform year is used).
        eligibility a synthetic element counts if Frank–Wolfe converged for every unit and its pre-RMSPE ≤
                    max(2 × the treated case's, 0.10) — D-084's 2× rule, floored at the D-084 (a) threshold so an
                    interpolating treated fit cannot empty the placebo set; a DiD element counts if its pre-trend RMS ≤
                    2 × the treated case's (D-084 unchanged).
        separation  (case or pool) the synthetic effect's two-sided permutation p ≤ 0.10 AND the effect outside the
                    central 90% of the eligible placebo effects, at least 9 eligible, in BOTH variants.
        D-084 gate  "estimated effect" only if, in both variants: (a) every treated fit converged and the (pooled,
                    event-time aligned) pre-RMSPE ≤ 0.10; (b) DiD post ATTs share one sign and max |pre ATT| ≤ 0.5 ×
                    min |post ATT| (pooled by event time); (c) separation, plus the DiD's permutation p ≤ 0.10 with ≥ 9
                    eligible; (d) the effect keeps its sign when each donor with case weight > 0.001 is left out of the
                    synthetic control, each donor state out of the DiD, and (pools) each case out of the pool — for a pool, the
                    pool's own effect must keep its sign (review fix: a case's own sign is not required).
        90% interval  shift inversion of the placebo distribution: [effect − q95, effect − q05].
Sealing: no Raleigh, Grand Rapids, Spokane or Montana county-year is read as treated or donor (sealed prefixes are
        excluded whole, on top of the load-time drop); no fresh case's outcome is used.
Output: validation/experiments/e107/results.json (and a compact table on stdout).
Usage:  uv run python -m pipeline.e107_pooled
"""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from pipeline.effect_estimation import EFFECT, GATE, INCONCLUSIVE, W_MIN, simplex_fit
from pipeline.retrocast import ROOT

OUT = ROOT / "validation/experiments/e107/results.json"
M_DONORS = 25
NEIGHBOUR_KM = 100.0
MIN_PRE_MEAN = 10.0
BAND = (0.2, 5.0)
BAND_WIDEN = 1.5
MIN_PLACEBO_UNITS = 19
FAKE_MIN_FIT = 8
FAKE_MAX_LEN = 3
B_DRAWS = 5000
SEED = 107
SEP_P = GATE["placebo_p_max"]
SEP_BAND = (0.05, 0.95)
PREFIT_FLOOR = GATE["sc_rmspe_pre_max"]
MIN_ELIGIBLE = GATE["placebo_min_eligible"]

# Reforms inside a case's years exclude a donor county (prefix = 2-digit state or 5-digit county; year = in force or
# first applications). Statewide ADU / middle-housing / lot laws, and city reforms by their county. Not exhaustive:
# an unlisted reform among the donors widens the placebo spread (works against separation).
REFORMS = [
    ("06", 2017, "California ADU laws (SB 1069, AB 2299); SB 9 2022"), ("33", 2017, "New Hampshire SB 146 ADUs"),
    ("41", 2018, "Oregon SB 1051 ADUs (2018), HB 2001 middle housing (2019–22)"), ("53", 2019, "Washington: Seattle ADUs 2019, HB 1337/1110 2023"),
    ("30", 2023, "Montana SB 323 / SB 528 (also sealed)"), ("23", 2023, "Maine LD 2003"), ("50", 2020, "Vermont Act 179 ADUs (2020), HOME Act (2023)"),
    ("49", 2021, "Utah HB 82 internal ADUs"), ("09", 2021, "Connecticut PA 21-29 ADUs"), ("15", 2015, "Hawaii Act 2014 ADUs / Honolulu 2015"),
    ("44", 2024, "Rhode Island ADU law"), ("08", 2024, "Colorado HB24-1152 ADUs"), ("04", 2025, "Arizona HB 2720 ADUs"),
    ("25", 2025, "Massachusetts Affordable Homes Act ADUs"),
    ("27053", 2020, "Minneapolis 2040 (treated case)"), ("27123", 2024, "Saint Paul 1–4 units"), ("41051", 2021, "Portland RIP (treated case)"),
    ("48453", 2015, "Austin ADU changes 2015; HOME 2024 (treated case)"), ("48201", 2013, "Houston lot size (treated case)"),
    ("37119", 2023, "Charlotte UDO duplex/triplex"), ("51013", 2023, "Arlington VA expanded housing options"),
    ("51510", 2023, "Alexandria Zoning for Housing"), ("12001", 2022, "Gainesville neighborhood residential (repealed 2023)"),
    ("18105", 2021, "Bloomington IN plexes and ADUs"), ("36029", 2017, "Buffalo Green Code"),
]

CASES = {
    "ca_adu_2017": {"pool": "adu", "kind": "state", "treated": "06", "measure": "units_1", "reform": 2017,
                    "variants": {"main": ((2005, 2016), (2018, 2023)), "anticipation_free": ((2005, 2015), (2018, 2023))},
                    "window_note": "2017 transition year; 2024–25 not used (D-082 ADU final test); 2020 laws (AB 68, SB 13) act inside the window, so the effect is the cumulative ADU-reform path"},
    "nh_adu_2017": {"pool": "adu", "kind": "state", "treated": "33", "measure": "units_1", "reform": 2017,
                    "variants": {"main": ((2005, 2016), (2018, 2024)), "anticipation_free": ((2005, 2015), (2018, 2024))},
                    "window_note": "SB 146 in force 2017-06-01 (2017 transition); 2025 not used (HB 577)"},
    "mpls_2040_2019": {"pool": "missing_middle", "kind": "county", "treated": "27053", "measure": "units_24", "reform": 2020,
                       "variants": {"main": ((2005, 2018), (2020, 2025)), "anticipation_free": ((2005, 2017), (2020, 2025))},
                       "window_note": "Hennepin County (Minneapolis about a third of its homes); 2019 gap (adopted 2018-12, in force 2020-01-01); the 2022–24 court injunction acts inside the window"},
    "portland_rip_2020": {"pool": "missing_middle", "kind": "county", "treated": "41051", "measure": "units_24", "reform": 2021,
                          "variants": {"main": ((2005, 2019), (2021, 2025)), "anticipation_free": ((2005, 2017), (2021, 2025))},
                          "window_note": "Multnomah County; 2020 gap (adopted 2020-08, in force 2021-08); Oregon HB 2001 acts in the same years statewide"},
    "austin_home_2023": {"pool": "missing_middle", "kind": "county", "treated": "48453", "measure": "units_24", "reform": 2024,
                         "variants": {"main": ((2005, 2023), (2024, 2025)), "anticipation_free": ((2005, 2022), (2024, 2025))},
                         "window_note": "Travis County; 2024–25 is every outcome year there is (no longer window possible); Phase 2 and the parking repeal act in the same years"},
    "houston_lot_size_2013": {"pool": "lot_size", "kind": "county", "treated": "48201", "measure": "units_1", "reform": 2014,
                              "variants": {"main": ((2000, 2011), (2014, 2025)), "anticipation_free": ((2000, 2008), (2014, 2025))},
                              "window_note": "Harris County (Houston about half its 1-unit permits); 2012–13 gap; post window 2014–2025 (was 2014–2018); Hurricane Harvey 2017 inside the window"},
}
POOLS = {"adu": ["ca_adu_2017", "nh_adu_2017"], "missing_middle": ["mpls_2040_2019", "portland_rip_2020", "austin_home_2023"],
         "lot_size": ["houston_lot_size_2013"]}
REPORTED_POOLS = {"all_six": list(CASES)}


# ---------------------------------------------------------------- data

@dataclass
class Panel:
    """County series by measure (geoid -> {year: value}) and centroids (geoid -> (x, y) km, Albers)."""
    series: dict[str, dict[str, dict[int, float]]]
    xy: dict[str, tuple[float, float]]
    sealed_prefixes: list[str] = field(default_factory=list)


def load_panel() -> Panel:
    from pipeline.sealed import read_county_permits, sealed_rules
    p = read_county_permits(columns=["geoid", "year", "units_1", "units_2", "units_34"])
    p = p.filter(~(pl.col("geoid").str.starts_with("06") & (pl.col("year") >= 2024)))  # D-082: dropped at load, never used
    s: dict[str, dict[str, dict[int, float]]] = {"units_1": {}, "units_24": {}}
    for g, y, u1, u2, u34 in p.iter_rows():
        s["units_1"].setdefault(g, {})[int(y)] = float(u1)
        s["units_24"].setdefault(g, {})[int(y)] = float(u2 + u34)
    sh = pl.read_parquet(ROOT / "data/processed/county_shapes.parquet", columns=["geoid", "cx", "cy"])
    xy = {g: (float(x), float(y)) for g, x, y in sh.iter_rows()}
    return Panel(s, xy, [r["prefix"] for r in sealed_rules()])


def case_years(cfg: dict) -> tuple[int, int]:
    return min(v[0][0] for v in cfg["variants"].values()), max(v[1][1] for v in cfg["variants"].values())


def _near(xy: dict, a: str, others, km: float) -> set[str]:
    if a not in xy:
        return set()
    ax, ay = xy[a]
    return {g for g in others if g in xy and math.hypot(xy[g][0] - ax, xy[g][1] - ay) <= km}


def donor_pool(cfg: dict, panel: Panel) -> tuple[list[str], list[str], dict]:
    """(treated counties, donor counties, exclusion counts) for one case, by the pre-registered rules."""
    lo, hi = case_years(cfg)
    yrs = range(lo, hi + 1)
    ser = panel.series[cfg["measure"]]
    fit_lo, fit_hi = cfg["variants"]["main"][0]
    pre_mean = lambda g: sum(ser[g][y] for y in range(fit_lo, fit_hi + 1)) / (fit_hi - fit_lo + 1)
    excl = {"sealed": 0, "no_centroid": 0, "incomplete_record": 0, "reform_in_window": 0, "below_min_level": 0, "neighbour": 0}
    treated, cand = [], []
    for g in sorted(ser):
        if any(g.startswith(p) for p in panel.sealed_prefixes):
            excl["sealed"] += 1
            continue
        if not all(y in ser[g] for y in yrs):
            excl["incomplete_record"] += 1
            continue
        if g.startswith(cfg["treated"]):
            if pre_mean(g) >= MIN_PRE_MEAN:
                treated.append(g)
            continue
        if g not in panel.xy:
            excl["no_centroid"] += 1
            continue
        if any(g.startswith(p) and lo <= y <= hi for p, y, _ in REFORMS):
            excl["reform_in_window"] += 1
            continue
        if pre_mean(g) < MIN_PRE_MEAN:
            excl["below_min_level"] += 1
            continue
        cand.append(g)
    near = set().union(*(_near(panel.xy, t, cand, NEIGHBOUR_KM) for t in treated)) if treated else set()
    excl["neighbour"] = len(near)
    donors = [g for g in cand if g not in near]
    if not treated:
        raise ValueError(f"no treated county passes the rules ({cfg['treated']})")
    return treated, donors, excl


# ---------------------------------------------------------------- synthetic control for one set of treated units

def _index(s: dict[int, float], fit: list[int]) -> dict[int, float] | None:
    m = sum(s[y] for y in fit) / len(fit)
    return {y: v / m for y, v in s.items()} if m > 0 else None


def fit_unit(y: dict[int, float], donors: dict[str, dict[int, float]], fit: list[int], post: list[int]) -> dict:
    """One treated county: index path, M_DONORS nearest donors, simplex weights; gap by year (fit + post)."""
    ti = _index(y, fit)
    if ti is None:
        raise ValueError("no positive fit-period mean")
    di = {k: v for k, v in ((k, _index(s, fit)) for k, s in donors.items()) if v is not None}
    dist = sorted((sum((di[k][t] - ti[t]) ** 2 for t in fit), k) for k in di)
    keys = [k for _, k in dist[:M_DONORS]]
    fw = simplex_fit([ti[t] for t in fit], [[di[k][t] for t in fit] for k in keys])
    w = dict(zip(keys, fw["weights"]))
    yrs = fit + post
    gap = {t: ti[t] - sum(w[k] * di[k][t] for k in keys) for t in yrs}
    return {"gap": gap, "level": sum(y[t] for t in fit) / len(fit), "weights": {k: v for k, v in w.items() if v > 0},
            "preselected": set(keys), "converged": fw["converged"]}


def aggregate(fits: list[dict], fit: list[int], post: list[int]) -> dict:
    """Level-weighted gap of a set of treated units: the proportional gap of their total."""
    L = sum(f["level"] for f in fits)
    gap = {t: sum(f["level"] * f["gap"][t] for f in fits) / L for t in fit + post}
    return {"gap": gap, "effect": sum(gap[t] for t in post) / len(post),
            "rmspe_pre": math.sqrt(sum(gap[t] ** 2 for t in fit) / len(fit)), "level": L,
            "converged": all(f["converged"] for f in fits)}


def synth_set(units: list[str], ser: dict, donors: list[str], panel_xy: dict, fit: list[int], post: list[int],
              drop: frozenset = frozenset(), reuse: list[dict] | None = None) -> tuple[dict, list[dict]]:
    """Synthetic control for a set of treated units; donors exclude the set, its neighbours and `drop`. With `reuse`
    (the fits without `drop`), a unit whose preselected donors hold none of `drop` keeps its fit (it cannot change)."""
    banned = set(units) | set().union(*(_near(panel_xy, u, donors, NEIGHBOUR_KM) for u in units)) | set(drop)
    pool = {g: ser[g] for g in donors if g not in banned}
    fits = [reuse[i] if reuse is not None and not (reuse[i]["preselected"] & set(drop)) else fit_unit(ser[u], pool, fit, post)
            for i, u in enumerate(units)]
    return aggregate(fits, fit, post), fits


# ---------------------------------------------------------------- difference-in-differences (log(1 + y))

class DiD:
    """Treated set vs every donor (unweighted mean log change from the base). Donor sums are precomputed so placebo
    and leave-out variants cost O(removed units)."""

    def __init__(self, ser: dict, donors: list[str], years: list[int], base: list[int], extra: list[str] = ()):
        lg = {g: {y: math.log1p(max(ser[g][y], 0.0)) for y in years} for g in set(donors) | set(extra)}
        self.years, self.base = years, base
        self.ch = {g: {y: lg[g][y] - sum(lg[g][b] for b in base) / len(base) for y in years} for g in lg}
        self.donors, self.dset = list(donors), set(donors)
        self.tot = {y: sum(self.ch[g][y] for g in donors) for y in years}

    def att(self, units: list[str], drop: set[str] = frozenset()) -> dict[int, float]:
        rm = [g for g in set(drop) | set(units) if g in self.dset]
        n = len(self.donors) - len(rm)
        ctrl = {y: (self.tot[y] - sum(self.ch[g][y] for g in rm)) / n for y in self.years}
        return {y: sum(self.ch[u][y] for u in units) / len(units) - ctrl[y] for y in self.years if y not in self.base}


def _did_stats(att: dict[int, float], fit: list[int], post: list[int], base: list[int]) -> dict:
    pre = [att[y] for y in fit if y not in base]
    return {"effect": sum(att[y] for y in post) / len(post), "pre_rms": math.sqrt(sum(v * v for v in pre) / len(pre)),
            "att": att}


# ---------------------------------------------------------------- placebo units and dates

def fake_dates(fit: tuple[int, int], L: int) -> list[tuple[list[int], list[int]]]:
    """Fake reform dates inside the variant's fit period: (fit years, fake post years), no real post year used."""
    lf = min(L, FAKE_MAX_LEN)
    out = []
    for F in range(fit[0] + FAKE_MIN_FIT, fit[1] - lf + 2):
        out.append((list(range(fit[0], F)), list(range(F, F + lf))))
    return out


def placebo_units(cfg: dict, treated: list[str], donors: list[str], ser: dict, fit: list[int]) -> tuple[list[list[str]], list[float]]:
    """Placebo units of the treated unit's kind with fit-period level inside the (widened) band. Returns the unit sets
    (one county, or a state's eligible counties) and the band used."""
    lvl = lambda gs: sum(sum(ser[g][y] for y in fit) / len(fit) for g in gs)
    t = lvl(treated)
    if cfg["kind"] == "state":
        groups: dict[str, list[str]] = {}
        for g in donors:
            groups.setdefault(g[:2], []).append(g)
        cands = [sorted(v) for _, v in sorted(groups.items())]
    else:
        cands = [[g] for g in donors]
    if not cands:
        raise ValueError("no placebo unit of the treated unit's kind among the donors")
    lo, hi = BAND
    while True:
        sets = [c for c in cands if lo * t <= lvl(c) <= hi * t]
        if len(sets) >= MIN_PLACEBO_UNITS or (lo * t <= min(map(lvl, cands)) and hi * t >= max(map(lvl, cands))):
            return sets, [round(lo, 4), round(hi, 4)]
        lo, hi = lo / BAND_WIDEN, hi * BAND_WIDEN


# ---------------------------------------------------------------- one case, one variant

def _p_two_sided(xs: list[float], v: float) -> float:
    return (1 + sum(1 for x in xs if abs(x) >= abs(v))) / (1 + len(xs))


def _q(xs: list[float], q: float) -> float:
    s = sorted(xs)
    if not s:
        return float("nan")
    i = q * (len(s) - 1)
    a, b = int(math.floor(i)), int(math.ceil(i))
    return s[a] + (s[b] - s[a]) * (i - a)


def _sep(real: float, elig: list[float]) -> dict:
    p = _p_two_sided(elig, real)
    lo, hi = _q(elig, SEP_BAND[0]), _q(elig, SEP_BAND[1])
    outside = len(elig) >= MIN_ELIGIBLE and (real < lo or real > hi)
    return {"p": round(p, 4), "p_raw": p, "band_90": [round(lo, 4), round(hi, 4)], "outside_band": outside, "n_eligible": len(elig),
            "ci_90": [round(real - hi, 4), round(real - lo, 4)],
            "separates": len(elig) >= MIN_ELIGIBLE and p <= SEP_P and outside}


def run_case_variant(case: str, cfg: dict, panel: Panel, variant: str, *, with_loo: bool = True) -> dict:
    ser = panel.series[cfg["measure"]]
    treated, donors, excl = donor_pool(cfg, panel)
    (f0, f1), (p0, p1) = cfg["variants"][variant]
    fit, post = list(range(f0, f1 + 1)), list(range(p0, p1 + 1))
    base = fit[-3:]
    real, fits = synth_set(treated, ser, donors, panel.xy, fit, post)
    years = sorted(set(fit) | set(post))
    did = DiD(ser, donors, years, base, extra=treated)
    d_real = _did_stats(did.att(treated), fit, post, base)
    punits, band = placebo_units(cfg, treated, donors, ser, fit)
    dates = [("real", fit, post)] + [(f"fake_{fp[0]}", ff, fp) for ff, fp in fake_dates((f0, f1), len(post))]
    elements, dropped = [], {"error": 0, "not_converged": 0}
    for label, ff, fp in dates:
        sets = punits + ([treated] if label != "real" else [])
        dd = DiD(ser, donors, sorted(set(ff) | set(fp)), ff[-3:], extra=treated) if label != "real" else did
        for us in sets:
            # The DiD element does not depend on the synthetic fit: it is kept even when the synthetic fit fails.
            banned = set(us) | set().union(*(_near(panel.xy, u, donors, NEIGHBOUR_KM) for u in us))
            ds = _did_stats(dd.att(us, banned - set(us)), ff, fp, ff[-3:])
            el = {"unit": us[0][:2] if cfg["kind"] == "state" else us[0], "date": label, "treated_at_fake_date": us is treated,
                  "sc_effect": None, "sc_rmspe_pre": None, "did_effect": ds["effect"], "did_pre_rms": ds["pre_rms"]}
            try:
                agg, _ = synth_set(us, ser, donors, panel.xy, ff, fp)
            except (ValueError, ZeroDivisionError):
                dropped["error"] += 1
                agg = None
            if agg is not None and not agg["converged"]:
                dropped["not_converged"] += 1
                agg = None
            if agg is not None:
                el |= {"sc_effect": agg["effect"], "sc_rmspe_pre": agg["rmspe_pre"]}
            elements.append(el)
    cut = max(2 * real["rmspe_pre"], PREFIT_FLOOR)
    dcut = GATE["placebo_prefit_mult"] * d_real["pre_rms"]
    ok_sc = lambda e: e["sc_rmspe_pre"] is not None and e["sc_rmspe_pre"] <= cut
    sc_el = [e["sc_effect"] for e in elements if ok_sc(e)]
    did_el = [e["did_effect"] for e in elements if e["did_pre_rms"] <= dcut]
    sc_sep, did_sep = _sep(real["effect"], sc_el), _sep(d_real["effect"], did_el)
    space = [e["sc_effect"] for e in elements if e["date"] == "real" and ok_sc(e)]
    timep = [e["sc_effect"] for e in elements if e["treated_at_fake_date"] and ok_sc(e)]
    # leave-one-out
    loo = {"sc": None, "did": None}
    sc_loo, did_loo = [], []
    if with_loo:
        wsum: dict[str, float] = {}
        for f in fits:
            for k, v in f["weights"].items():
                wsum[k] = wsum.get(k, 0.0) + f["level"] * v / real["level"]
        sc_loo = []
        for k in sorted(g for g, v in wsum.items() if v > W_MIN):
            agg, _ = synth_set(treated, ser, donors, panel.xy, fit, post, drop=frozenset([k]), reuse=fits)
            sc_loo.append(agg["effect"])
        states = sorted({g[:2] for g in donors})
        did_loo = [_did_stats(did.att(treated, {g for g in donors if g[:2] == s}), fit, post, base)["effect"] for s in states]
        sgn = lambda v: (v > 0) - (v < 0)
        loo = {"sc": {"n": len(sc_loo), "range": [round(min(sc_loo, default=real["effect"]), 4), round(max(sc_loo, default=real["effect"]), 4)],
                      "sign_stable": sgn(real["effect"]) != 0 and all(sgn(v) == sgn(real["effect"]) for v in sc_loo)},
               "did": {"n": len(did_loo), "range": [round(min(did_loo), 4), round(max(did_loo), 4)],
                       "sign_stable": sgn(d_real["effect"]) != 0 and all(sgn(v) == sgn(d_real["effect"]) for v in did_loo)}}
    pre_att = [d_real["att"][y] for y in fit if y not in base]
    post_att = [d_real["att"][y] for y in post]
    units = real["level"] * len(post)
    return {"case": case, "variant": variant, "fit_years": [f0, f1], "post_years": [p0, p1], "base": [base[0], base[-1]],
            "treated_units": len(treated), "donors": len(donors), "donor_exclusions": excl,
            "treated_pre_mean_units_per_year": round(real["level"], 1),
            "sc": {"effect_share": round(real["effect"], 4), "effect_units": round(real["effect"] * units, 1),
                   "ci_90_share": sc_sep["ci_90"], "ci_90_units": [round(x * units, 1) for x in sc_sep["ci_90"]],
                   "rmspe_pre": round(real["rmspe_pre"], 4), "converged": real["converged"],
                   "gap_by_year": {y: round(v, 4) for y, v in real["gap"].items()},
                   "placebo": {"n_placebo_units": len(punits), "band_x_treated_level": band, "dates": [d[0] for d in dates],
                               "n_elements": len(elements), "n_dropped": dropped, "prefit_cut": round(cut, 4)} | {k: v for k, v in sc_sep.items() if k != "p_raw"}
                   | {"p_space_only": round(_p_two_sided(space, real["effect"]), 4), "n_space": len(space),
                      "p_treated_fake_dates": round(_p_two_sided(timep, real["effect"]), 4), "n_treated_fake_dates": len(timep)}},
            "did": {"effect_mean_post_att": round(d_real["effect"], 4), "pre_trend_rms": round(d_real["pre_rms"], 4),
                    "max_abs_pre_att": round(max(map(abs, pre_att)), 4), "min_abs_post_att": round(min(map(abs, post_att)), 4),
                    "post_same_sign": len({(v > 0) - (v < 0) for v in post_att}) == 1 and post_att[0] != 0,
                    "att_by_year": {y: round(v, 4) for y, v in d_real["att"].items()},
                    "placebo": {"prefit_cut": round(dcut, 4)} | {k: v for k, v in did_sep.items() if k != "p_raw"}},
            "leave_one_out": loo,
            "_sc_loo": sc_loo, "_did_loo": did_loo, "_sc_elig": sc_el, "_did_elig": did_el, "_sc_p_raw": sc_sep["p_raw"], "_did_p_raw": did_sep["p_raw"],
            "_event": {"pre": {y - p0: real["gap"][y] for y in fit}, "post": {y - p0: real["gap"][y] for y in post},
                       "did_pre": {y - p0: d_real["att"][y] for y in fit if y not in base}, "did_post": {y - p0: d_real["att"][y] for y in post}},
            "_effects": (real["effect"], d_real["effect"])}


def case_conditions(r: dict) -> dict:
    sc, d = r["sc"], r["did"]
    return {"a_prefit": sc["converged"] and sc["rmspe_pre"] <= GATE["sc_rmspe_pre_max"],
            "b_pretrend": d["post_same_sign"] and d["max_abs_pre_att"] <= GATE["did_pre_over_post_max"] * d["min_abs_post_att"],
            "c_placebo": sc["placebo"]["separates"] and d["placebo"]["n_eligible"] >= MIN_ELIGIBLE and r["_did_p_raw"] <= SEP_P,
            "d_leave_one_out": bool(r["leave_one_out"]["sc"] and r["leave_one_out"]["sc"]["sign_stable"] and r["leave_one_out"]["did"]["sign_stable"])}


# ---------------------------------------------------------------- pools

def pool_variant(name: str, rows: list[dict]) -> dict:
    """Equal-weight pool of case results (one variant): effect, permutation draws (one eligible element per case),
    event-time aligned pre-fit and pre-trend, leave-one-case-out."""
    sc_real = sum(r["_effects"][0] for r in rows) / len(rows)
    did_real = sum(r["_effects"][1] for r in rows) / len(rows)
    rng = random.Random(f"{SEED}|{name}|{rows[0]['variant']}")
    ok = all(len(r["_sc_elig"]) > 0 for r in rows) and all(len(r["_did_elig"]) > 0 for r in rows)
    sc_draws = [sum(rng.choice(r["_sc_elig"]) for r in rows) / len(rows) for _ in range(B_DRAWS)] if ok else []
    did_draws = [sum(rng.choice(r["_did_elig"]) for r in rows) / len(rows) for _ in range(B_DRAWS)] if ok else []
    n_min_sc = min(len(r["_sc_elig"]) for r in rows)
    n_min_did = min(len(r["_did_elig"]) for r in rows)
    sc_sep, did_sep = _sep(sc_real, sc_draws), _sep(did_real, did_draws)
    sc_sep["separates"] = sc_sep["separates"] and n_min_sc >= MIN_ELIGIBLE
    def by_e(key: str) -> dict[int, float]:
        es = sorted({e for r in rows for e in r["_event"][key]})
        return {e: sum(r["_event"][key][e] for r in rows if e in r["_event"][key]) / sum(1 for r in rows if e in r["_event"][key]) for e in es}
    pre, dpre, dpost = by_e("pre"), by_e("did_pre"), by_e("did_post")
    rmspe = math.sqrt(sum(v * v for v in pre.values()) / len(pre))
    sgn = lambda v: (v > 0) - (v < 0)
    loco = [sum(x["_effects"][0] for x in rows if x is not r) / (len(rows) - 1) for r in rows] if len(rows) > 1 else []
    loco_d = [sum(x["_effects"][1] for x in rows if x is not r) / (len(rows) - 1) for r in rows] if len(rows) > 1 else []
    # Pool (d), registered wording: the POOL effect keeps its sign when each donor is left out of a case (that case's
    # effect replaced by its leave-one-out value) and when each case is left out.
    pool_loo = [sc_real + (v - r["_effects"][0]) / len(rows) for r in rows for v in r["_sc_loo"]]
    pool_loo_d = [did_real + (v - r["_effects"][1]) / len(rows) for r in rows for v in r["_did_loo"]]
    loo_run = all(r["leave_one_out"]["sc"] is not None for r in rows)
    cond = {"a_prefit": all(r["sc"]["converged"] for r in rows) and rmspe <= GATE["sc_rmspe_pre_max"],
            "b_pretrend": len({sgn(v) for v in dpost.values()}) == 1 and 0 not in {sgn(v) for v in dpost.values()}
                          and max(map(abs, dpre.values())) <= GATE["did_pre_over_post_max"] * min(map(abs, dpost.values())),
            "c_placebo": sc_sep["separates"] and n_min_did >= MIN_ELIGIBLE and did_sep["p_raw"] <= SEP_P,
            "d_leave_one_out": loo_run and sgn(sc_real) != 0 and sgn(did_real) != 0
                               and all(sgn(v) == sgn(sc_real) for v in loco + pool_loo) and all(sgn(v) == sgn(did_real) for v in loco_d + pool_loo_d)}
    return {"pool": name, "variant": rows[0]["variant"], "cases": [r["case"] for r in rows],
            "sc": {"effect_share": round(sc_real, 4), "ci_90_share": sc_sep["ci_90"], "rmspe_pre_event_time": round(rmspe, 4),
                   "placebo": {"draws": len(sc_draws), "min_eligible_per_case": n_min_sc} | {k: v for k, v in sc_sep.items() if k not in ("p_raw", "n_eligible")}},
            "did": {"effect_mean_post_att": round(did_real, 4), "max_abs_pre_att": round(max(map(abs, dpre.values())), 4),
                    "min_abs_post_att": round(min(map(abs, dpost.values())), 4),
                    "placebo": {"draws": len(did_draws), "min_eligible_per_case": n_min_did} | {k: v for k, v in did_sep.items() if k not in ("p_raw", "n_eligible")}},
            "leave_one_case_out_sc": [round(v, 4) for v in loco],
            "leave_one_donor_out_pool_sc_range": [round(min(pool_loo), 4), round(max(pool_loo), 4)] if pool_loo else None, "conditions": cond,
            "donors": sum(r["donors"] for r in rows), "treated_units": sum(r["treated_units"] for r in rows)}


def _public(r: dict) -> dict:
    return {k: v for k, v in r.items() if not k.startswith("_")}


def verdict(per_variant: dict[str, dict]) -> dict:
    sep = all(v["sc"]["placebo"]["separates"] for v in per_variant.values())
    conds = {vn: (v["conditions"] if "conditions" in v else case_conditions(v)) for vn, v in per_variant.items()}
    ok = all(all(c.values()) for c in conds.values())
    return {"separates": sep, "label": EFFECT if ok else INCONCLUSIVE,
            "failed_conditions": {vn: [k for k, x in c.items() if not x] for vn, c in conds.items()}}


def run(panel: Panel | None = None, cases: dict | None = None, pools: dict | None = None, with_loo: bool = True) -> dict:
    panel = panel or load_panel()
    cases = cases or CASES
    pools = pools if pools is not None else (POOLS | REPORTED_POOLS)
    res = {c: {vn: run_case_variant(c, cfg, panel, vn, with_loo=with_loo) for vn in cfg["variants"]} for c, cfg in cases.items()}
    for c, vs in res.items():
        for v in vs.values():
            v["conditions"] = case_conditions(v)
    case_out = {c: {"pool": cases[c]["pool"], "window_note": cases[c]["window_note"], "verdict": verdict(vs),
                    "variants": {vn: _public(v) for vn, v in vs.items()}} for c, vs in res.items()}
    pool_out = {}
    for name, members in pools.items():
        members = [m for m in members if m in res]
        if not members:
            continue
        pv = {vn: pool_variant(name, [res[m][vn] for m in members]) for vn in ("main", "anticipation_free")}
        pool_out[name] = {"cases": members, "in_rule": name not in REPORTED_POOLS, "verdict": verdict(pv), "variants": pv}
    return {"cases": case_out, "pools": pool_out}


def table(doc: dict) -> list[dict]:
    """Compact rows (main variant numbers; separation and label over both variants)."""
    rows = []
    for name, p in doc["pools"].items():
        m = p["variants"]["main"]
        rows.append({"row": f"pool: {name}", "effect_share": m["sc"]["effect_share"], "ci_90_share": m["sc"]["ci_90_share"],
                     "placebo_p": m["sc"]["placebo"]["p"], "placebo_p_anticipation_free": p["variants"]["anticipation_free"]["sc"]["placebo"]["p"],
                     "separates": p["verdict"]["separates"], "pre_rmspe": m["sc"]["rmspe_pre_event_time"], "donors": m["donors"],
                     "label": p["verdict"]["label"], "in_rule": p["in_rule"]})
    for c, x in doc["cases"].items():
        m = x["variants"]["main"]
        rows.append({"row": c, "effect_share": m["sc"]["effect_share"], "effect_units": m["sc"]["effect_units"], "ci_90_share": m["sc"]["ci_90_share"],
                     "ci_90_units": m["sc"]["ci_90_units"], "placebo_p": m["sc"]["placebo"]["p"],
                     "placebo_p_anticipation_free": x["variants"]["anticipation_free"]["sc"]["placebo"]["p"],
                     "separates": x["verdict"]["separates"], "pre_rmspe": m["sc"]["rmspe_pre"], "donors": m["donors"],
                     "window": f"fit {m['fit_years'][0]}–{m['fit_years'][1]}, post {m['post_years'][0]}–{m['post_years'][1]}", "label": x["verdict"]["label"]})
    return rows


def main() -> int:
    doc = run()
    rows = table(doc)
    out = {"experiment": "E-107", "decision": "D-147",
           "description": "Pooled effect estimation with placebo separation (stacked synthetic control and DiD on national county donors, longer windows); validation analysis, no model change.",
           "settings": {"M_DONORS": M_DONORS, "NEIGHBOUR_KM": NEIGHBOUR_KM, "MIN_PRE_MEAN": MIN_PRE_MEAN, "BAND": BAND, "BAND_WIDEN": BAND_WIDEN,
                        "MIN_PLACEBO_UNITS": MIN_PLACEBO_UNITS, "FAKE_MIN_FIT": FAKE_MIN_FIT, "FAKE_MAX_LEN": FAKE_MAX_LEN, "B_DRAWS": B_DRAWS,
                        "SEED": SEED, "separation": {"p_max": SEP_P, "band": SEP_BAND, "min_eligible": MIN_ELIGIBLE, "variants": "both"},
                        "prefit_cut": "max(2 x treated pre-RMSPE, 0.10)", "gate": dict(GATE)},
           "reforms_excluded": [{"prefix": p, "year": y, "what": w} for p, y, w in REFORMS],
           "table": rows, "pools": doc["pools"], "cases": doc["cases"]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
