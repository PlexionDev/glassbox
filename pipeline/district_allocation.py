"""Within-county allocation uncertainty for district results (E-172, D-241; Paul 2026-10-20).

What:   How unevenly a county's new homes fall across its parts, from where permits actually fell: Census BPS annual
        place files (every permit-issuing place, town or township, with its county code and population). For each
        county and five-year window, each place's share s of the county's permits (the county's permit-issuing places
        together) against its population share p. A Dirichlet split with mean p and concentration kappa has
        Var(s) = p(1 - p) / (kappa + 1), so by the method of moments kappa + 1 = sum p(1 - p) / sum (s - p)^2, pooled by
        county density class (homes per sq mi: rural < 75 <= suburban < 750 <= urban, model/src/eligibility.ts). The
        Dirichlet aggregation property (summing parts of a Dirichlet gives a Dirichlet with the same concentration)
        carries kappa from places to districts: cli/district-increments.ts splits each county's draws over its
        district parts with Dirichlet(kappa x shares).
fit:    windows 2010-2014 and 2015-2019 -> validation/district_allocation.json (kappa by class, counts).
score:  held-out window 2020-2024, on the district-level units (a test of the place-level split that the Dirichlet
        aggregation property carries to districts, not of district totals themselves, which have no permit series): places whose 2020 census blocks lie wholly inside one
        state House district (their permits are permits of that district). Each unit's share of its county's permits
        against the 80% interval of Beta(kappa p, kappa (1 - p)); coverage pooled and by class, before (a point at p)
        and after. The rule is E-172's, registered before this score (validation/experiments.json).
Seals:  rows of sealed counties (validation/sealed_county_years.json, every year) and sealed places
        (validation/retrocasts/fresh_cases.json sealed_places) are discarded on their identifiers before any value is
        read; no-inspection states (D-157) are left out of the fit and the score.
Usage:  uv run python -m pipeline.district_allocation fit|score|fit-e176|score-e176 (E-176: hurdle split, second look; validation/district_allocation_e176.json)
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import polars as pl

from pipeline.http import download
from pipeline.no_inspection import is_masked
from pipeline.sealed import sealed_rules

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/census_bps_place_national"
OUT = ROOT / "validation/district_allocation.json"
REGIONS = [("Northeast", "ne"), ("Midwest", "mw"), ("South", "so"), ("West", "we")]
FIT_WINDOWS = [(2010, 2014), (2015, 2019)]
SCORE_WINDOW = (2020, 2024)
URBAN_FROM, SUBURBAN_FROM = 750, 75


def _sealed_places() -> set[str]:
    fc = json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text())
    out = set()
    for s in fc.get("sealed_places", []):
        if s.get("state"):  # a whole-state seal (Montana): every place of the state
            out.add(f"state:{s['state']}")
        for k in ("place", "geoid", "place_geoid"):
            if s.get(k):
                out.add(str(s[k]))
    return out


def fetch(years: range) -> list[Path]:
    RAW.mkdir(parents=True, exist_ok=True)
    out = []
    for name, rr in REGIONS:
        for y in years:
            p = RAW / f"{rr}{y}a.txt"
            download(f"https://www2.census.gov/econ/bps/Place/{name}%20Region/{rr}{y}a.txt", p)
            out.append(p)
    return out


def read_places(years: range) -> pl.DataFrame:
    """year, county (5 digits), place key, population, units (all structure sizes); sealed rows dropped unread."""
    seals = sealed_rules()
    sealed_counties = {r["prefix"] for r in seals}
    sealed_places = _sealed_places()
    rows = []
    for _, rr in REGIONS:
        for y in years:
            with (RAW / f"{rr}{y}a.txt").open(newline="", encoding="latin-1") as f:
                reader = csv.reader(f)
                header = next(reader)
                fips_col = header.index("FIPS Place")
                for rec in reader:
                    if len(rec) < 30 or not rec[0].strip().isdigit():
                        continue
                    st, cty = rec[1].strip().zfill(2), rec[3].strip().zfill(3)
                    county = st + cty
                    fp = st + rec[fips_col].strip().zfill(5)
                    # identifiers only: sealed counties (every year), sealed places, masked states, no county code
                    if any(county.startswith(p) for p in sealed_counties) or fp in sealed_places or f"state:{st}" in sealed_places or is_masked(st) or cty == "000":
                        continue
                    pop = rec[7].strip()
                    units = sum(int(rec[i]) for i in (-23, -20, -17, -14))  # units: 1, 2, 3-4, 5+ (imputed)
                    rows.append({"year": y, "county": county, "place": st + rec[2].strip(), "fips_place": fp,
                                 "pop": int(pop) if pop.isdigit() else 0, "units": units})
    return pl.DataFrame(rows)


def county_class() -> dict[str, str]:  # counties missing from ACS (e.g. Connecticut's old county codes) fall back to rural
    acs = pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet", columns=["geoid", "housing_units"])
    land = pl.read_parquet(ROOT / "data/processed/county_land_area.parquet", columns=["geoid", "land_sqmi"])
    j = acs.join(land, on="geoid")
    out = {}
    for g, hu, sq in j.iter_rows():
        d = (hu or 0) / sq if sq else 0
        out[g] = "urban" if d >= URBAN_FROM else "suburban" if d >= SUBURBAN_FROM else "rural"
    return out


def shares(df: pl.DataFrame, window: tuple[int, int]) -> pl.DataFrame:
    """Per county (2+ places with population, 20+ permits in the window): each place's permit share s and population
    share p (population: the place's latest reported value in the window)."""
    w = df.filter((pl.col("year") >= window[0]) & (pl.col("year") <= window[1]))
    g = w.group_by("county", "place").agg(pl.col("units").sum(), pl.col("pop").max(), pl.col("fips_place").last())
    g = g.filter(pl.col("pop") > 0)
    tot = g.group_by("county").agg(pl.col("units").sum().alias("cu"), pl.col("pop").sum().alias("cp"), pl.len().alias("n"))
    g = g.join(tot, on="county").filter((pl.col("n") >= 2) & (pl.col("cu") >= 20))
    return g.with_columns(s=pl.col("units") / pl.col("cu"), p=pl.col("pop") / pl.col("cp"))


def fit() -> dict:
    if OUT.exists() and "score" in json.loads(OUT.read_text()):
        raise SystemExit("validation/district_allocation.json already holds a score: kappa is not refitted after scoring (E-172 rule)")
    fetch(range(2010, SCORE_WINDOW[1] + 1))
    df = read_places(range(FIT_WINDOWS[0][0], FIT_WINDOWS[-1][1] + 1))
    cls = county_class()
    num, den, n_places, n_counties = defaultdict(float), defaultdict(float), defaultdict(int), defaultdict(set)
    for win in FIT_WINDOWS:
        for r in shares(df, win).iter_rows(named=True):
            c = cls.get(r["county"], "rural")
            for k in (c, "all"):
                num[k] += r["p"] * (1 - r["p"])
                den[k] += (r["s"] - r["p"]) ** 2
                n_places[k] += 1
                n_counties[k].add(r["county"])
    kappa = {k: max(0.5, num[k] / den[k] - 1) for k in num if den[k] > 0}
    rep = {"experiment": "E-172", "decision": "D-241", "method": __doc__.split("score:")[0].strip(), "fit_windows": FIT_WINDOWS,
           "kappa": {k: round(v, 3) for k, v in sorted(kappa.items())},
           "places": dict(sorted(n_places.items())), "counties": {k: len(v) for k, v in sorted(n_counties.items())},
           "excluded": "sealed counties and places dropped unread; no-inspection states (WA, NC, MI, MT) left out; county code 000 rows left out",
           "source": "https://www2.census.gov/econ/bps/Place/ (annual place files, 2010-2024; public domain)"}
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    if "score" in prev:
        raise SystemExit("validation/district_allocation.json already holds a score: kappa is not refitted after scoring (E-172 rule)")
    OUT.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


def _beta_interval(a: float, b: float, n: int = 4000, seed: int = 172) -> tuple[float, float]:
    """10th and 90th percentiles of Beta(a, b) from seeded draws (deterministic)."""
    import random
    rng = random.Random(seed)
    xs = sorted(rng.betavariate(a, b) for _ in range(n))
    return xs[int(0.1 * n)], xs[int(0.9 * n) - 1]


def wholly_in_one_district() -> set[str]:
    """7-digit FIPS places whose 2020 blocks with people all lie in one state House district."""
    b = pl.read_parquet(ROOT / "data/processed/districts/sld_block_assignment.parquet", columns=["place", "pop", "sldl_district", "county"])
    b = b.filter(pl.col("place").is_not_null() & ~pl.col("place").str.ends_with("99999") & (pl.col("pop") > 0)
                 & pl.col("sldl_district").is_not_null() & (pl.col("sldl_district") != "ZZZ"))
    g = b.group_by(pl.col("county").str.slice(0, 2).alias("st"), "place").agg(pl.col("sldl_district").n_unique().alias("nd"))
    return {r["st"] + str(r["place"])[-5:].zfill(5) for r in g.filter(pl.col("nd") == 1).iter_rows(named=True)}


def score() -> dict:
    rep = json.loads(OUT.read_text())
    if "score" in rep:
        raise SystemExit("already scored once (E-172)")
    kappa = rep["kappa"]
    df = read_places(range(SCORE_WINDOW[0], SCORE_WINDOW[1] + 1))
    cls = county_class()
    units = wholly_in_one_district()
    hit, n, hit_before = defaultdict(int), defaultdict(int), defaultdict(int)
    for r in shares(df, SCORE_WINDOW).iter_rows(named=True):
        if r["fips_place"] not in units:
            continue
        c = cls.get(r["county"], "rural")
        k = kappa.get(c, kappa["all"])
        a, b = k * r["p"], k * (1 - r["p"])
        lo, hi = _beta_interval(a, b)
        inside = lo <= r["s"] <= hi
        for key in (c, "all"):
            n[key] += 1
            hit[key] += inside
            hit_before[key] += abs(r["s"] - r["p"]) < 1e-12
    cov = {k: round(hit[k] / n[k], 4) for k in n}
    ok_pool = 0.70 <= cov.get("all", 0) <= 0.90
    ok_class = all(0.67 <= v <= 0.93 for k, v in cov.items() if k != "all")
    rep["score"] = {"window": SCORE_WINDOW, "units": "places wholly inside one state House district (2020 blocks)", "n": dict(n),
                    "coverage_80": cov, "coverage_80_before": {k: round(hit_before[k] / n[k], 4) for k in n},
                    "rule": "pooled 70-90%; each class within 3 points of the band (D-211 state margin)",
                    "pass": bool(ok_pool and ok_class)}
    OUT.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["fit", "score", "fit-e176", "score-e176", "init-e177", "score-e177", "finalize-e177"])
    ap.add_argument("--runs-dir")
    ap.add_argument("--golden-diff")
    a = ap.parse_args()
    if a.step in ("init-e177", "score-e177", "finalize-e177"):
        rep = init_e177() if a.step == "init-e177" else score_e177() if a.step == "score-e177" else finalize_e177(a.runs_dir, a.golden_diff)
        print(json.dumps({k: v for k, v in rep.items() if k in ("parameters_from", "score")}, indent=1))
        return 0
    if a.step in ("fit-e176", "score-e176"):
        rep = fit_e176() if a.step == "fit-e176" else score_e176()
        print(json.dumps({k: v for k, v in rep.items() if k in ("zero_logit", "kappa_positive", "places", "score")}, indent=1))
        return 0
    rep = fit() if a.step == "fit" else score()
    print(json.dumps({k: rep[k] for k in ("kappa", "places", "counties")} | ({"score": rep["score"]} if "score" in rep else {}), indent=1))
    return 0



