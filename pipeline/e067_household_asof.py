"""E-067: projected household growth AS OF each back-test origin as a baseline driver (the eligible version of E-066).

What:   fetch   downloads, for every back-test origin, the Census county population estimates by five-year age group
                as published in the vintage public on the origin's information date
                (adapters/national/census_popest_county_asof.py) and the ACS 5-year headship then public
                (adapters/national/census_acs_seq_headship.py), into data/raw_asof/ (git-ignored; cached).
        build   writes outputs/e067/: population_asof.parquet, headship_asof.parquet and household_growth_asof.parquet
                (origin, vintage, acs_vintage, geoid, H), with outputs/e067/provenance.json (URL, bytes, SHA-256 of
                every raw file; the URLs and bundle repacks come from outputs/e067/fetch_log.json, written by fetch). H = log households(V + 5) - log households(V), V the vintage's last estimate year:
                cohort ageing of the vintage's age structure with as-of cohort change ratios (survival and net
                migration in one ratio, the D-062 residual method without a life table), households = population x
                ACS headship by householder age (held constant).
        score   applies the candidate to the production leave-one-origin-out rows (cli/baseline-backtest.ts benchmark
                command with --rows yes --row-decimals 3 --annual-rows) exactly as the E-066 oracle did: p10, p50, p90
                and annual medians scaled by exp(k x H), k one national constant fitted on non-overlapping origins only;
                scores the pre-registered rule (a)/(b)/(c) and writes validation/experiments/e067/result.json with the
                production and E-066 oracle figures beside it.
Why:    Paul (2026-10-16): household growth may enter the baseline only if it reduces the low bias and beats the simple
        benchmarks out of sample. E-066 could not run as of each origin (no pre-2020 county population by age in
        the repo); its oracle used hindsight.
As-of:  information date of origin Y = 1 June of Y+1 (BPS county permits for Y public then; pipeline/retrocast.py
        SERIES). A PEP vintage is public from the 1st of the month after its release month; an ACS release by
        retrocast.acs_vintage. Nothing published after the information date is read.
Usage:  uv run python -m pipeline.e067_household_asof fetch
        uv run python -m pipeline.e067_household_asof build
        uv run python -m pipeline.e067_household_asof score --rows outputs/e067/prod_loo_annual.json \
            --out validation/experiments/e067/result.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import statistics
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import polars as pl

from adapters.national import census_acs_seq_headship as acs_ad
from adapters.national import census_popest_county_asof as pep_ad
from adapters.national.census_acs_seq import STATE_DIRS
from pipeline.e066_household_oracle import BENCH, GRID, clustered_mean, interval_score, log_err, med
from pipeline.http import download, sha256_of
from pipeline.retrocast import acs_vintage

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw_asof"
OUT = ROOT / "outputs/e067"
ORIGINS = (2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019)
PERMITS_PUBLIC_MONTH = 6  # pipeline/retrocast.py SERIES["permits_county_annual"]
H_YEARS = 5
CLIP = (0.8, 1.2)  # annual cohort change ratio bounds (D-062 clips net migration at +/-20% a year)
STATES = sorted(STATE_DIRS)
# five-year age groups (PEP AGEGRP 1-18 -> index 0-17) in each ACS householder band
BAND_GROUPS = {"15_24": [3, 4], "25_34": [5, 6], "35_44": [7, 8], "45_54": [9, 10], "55_59": [11], "60_64": [12],
               "65_74": [13, 14], "75_84": [15, 16], "85_plus": [17]}


def info_date(origin: int) -> dt.date:
    return dt.date(origin + 1, PERMITS_PUBLIC_MONTH, 1)


def pep_public(v: int) -> dt.date:
    y, m = pep_ad.RELEASE[v]
    return dt.date(y + (m == 12), m % 12 + 1, 1)


def pep_vintage(origin: int) -> int:
    d = info_date(origin)
    ok = [v for v in pep_ad.VINTAGES if pep_public(v) <= d]
    if not ok:
        raise SystemExit(f"origin {origin}: no archived vintage public by {d}")
    return max(ok)


def plan() -> list[dict]:
    return [{"origin": o, "info_date": info_date(o).isoformat(), "pep_vintage": pep_vintage(o),
             "pep_public_from": pep_public(pep_vintage(o)).isoformat(), "acs_vintage": acs_vintage(info_date(o))} for o in ORIGINS]


def _valid(path: Path) -> bool:
    """A real data file, not an HTML rejection page saved under the file's name (seen once from www2.census.gov)."""
    if path.suffix == ".zip":
        if not zipfile.is_zipfile(path):
            return False
        with zipfile.ZipFile(path) as z:
            return len(z.namelist()) > 0
    with path.open("rb") as f:
        head = f.read(512)
    if path.name.startswith("g") and path.suffix == ".txt":  # ACS fixed-width geography file
        return head.startswith(b"ACSSF")
    return len(head) > 0 and not head.lstrip().lower().startswith(b"<")