def _logit_fit(xs: list[float], ys: list[int]) -> tuple[float, float]:
    """Logistic regression y ~ a + b x by Newton's method (two parameters; no dependency)."""
    a = b = 0.0
    for _ in range(50):
        ga = gb = haa = hab = hbb = 0.0
        for x, y in zip(xs, ys):
            p = 1 / (1 + math.exp(-(a + b * x)))
            w = p * (1 - p)
            ga += y - p
            gb += (y - p) * x
            haa += w
            hab += w * x
            hbb += w * x * x
        det = haa * hbb - hab * hab
        if det <= 0:
            break
        da, db = (hbb * ga - hab * gb) / det, (haa * gb - hab * ga) / det
        a, b = a + da, b + db
        if abs(da) + abs(db) < 1e-9:
            break
    return a, b


def p_zero(lam: float, ab: tuple[float, float]) -> float:
    return 1 / (1 + math.exp(-(ab[0] + ab[1] * math.log(max(lam, 1e-6)))))


# ---------------------------------------------- E-176: hurdle split, second look (E-175 void; errata fixed)
OUT_E176 = ROOT / "validation/district_allocation_e176.json"
E176_SIMS = 2000  # registered (E-176)
E176_SEED = 176


def shares_start(df: pl.DataFrame, window: tuple[int, int]) -> pl.DataFrame:
    """Per county: places with a population in the window's START-YEAR file (E-176: no later-year data in the starting
    shares); s = the place's share of the permits of those places in the window, p = its start-year population share.
    Counties with 2+ such places and 20+ of their permits."""
    w = df.filter((pl.col("year") >= window[0]) & (pl.col("year") <= window[1]))
    start = w.filter((pl.col("year") == window[0]) & (pl.col("pop") > 0)).group_by("county", "place").agg(pl.col("pop").first().alias("pop0"))
    g = w.group_by("county", "place").agg(pl.col("units").sum(), pl.col("fips_place").last()).join(start, on=["county", "place"], how="inner")
    tot = g.group_by("county").agg(pl.col("units").sum().alias("cu"), pl.col("pop0").sum().alias("cp"), pl.len().alias("n"))
    g = g.join(tot, on="county").filter((pl.col("n") >= 2) & (pl.col("cu") >= 20))
    return g.with_columns(s=pl.col("units") / pl.col("cu"), p=pl.col("pop0") / pl.col("cp"))


def fit_e176() -> dict:
    if OUT_E176.exists() and "score" in json.loads(OUT_E176.read_text()):
        raise SystemExit("validation/district_allocation_e176.json already holds a score (E-176 rule)")
    df = read_places(range(FIT_WINDOWS[0][0], FIT_WINDOWS[-1][1] + 1))
    cls = county_class()
    xs, ys = defaultdict(list), defaultdict(list)
    num, den, n_pos = defaultdict(float), defaultdict(float), defaultdict(int)
    for win in FIT_WINDOWS:
        for county, g in shares_start(df, win).group_by("county"):
            c = cls.get(county[0], "rural")
            rows = g.to_dicts()
            for r in rows:
                for k in (c, "all"):
                    xs[k].append(math.log(max(r["p"] * r["cu"], 1e-6)))
                    ys[k].append(1 if r["units"] == 0 else 0)
            pos = [r for r in rows if r["units"] > 0]
            if len(pos) < 2:
                continue
            ppos = sum(r["p"] for r in pos)
            spos = sum(r["s"] for r in pos)
            for r in pos:
                q, sq = r["p"] / ppos, r["s"] / spos
                for k in (c, "all"):
                    num[k] += q * (1 - q)
                    den[k] += (sq - q) ** 2
                    n_pos[k] += 1
    zero = {k: _logit_fit(xs[k], ys[k]) for k in xs}
    kappa = {k: max(0.5, num[k] / den[k] - 1) for k in num if den[k] > 0}
    rep = {"experiment": "E-176", "decision": "D-241", "fit_windows": FIT_WINDOWS, "starting_shares": "start-year population only",
           "zero_logit": {k: [round(v[0], 4), round(v[1], 4)] for k, v in sorted(zero.items())},
           "zero_logit_note": "P(no permits in the window) = 1 / (1 + exp(-(a + b ln(start-year share x the county's permits))))",
           "kappa_positive": {k: round(v, 3) for k, v in sorted(kappa.items())},
           "places": {k: len(v) for k, v in sorted(xs.items())}, "places_with_permits": dict(sorted(n_pos.items())),
           "excluded": "sealed counties and places dropped unread; no-inspection states (WA, NC, MI, MT) left out; county code 000 rows left out",
           "density_class_source": "ACS 2020-2024 county housing units per sq mi (the model's county classes); a stratification used alike in the fit and the score, not a starting share"}
    OUT_E176.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