def _get(key: str, planned: list[tuple[str, str]]) -> list[dict]:
    d = RAW / key
    d.mkdir(parents=True, exist_ok=True)
    recs = []
    for url, name in planned:
        dest = d / name
        if dest.exists() and _valid(dest):
            recs.append({"url": url, "file": f"{key}/{name}", "bytes": dest.stat().st_size, "sha256": sha256_of(dest), "cached": True})
            continue
        for attempt in range(4):
            print(f"  fetching {url}", flush=True)
            try:
                r = download(url, dest, timeout_s=600)
            except RuntimeError as exc:
                print(f"  {exc}", flush=True)
                r = None
            if r is not None and dest.exists() and _valid(dest):
                break
            dest.unlink(missing_ok=True)
            time.sleep(30 * (attempt + 1))
        else:
            recs.append(_from_bundle(url, dest, key))
            continue
        recs.append({**r, "url": url, "file": f"{key}/{name}"})
    return recs


def _from_bundle(url: str, dest: Path, key: str) -> dict:
    """A file the server keeps refusing (www2.census.gov returns a 'Request Rejected' page for a few URLs every time,
    e.g. the 2009 Nevada sequence 10 and the 2015 Vermont geography file): take it from the release's per-state bundle
    (.../data/5_year_by_state/{State}_All_Geographies_Not_Tracts_Block_Groups.zip) and store it under the expected name."""
    folder = url.rsplit("/", 3)[-3]
    base = url.split("/data/5_year_seq_by_state/")[0]
    burl = f"{base}/data/5_year_by_state/{folder}_All_Geographies_Not_Tracts_Block_Groups.zip"
    bdest = dest.parent / f"bundle_{folder}.zip"
    if not (bdest.exists() and _valid(bdest)):
        print(f"  fetching {burl} (bundle fallback)", flush=True)
        download(burl, bdest, timeout_s=600)
    member = "e" + dest.name.replace(".zip", ".txt") if dest.suffix == ".zip" else dest.name
    with zipfile.ZipFile(bdest) as zb:
        data = zb.read(member)
    if dest.suffix == ".zip":
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(member, data)
    else:
        dest.write_bytes(data)
    return {"url": url, "file": f"{key}/{dest.name}", "bytes": dest.stat().st_size, "sha256": sha256_of(dest),
            "repacked_from": {"url": burl, "member": member, "sha256": sha256_of(bdest)}}


def fetch() -> list[dict]:
    p = plan()
    recs = []
    for v in sorted({x["pep_vintage"] for x in p}):
        recs += _get(f"popest_cc_{v}", pep_ad.files({"fetch": {"vintage": v}}))
    for v in sorted({x["acs_vintage"] for x in p}):
        src = {"fetch": {"vintage": v, "states": STATES}}
        recs += _get(f"acs5_headship_{v}", [(u, n) for u, n, _ in acs_ad.requests(src)])
        recs += _get(f"acs5_headship_{v}", acs_ad.files_after_lookup(RAW / f"acs5_headship_{v}", src))
    return recs