def _simulate_county(rows: list[dict], ab: tuple[float, float], kap: float, rng, sims: int) -> list[list[float]]:
    """sims x places simulated shares of the county's permits (E-176 model; all-zero draws use the fixed shares)."""
    pz = [p_zero(r["p"] * r["cu"], ab) for r in rows]
    out = []
    for _ in range(sims):
        on = [rng.random() >= pz[j] for j in range(len(rows))]
        if not any(on):
            out.append([r["p"] for r in rows])  # fixed shares (registered)
            continue
        ppos = sum(rows[j]["p"] for j in range(len(rows)) if on[j])
        g = [rng.gammavariate(max(kap * rows[j]["p"] / ppos, 1e-9), 1.0) if on[j] else 0.0 for j in range(len(rows))]
        tot = sum(g)
        out.append([x / tot for x in g] if tot > 0 else [r["p"] for r in rows])
    return out


def score_e176() -> dict:
    import random
    rep = json.loads(OUT_E176.read_text())
    if "score" in rep:
        raise SystemExit("already scored once (E-176)")
    df = read_places(range(SCORE_WINDOW[0], SCORE_WINDOW[1] + 1))
    cls = county_class()
    units = wholly_in_one_district()
    rng = random.Random(E176_SEED)
    rows_out = []  # (class, state, primary hit, has permits, closed-interval hit)
    for county, g in sorted(shares_start(df, SCORE_WINDOW).group_by("county"), key=lambda x: x[0]):
        rows = sorted(g.to_dicts(), key=lambda r: r["place"])
        test = [i for i, r in enumerate(rows) if r["fips_place"] in units]
        if not test:
            continue
        c = cls.get(county[0], "rural")
        ab = tuple(rep["zero_logit"].get(c, rep["zero_logit"]["all"]))
        kap = rep["kappa_positive"].get(c, rep["kappa_positive"]["all"])
        sims = _simulate_county(rows, ab, kap, rng, E176_SIMS)
        for i in test:
            xs = sorted(sim[i] for sim in sims)
            s = rows[i]["s"]
            below = sum(1 for x in xs if x < s - 1e-12) / E176_SIMS
            at_or_below = sum(1 for x in xs if x <= s + 1e-12) / E176_SIMS
            u = below + rng.random() * (at_or_below - below)  # randomized PIT
            lo, hi = xs[int(0.1 * E176_SIMS)], xs[int(0.9 * E176_SIMS) - 1]
            rows_out.append((c, county[0][:2], 0.1 <= u <= 0.9, rows[i]["units"] > 0, lo - 1e-12 <= s <= hi + 1e-12))

    def summary(sel):
        n = len(sel)
        if not n:
            return None
        cov = sum(r[2] for r in sel) / n
        by_state = defaultdict(list)
        for r in sel:
            by_state[r[1]].append(r[2])
        se = math.sqrt(sum(sum(h - cov for h in hs) ** 2 for hs in by_state.values())) / n
        dist = max(0.0, 0.70 - cov, cov - 0.90)
        return {"n": n, "coverage_80": round(cov, 4), "se_state_clustered": round(se, 4), "distance_outside_70_90": round(dist, 4),
                "within_margin": dist <= 0.02 + 1e-12, "within_2se": dist <= 2 * se + 1e-12}

    res = {"all": summary(rows_out)}
    for c in ("rural", "suburban", "urban"):
        res[c] = summary([r for r in rows_out if r[0] == c])
    pos = [r for r in rows_out if r[3]]
    zer = [r for r in rows_out if not r[3]]
    passed = all(v["within_margin"] and v["within_2se"] for v in res.values() if v)
    rep["score"] = {"window": SCORE_WINDOW, "sims_per_county": E176_SIMS, "seed": E176_SEED,
                    "units": "places wholly inside one state House district (2020 blocks) with a 2020 start-year population",
                    "primary_randomized_pit": res,
                    "reported_not_gated": {"closed_interval_80_units_with_permits": {"n": len(pos), "coverage_80": round(sum(r[4] for r in pos) / len(pos), 4) if pos else None},
                                           "zero_permit_units": {"n": len(zer), "closed_interval_hit_rate": round(sum(r[4] for r in zer) / len(zer), 4) if zer else None,
                                                                 "randomized_pit_hit_rate": round(sum(r[2] for r in zer) / len(zer), 4) if zer else None}},
                    "rule": "pooled and each class: inside 70-90% or outside by no more than 2 points (D-211 county margin) AND by no more than 2 state-clustered SEs",
                    "pass": bool(passed)}
    OUT_E176.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


# ---------------------------------------------- E-177: the changed split, third look (scored once; seed 177)
OUT_E177 = ROOT / "validation/district_allocation_e177.json"
E177_SEED = 177
E177_BASIS = {"42003": {"4261000"}, "42101": {"4260000"}}  # D-229 basis places: Allegheny (Pittsburgh), Philadelphia


def init_e177() -> dict:
    """E-177 uses E-176's fitted parameters unchanged (fitted on 2010-2019 before any score)."""
    if OUT_E177.exists():
        raise SystemExit("validation/district_allocation_e177.json exists")
    src = json.loads(OUT_E176.read_text())
    rep = {"experiment": "E-177", "decision": "D-241", "parameters_from": "validation/district_allocation_e176.json (fit, unchanged)",
           **{k: src[k] for k in ("fit_windows", "starting_shares", "zero_logit", "zero_logit_note", "kappa_positive", "places", "places_with_permits", "excluded", "density_class_source")}}
    OUT_E177.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


def _sim_components(rows, comps, ab, kap, rng, sims):
    """E-177: each component (outside / inside the basis places) split separately, its mass fixed at its start-year
    population share; within a component, the E-176 hurdle split (all-zero = the component's fixed shares)."""
    out = [[0.0] * len(rows) for _ in range(sims)]
    for comp in comps:
        mass = sum(rows[j]["p"] for j in comp)
        # within a component: shares renormalised to it, and the component's permits (mass x county) as the total, so the
        # expected count p x cu is the model's (share / S) x f x county draw (pre-score review)
        norm = [{**rows[j], "p": rows[j]["p"] / mass, "cu": rows[j]["cu"] * mass} for j in comp]
        part = _simulate_county(norm, ab, kap, rng, sims) if len(comp) > 1 else [[1.0] for _ in range(sims)]
        for k in range(sims):
            for i, j in enumerate(comp):
                out[k][j] = mass * part[k][i]
    return out