def solve_ratios(p0: list[float], p1: list[float], n: int) -> list[float]:
    """Annual cohort change ratios r_g (18 groups) such that P_g(t+1) = r_g (0.8 P_g(t) + 0.2 P_{g-1}(t)), run n years
    from p0, reproduces p1 (0-4: P(t+1) = r P(t); 85+: r (P(t) + 0.2 P_80-84(t))); each clipped to CLIP, and the
    clipped path feeds the next group."""
    G = len(p0)
    r = [1.0] * G
    r[0] = min(max((p1[0] / p0[0]) ** (1 / n), CLIP[0]), CLIP[1]) if p0[0] > 0 and p1[0] > 0 else (CLIP[0] if p0[0] > 0 else 1.0)
    prev = [p0[0] * r[0] ** t for t in range(n)]  # path of group g-1, t = 0..n-1

    def run(g: int, rr: float) -> list[float]:
        x, path = p0[g], [p0[g]]
        for t in range(n):
            x = rr * ((x if g == G - 1 else 0.8 * x) + 0.2 * prev[t])
            path.append(x)
        return path

    for g in range(1, G):
        if p0[g] + sum(prev) <= 0:
            r[g] = 1.0
        else:
            lo, hi = 0.3, 3.0
            for _ in range(50):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if run(g, mid)[n] < p1[g] else (lo, mid)
            r[g] = min(max((lo + hi) / 2, CLIP[0]), CLIP[1])
        prev = run(g, r[g])[:n]
    return r


def project(p: list[float], r: list[float], years: int) -> list[list[float]]:
    out, x = [list(p)], list(p)
    for _ in range(years):
        x = [r[0] * x[0]] + [r[g] * (0.8 * x[g] + 0.2 * x[g - 1]) for g in range(1, len(x) - 1)] + [r[-1] * (x[-1] + 0.2 * x[-2])]
        out.append(x)
    return out


def headship_rates(hs: pl.DataFrame) -> pl.DataFrame:
    """geoid x band rate = householders / population, capped at 1; missing or zero-population cells take the state rate."""
    hs = hs.with_columns(state=pl.col("geoid").str.slice(0, 2))
    st = hs.group_by("state", "band").agg(st_rate=(pl.col("householders").sum() / pl.col("population").sum()))
    return (hs.join(st, on=["state", "band"], how="left")
            .with_columns(rate=pl.when(pl.col("householders").is_not_null() & (pl.col("population") > 0))
                          .then(pl.col("householders") / pl.col("population")).otherwise(pl.col("st_rate")))
            .with_columns(rate=pl.min_horizontal(pl.col("rate"), pl.lit(1.0)), filled=pl.col("householders").is_null() | (pl.col("population") <= 0))
            .select("geoid", "band", "rate", "filled"))


def household_growth(pop: pl.DataFrame, rates: pl.DataFrame, base: int, last: int) -> pl.DataFrame:
    """H per county from a population table (geoid, year, agegrp 1-18, population) and headship rates (geoid, band, rate)."""
    n = last - base
    grid: dict[str, dict[int, list[float]]] = defaultdict(lambda: {base: [0.0] * 18, last: [0.0] * 18})
    for g, y, a, v in pop.filter(pl.col("year").is_in([base, last])).select("geoid", "year", "agegrp", "population").iter_rows():
        grid[g][y][a - 1] = float(v)
    rate: dict[str, dict[str, float]] = defaultdict(dict)
    for g, b, x in rates.select("geoid", "band", "rate").iter_rows():
        if x is not None:
            rate[g][b] = x
    recs = []
    for g in sorted(grid):
        p0, p1 = grid[g][base], grid[g][last]
        if sum(p0) <= 0 or sum(p1) <= 0 or len(rate.get(g, {})) < len(BAND_GROUPS):
            continue
        r = solve_ratios(p0, p1, n)
        path = project(p1, r, H_YEARS)
        hh = [sum(rate[g][b] * sum(p[i] for i in gs) for b, gs in BAND_GROUPS.items()) for p in (path[0], path[H_YEARS])]
        if hh[0] > 0 and hh[1] > 0:
            recs.append({"geoid": g, "H": math.log(hh[1] / hh[0]), "ratio_span_years": n,
                         "r_clipped_groups": sum(1 for x in r if x <= CLIP[0] + 1e-9 or x >= CLIP[1] - 1e-9)})
    return pl.DataFrame(recs, schema={"geoid": pl.Utf8, "H": pl.Float64, "ratio_span_years": pl.Int32, "r_clipped_groups": pl.Int32})