def score_e177() -> dict:
    import random
    rep = json.loads(OUT_E177.read_text())
    if "score" in rep:
        raise SystemExit("already scored once (E-177)")
    df = read_places(range(SCORE_WINDOW[0], SCORE_WINDOW[1] + 1))
    cls = county_class()
    units = wholly_in_one_district()
    rng = random.Random(E177_SEED)
    rows_out = []
    for county, g in sorted(shares_start(df, SCORE_WINDOW).group_by("county"), key=lambda x: x[0]):
        rows = sorted(g.to_dicts(), key=lambda r: r["place"])
        test = [i for i, r in enumerate(rows) if r["fips_place"] in units]
        if not test:
            continue
        c = cls.get(county[0], "rural")
        ab = tuple(rep["zero_logit"].get(c, rep["zero_logit"]["all"]))
        kap = rep["kappa_positive"].get(c, rep["kappa_positive"]["all"])
        if county[0] in E177_BASIS:
            inside = [j for j, r in enumerate(rows) if r["fips_place"] in E177_BASIS[county[0]]]
            outside = [j for j in range(len(rows)) if j not in inside]
            sims = _sim_components(rows, [x for x in (outside, inside) if x], ab, kap, rng, E176_SIMS)
        else:
            sims = _simulate_county(rows, ab, kap, rng, E176_SIMS)
        for i in test:
            xs = sorted(sim[i] for sim in sims)
            s = rows[i]["s"]
            below = sum(1 for x in xs if x < s - 1e-12) / E176_SIMS
            at_or_below = sum(1 for x in xs if x <= s + 1e-12) / E176_SIMS
            u = below + rng.random() * (at_or_below - below)  # randomized PIT
            lo, hi = xs[int(0.1 * E176_SIMS)], xs[int(0.9 * E176_SIMS) - 1]
            rows_out.append((c, county[0][:2], 0.1 <= u <= 0.9, rows[i]["units"] > 0, lo - 1e-12 <= s <= hi + 1e-12))

    def summary(sel):
        n = len(sel)
        if not n:
            return {"n": 0, "untested": True, "within_margin": False, "within_2se": False}
        cov = sum(r[2] for r in sel) / n
        by_state = defaultdict(list)
        for r in sel:
            by_state[r[1]].append(r[2])
        se = math.sqrt(sum(sum(h - cov for h in hs) ** 2 for hs in by_state.values())) / n
        dist = max(0.0, 0.70 - cov, cov - 0.90)
        return {"n": n, "coverage_80": round(cov, 4), "se_state_clustered": round(se, 4), "distance_outside_70_90": round(dist, 4),
                "within_margin": dist <= 0.02 + 1e-12, "within_2se": dist <= 2 * se + 1e-12,
                "d191_own_se_beside": {"tolerance": round(se, 4), "within": dist <= se + 1e-12}}

    res = {"all": summary(rows_out)}
    for c in ("rural", "suburban", "urban"):
        res[c] = summary([r for r in rows_out if r[0] == c])
    pos = [r for r in rows_out if r[3]]
    zer = [r for r in rows_out if not r[3]]
    coverage_pass = all(v["within_margin"] and v["within_2se"] for v in res.values())
    rep["score"] = {"window": SCORE_WINDOW, "sims_per_county": E176_SIMS, "seed": E177_SEED,
                    "units": "places wholly inside one state House district (2020 blocks) with a 2020 start-year population",
                    "primary_randomized_pit": res,
                    "reported_not_gated": {"closed_interval_80_units_with_permits": {"n": len(pos), "coverage_80": round(sum(r[4] for r in pos) / len(pos), 4) if pos else None},
                                           "zero_permit_units": {"n": len(zer), "closed_interval_hit_rate": round(sum(r[4] for r in zer) / len(zer), 4) if zer else None,
                                                                 "randomized_pit_hit_rate": round(sum(r[2] for r in zer) / len(zer), 4) if zer else None}},
                    "coverage_rule": "pooled and each class: inside 70-90% or outside by no more than 2 points (D-211 county margin) AND by no more than 2 state-clustered SEs",
                    "coverage_pass": bool(coverage_pass),
                    "d229_and_golden_conditions": "pending: checked on the Pennsylvania bill runs and the goldens after this score (finalize-e177); pass needs all three (validation/experiments.json E-177 rule)"}
    OUT_E177.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