def build() -> dict:
    p = plan()
    OUT.mkdir(parents=True, exist_ok=True)
    pops, hss, hs_out, recs = {}, {}, [], []
    for v in sorted({x["pep_vintage"] for x in p}):
        pops[v] = pep_ad.clean(RAW / f"popest_cc_{v}", {"fetch": {"vintage": v}})
    for v in sorted({x["acs_vintage"] for x in p}):
        hs = acs_ad.clean(RAW / f"acs5_headship_{v}", {"fetch": {"vintage": v, "states": STATES}})
        hs_out.append(hs)
        hss[v] = headship_rates(hs)
    pl.concat(list(pops.values())).write_parquet(OUT / "population_asof.parquet")
    pl.concat(hs_out).write_parquet(OUT / "headship_asof.parquet")
    frames = []
    for x in p:
        v, a = x["pep_vintage"], x["acs_vintage"]
        base = max(pep_ad.first_july_year(v), v - H_YEARS)
        g = household_growth(pops[v], hss[a], base, v)
        frames.append(g.with_columns(origin=pl.lit(x["origin"], dtype=pl.Int32), vintage=pl.lit(v, dtype=pl.Int32),
                                     acs_vintage=pl.lit(a, dtype=pl.Int32), ratio_from=pl.lit(base, dtype=pl.Int32)))
        x |= {"ratio_years": f"July {base} -> July {v}", "projected": f"{v} -> {v + H_YEARS}", "counties_with_H": g.height,
              "headship_cells_filled_with_state_rate": int(hss[a]["filled"].sum())}
    out = pl.concat(frames).select("origin", "vintage", "acs_vintage", "ratio_from", "geoid", "H", "ratio_span_years", "r_clipped_groups")
    out.write_parquet(OUT / "household_growth_asof.parquet")
    for d in sorted(RAW.glob("popest_cc_*")) + sorted(RAW.glob("acs5_headship_*")):
        recs += [{"file": f"{d.name}/{f.name}", "bytes": f.stat().st_size, "sha256": sha256_of(f)} for f in sorted(d.iterdir())]
    log = {r["file"]: r for r in json.loads((OUT / "fetch_log.json").read_text())} if (OUT / "fetch_log.json").exists() else {}
    recs = [{**r, **{k: v for k, v in log.get(r["file"], {}).items() if k in ("url", "repacked_from")}} for r in recs]
    for r in recs:  # per-state bundles used for files the server refused (see _from_bundle)
        if r["file"].split("/")[1].startswith("bundle_"):
            v, folder = r["file"].split("/")[0].rsplit("_", 1)[1], r["file"].split("/")[1][7:-4]
            r["url"] = f"{acs_ad.BASE}{v}/data/5_year_by_state/{folder}_All_Geographies_Not_Tracts_Block_Groups.zip"
            r["note"] = "per-state bundle; the refused file in this folder was taken from it"
    prov = {"plan": p, "raw_files": recs, "outputs": {f.name: sha256_of(f) for f in sorted(OUT.glob("*_asof.parquet"))}}
    (OUT / "provenance.json").write_text(json.dumps(prov, indent=1) + "\n")
    print(json.dumps(p, indent=1))
    return prov


def fit_k(a: list[float], m: list[float], h: list[float]) -> float:
    """Grid k minimising mean absolute log error (ties: the smallest k), as pipeline/e066_household_oracle.fit_k."""
    df = pl.DataFrame({"a": a, "m": m, "h": h})
    best, best_k = math.inf, 0.0
    for k in GRID:
        s = df.select(((pl.col("a") + 1).log() - (pl.col("m") * (pl.col("h") * k).exp() + 1).log()).abs().sum()).item()
        if s < best - 1e-9:
            best, best_k = s, k
    return best_k