def finalize_e177(runs_dir: str, golden_diff: str) -> dict:
    """E-177 rule parts (2) and (3), once, after the score: the D-229 hard condition on the Pennsylvania bill runs with
    the split applied (SB 1346 <= HB 2186 for p10, p50, p90 in every district), the runs carry E-177 and every county's
    and the state's district sums hold in every draw, and the golden field diff (county and state fields byte-identical).
    Sets score.pass; never sets adopted (adoption is a separate, recorded step)."""
    rep = json.loads(OUT_E177.read_text())
    sc = rep["score"]
    if "pass" in sc:
        raise SystemExit("E-177 already finalized")
    hb = json.loads((Path(runs_dir) / "pa_hb2186/run_42.json").read_text())["district_increments"]
    sb = json.loads((Path(runs_dir) / "pa_sb1346/run_42.json").read_text())["district_increments"]
    exceed = []
    for ch in ("lower", "upper"):
        H = {r["district"]: r for r in hb[ch]}
        for r in sb[ch]:
            b = (r["homes_added_five_year"].get("adu_all_types") or {}).get("homes_added_five_year")
            a = (H[r["district"]]["homes_added_five_year"].get("adu_all_types") or {}).get("homes_added_five_year")
            if a and b:
                exceed += [f"{ch} {r['district']} {q}" for q in ("p10", "p50", "p90") if b[q] > a[q]]
    carries = all((x.get("allocation_uncertainty") or {}).get("experiment") == "E-177" for x in (hb, sb))
    sums = all(all(x["checks"]["districts_sum_to_state_per_draw"].values()) and all(((x.get("allocation_uncertainty") or {}).get("districts_sum_to_county_per_draw") or {"none": False}).values()) for x in (hb, sb))
    gd = json.loads(Path(golden_diff).read_text())
    golden_ok = all(m.get("exit") == 0 for m in gd["modes"].values())
    sc["d229"] = {"runs_dir": runs_dir, "districts_where_sb1346_exceeds_hb2186": exceed, "count": len(exceed), "runs_carry_e177": carries}
    sc["sums_per_draw_ok"] = sums
    sc["golden_county_state_identical"] = golden_ok
    sc["pass"] = bool(sc["coverage_pass"] and not exceed and carries and sums and golden_ok)
    OUT_E177.write_text(json.dumps(rep, indent=1) + "\n")
    return rep


if __name__ == "__main__":
    raise SystemExit(main())