def score(rows_file: str, out_file: str, reps: int = 2000) -> dict:
    src = json.loads(Path(rows_file).read_text())
    rows = src["rows"]
    hg = pl.read_parquet(OUT / "household_growth_asof.parquet")
    Hmap = {(o, g): h for o, g, h in zip(hg["origin"], hg["geoid"], hg["H"])}
    hrow = [Hmap.get((r["o"], r["g"])) for r in rows]
    missing = defaultdict(int)
    for r, h in zip(rows, hrow):
        if h is None:
            missing[r["o"]] += 1
    hv = [h if h is not None else 0.0 for h in hrow]
    origins = sorted({r["o"] for r in rows})
    pools = {o: [p for p in origins if abs(p - o) >= H_YEARS] for o in origins}

    def sub(o: int | None) -> tuple[list[float], list[float], list[float]]:
        keep = [i for i, r in enumerate(rows) if o is None or r["o"] in pools[o]]
        return [float(rows[i]["a"]) for i in keep], [float(rows[i]["m"]) for i in keep], [hv[i] for i in keep]

    ks = {o: fit_k(*sub(o)) for o in origins}
    k_all = fit_k(*sub(None))

    cand = []
    for r, h in zip(rows, hv):
        f = math.exp(ks[r["o"]] * h)
        cand.append({**r, "m": r["m"] * f, "p10": r["p10"] * f, "p90": r["p90"] * f, "ym": [y * f for y in r["ym"]]})
    st = [r["s"] for r in rows]
    e_prod = [log_err(r["a"], r["m"]) for r in rows]
    e_cand = [log_err(r["a"], r["m"]) for r in cand]

    def table(rs: list[dict], e: list[float]) -> dict:
        return {"mean_abs_log_error": round(statistics.fmean(abs(x) for x in e), 4), "bias_median_signed": round(med(e), 4),
                "interval_score_80": round(statistics.fmean(interval_score(r["a"], r["p10"], r["p90"]) for r in rs), 4),
                "coverage_80": round(statistics.fmean(1 if r["p10"] <= r["a"] <= r["p90"] else 0 for r in rs), 4)}

    vs = {}
    for label, rs in (("production", rows), ("e067", cand)):
        vs[label] = {}
        for b in BENCH:
            cm = clustered_mean([abs(log_err(r["a"], r[b])) - abs(log_err(r["a"], r["m"])) for r in rs], st)
            cm["beats_by_more_than_one_se"] = cm["mean"] > cm["se_clustered_by_state"]
            vs[label][b] = cm
    by_state = defaultdict(list)
    for i, s in enumerate(st):
        by_state[s].append(i)
    keys = sorted(by_state)
    rng = random.Random(66)
    red = []
    for _ in range(reps):
        idx = [i for _k in keys for i in by_state[keys[rng.randrange(len(keys))]]]
        red.append(abs(med(e_prod[i] for i in idx)) - abs(med(e_cand[i] for i in idx)))
    red.sort()
    point = abs(med(e_prod)) - abs(med(e_cand))
    se_red = statistics.stdev(red)
    crit_a = {"reduction": round(point, 4), "bootstrap_se": round(se_red, 4),
              "bootstrap_ci95": [round(red[int(0.025 * reps)], 4), round(red[int(0.975 * reps) - 1], 4)], "passes": point > se_red}
    crit_b = {b: vs["e067"][b]["beats_by_more_than_one_se"] for b in BENCH}
    d_is = [interval_score(c["a"], c["p10"], c["p90"]) - interval_score(r["a"], r["p10"], r["p90"]) for r, c in zip(rows, cand)]
    is_cm = clustered_mean(d_is, st)
    crit_c = {**is_cm, "passes": is_cm["mean"] <= is_cm["se_clustered_by_state"]}
    d_mae = [abs(c) - abs(p) for p, c in zip(e_prod, e_cand)]
    d_cov = [(1 if c["p10"] <= c["a"] <= c["p90"] else 0) - (1 if r["p10"] <= r["a"] <= r["p90"] else 0) for r, c in zip(rows, cand)]

    def bias_cuts(rs: list[dict]) -> dict:
        hz, th, five, org = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
        for r in rs:
            for h in range(H_YEARS):
                e = log_err(r["ya"][h], r["ym"][h])
                hz[h + 1].append(e)
                th[(r["t"], h + 1)].append(e)
            five[r["t"]].append(log_err(r["a"], r["m"]))
            org[r["o"]].append(log_err(r["a"], r["m"]))
        return {"by_horizon_year_annual": {h: round(med(v), 3) for h, v in sorted(hz.items())},
                "by_type_horizon_year_annual": {t: {h: round(med(th[(t, h)]), 3) for h in range(1, 6)} for t in ("rural", "suburban", "urban")},
                "by_type_five_year_total": {t: round(med(v), 3) for t, v in sorted(five.items())},
                "by_origin": {o: round(med(v), 3) for o, v in sorted(org.items())}}

    oracle_file = ROOT / "validation/experiments/e066/oracle_result.json"
    oracle = json.loads(oracle_file.read_text())
    prod_tab = table(rows, e_prod)
    # census (oracle) H beside the as-of H: how much of the hindsight signal the as-of projection carries
    occ = pl.read_parquet(ROOT / "data/processed/decennial_occupancy_county.parquet").pivot(on="year", index="geoid", values="occupied")
    Hc = {g: 0.5 * math.log(b / a) for g, a, b in zip(occ["geoid"], occ["2010"], occ["2020"]) if a and b and a > 0 and b > 0}
    pair = [(h, Hc[r["g"]]) for r, h in zip(rows, hrow) if h is not None and r["g"] in Hc]
    corr = statistics.correlation([x for x, _ in pair], [y for _, y in pair]) if len(pair) > 2 else math.nan
    corr_o = {}
    for o in origins:
        po = [(h, Hc[r["g"]]) for r, h in zip(rows, hrow) if r["o"] == o and h is not None and r["g"] in Hc]
        corr_o[o] = round(statistics.correlation([x for x, _ in po], [y for _, y in po]), 3)
    out = {
        "description": "E-067: production leave-one-origin-out rows scaled by exp(k x H), H = projected five-year log household change AS OF each origin (Census county population by age as published in the vintage public on the origin's information date; ACS 5-year headship then public); k fitted leave-one-origin-out (E-066 form).",
        "rows_file": rows_file, "rows_settings_calibration": src["settings"].get("calibration"), "sealed_excluded": src["settings"].get("sealed_excluded"),
        "plan": json.loads((OUT / "provenance.json").read_text())["plan"],
        "household_growth_table_sha256": sha256_of(OUT / "household_growth_asof.parquet"),
        "rows": len(rows), "rows_without_H_set_to_0": dict(sorted(missing.items())),
        "H_quantiles_p10_p50_p90": [round(x, 4) for x in statistics.quantiles([h for h in hrow if h is not None], n=10)[::4]],
        "H_by_origin_median": {o: round(statistics.median(h for r, h in zip(rows, hrow) if r["o"] == o and h is not None), 4) for o in origins},
        "corr_asof_H_vs_census_H_rows": round(corr, 3), "corr_asof_H_vs_census_H_by_origin": corr_o,
        "k_by_scored_origin": {o: {"k": ks[o], "fit_origins": pools[o]} for o in origins},
        "k_all_origins_pooled": k_all,
        "production": prod_tab, "e067": table(cand, e_cand),
        "oracle_e066": oracle["oracle"],
        "production_reproduces_e066": prod_tab == oracle["production"],
        "benchmarks_mean_abs_log_error": {b: round(statistics.fmean(abs(log_err(r["a"], r[b])) for r in rows), 4) for b in BENCH},
        "benchmark_minus_forecaster_mae": {**vs, "oracle_e066": oracle["benchmark_minus_forecaster_mae"]["oracle"]},
        "paired_e067_minus_production": {"abs_log_error": clustered_mean(d_mae, st), "interval_score_80": is_cm, "coverage_80": clustered_mean(d_cov, st)},
        "rule": {"a_bias_reduction": crit_a, "b_beats_each_benchmark_by_one_se": crit_b, "c_interval_score_not_worse_than_one_se": crit_c,
                 "all_hold": crit_a["passes"] and all(crit_b.values()) and crit_c["passes"]},
        "bias_production": bias_cuts(rows), "bias_e067": bias_cuts(cand), "bias_oracle_e066": oracle["bias_oracle"],
    }
    Path(out_file).parent.mkdir(parents=True, exist_ok=True)
    Path(out_file).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: out[k] for k in ("k_by_scored_origin", "k_all_origins_pooled", "production", "e067", "oracle_e066", "rule", "corr_asof_H_vs_census_H_rows")}, indent=1))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    sub.add_parser("fetch")
    sub.add_parser("build")
    s = sub.add_parser("score")
    s.add_argument("--rows", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--reps", type=int, default=2000)
    a = ap.parse_args()
    if a.cmd == "plan":
        print(json.dumps(plan(), indent=1))
    elif a.cmd == "fetch":
        recs = fetch()
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "fetch_log.json").write_text(json.dumps(recs, indent=1) + "\n")
        print(f"{len(recs)} files ({sum(1 for r in recs if not r.get('cached'))} downloaded)")
    elif a.cmd == "build":
        build()
    else:
        score(a.rows, a.out, a.reps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
