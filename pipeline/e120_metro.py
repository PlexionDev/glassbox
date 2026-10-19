"""E-120 (D-154): metro-first baseline structure: diagnosis, delineations, scoring and gates.

What:   fetch     downloads the OMB metropolitan delineations as published (adapters/national/census_cbsa_delineation.py)
                  into data/raw_asof/e120_cbsa/ (git-ignored, cached) and writes
                  validation/experiments/e120/delineations.json (metro county -> CBSA per vintage, the vintage each
                  back-test origin uses, and the production vintage) with each file's URL, bytes and SHA-256.
        diagnose  decomposes the production back-test's county errors (five-year totals, log((a + 1) / (m + 1)),
                  start years 2005-2019, sealed county-years dropped at load) into a state x start-year part, a metro
                  part within it and a county part, with each start year's own delineation (non-metro counties are
                  their state's remainder group) -> validation/experiments/e120/diagnosis.json.
        score     back-test runs, production and candidate, start years 2005-2019 (same data and folds: early permits,
                  widths leave-one-origin-out from validation/baseline_backtest.json, sealed county-years dropped at
                  load), with humming cells (coverage at 10-90%) and row quantiles; the candidate also writes its
                  all-origin pools validation/experiments/e120/pools.json (production values if adopted).
        retro     the six scored tuning cases as of their dates, today's code without (C0) and with the candidate.
        headlines PA and NH production runs, before and candidate.
        humming   `make humming` into outputs/e120/humming_{before,after}/: after = with the candidate's benchmark
                  table, humming rows and cycle-bias rows swapped in for the run, then restored.
        gates     the pre-registered rule (E-120 entry of validation/experiments.json) -> validation/experiments/e120/result.json.
Why:    Paul (2026-10-17): "forecast at metro/state level first, then allocate to counties by their recent shares, so
        shared metro cycles are captured. (Structural, test first.)" The diagnosis says how much error a metro level
        could hold before any candidate is built.
Usage:  uv run python -m pipeline.e120_metro fetch
        uv run python -m pipeline.e120_metro diagnose [--rows outputs/e120/<production back-test with rows>]
        uv run python -m pipeline.e120_metro score | retro | headlines | humming | gates
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics as st
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from adapters.national import census_cbsa_delineation as delin
from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw_asof/e120_cbsa"
OUT = ROOT / "outputs/e120"
VAL = ROOT / "validation/experiments/e120"
DELIN = VAL / "delineations.json"
ORIGINS = list(range(2005, 2020))
BUST = list(range(2005, 2010))
EXPANSION = list(range(2010, 2020))
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
PRODUCTION_VINTAGE = "2023-07"


def cmd_fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    files, maps = [], {}
    for v, (y, m, kind, url, name) in delin.VINTAGES.items():
        dest = RAW / name
        rec = {"url": url, "file": name, "cached": dest.exists()} if dest.exists() else download(url, dest, timeout_s=300) | {"file": name, "cached": False}
        rec.update({"bytes": dest.stat().st_size, "sha256": sha256_of(dest), "vintage": v, "omb_bulletin": f"{y}-{m:02d}", "format": kind})
        files.append(rec)
        maps[v] = dict(sorted(delin.parse(v, dest).items()))
        print(v, len(maps[v]), "metro counties", len(set(maps[v].values())), "metro areas")
    doc = {
        "description": "OMB metropolitan statistical area delineations as published (metro counties -> CBSA code), for E-120. Micropolitan and outside-CBSA counties are not listed: they are their state's non-metro remainder group.",
        "source": "U.S. Census Bureau (OMB delineations): metro-micro reference files (2005-2009 list4.txt, metropolitan areas) and Population Estimates CBSA totals files (2013 onward); public domain, 17 U.S.C. 105; https://www.census.gov/about/policies/open-gov/open-data.html",
        "real_time_rule": "a back-test start year uses the latest vintage whose OMB bulletin was out by December 31 of that year",
        "origin_vintage": {str(o): delin.vintage_for_origin(o) for o in range(2005, 2026)},
        "production_vintage": PRODUCTION_VINTAGE,
        "files": files,
        "vintages": maps,
    }
    VAL.mkdir(parents=True, exist_ok=True)
    DELIN.write_text(json.dumps(doc, indent=0, sort_keys=False) + "\n")


def load_delineations() -> dict:
    return json.loads(DELIN.read_text())


def group_of(geoid: str, state: str, cbsa: dict[str, str]) -> str:
    """The aggregate a county belongs to: its metro area's part inside its state, else the state's remainder."""
    c = cbsa.get(geoid)
    return f"M{c}|{state}" if c else f"R|{state}"


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def nested_components(rows: list[dict]) -> dict:
    """Method-of-moments variance components for a nested design state-origin > group > county (unbalanced ANOVA).

    Returns the three components (state-origin, metro-within-state-origin, county), their shares, and counts."""
    by_so: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        by_so[(r["s"], r["o"])].append(r)
    N = len(rows)
    grand = sum(r["e"] for r in rows) / N
    ss_a = ss_b = ss_w = 0.0
    a_lev = b_lev = 0
    k1 = k2 = k3 = 0.0  # coefficients of the expected mean squares
    sum_nij2_over_ni = 0.0
    sum_ni2 = 0.0
    sum_nij2 = 0.0
    for key, rs in by_so.items():
        ni = len(rs)
        mi = sum(r["e"] for r in rs) / ni
        ss_a += ni * (mi - grand) ** 2
        a_lev += 1
        sum_ni2 += ni * ni
        gs: dict[str, list[float]] = defaultdict(list)
        for r in rs:
            gs[r["grp"]].append(r["e"])
        tmp = 0.0
        for g, es in gs.items():
            nij = len(es)
            mij = sum(es) / nij
            ss_b += nij * (mij - mi) ** 2
            ss_w += sum((x - mij) ** 2 for x in es)
            b_lev += 1
            tmp += nij * nij
            sum_nij2 += nij * nij
        sum_nij2_over_ni += tmp / ni
    df_a, df_b, df_w = a_lev - 1, b_lev - a_lev, N - b_lev
    ms_a, ms_b, ms_w = ss_a / df_a, ss_b / df_b, ss_w / df_w
    # Expected mean squares (Searle, Casella & McCulloch 1992, unbalanced 2-stage nested):
    #   E[MS_w] = s2_c;  E[MS_b] = s2_c + k1 s2_m;  E[MS_a] = s2_c + k2 s2_m + k3 s2_s
    k1 = (N - sum_nij2_over_ni) / df_b
    k2 = (sum_nij2_over_ni - sum_nij2 / N) / df_a
    k3 = (N - sum_ni2 / N) / df_a
    s2_c = ms_w
    raw_m = (ms_b - ms_w) / k1
    s2_m = max(0.0, raw_m)
    s2_s = max(0.0, (ms_a - ms_w - k2 * s2_m) / k3)
    tot = s2_c + s2_m + s2_s
    return {"n_rows": N, "state_origin_groups": a_lev, "metro_groups": b_lev,
            "variance": {"state_origin": round(s2_s, 4), "metro_within_state_origin": round(s2_m, 4), "county": round(s2_c, 4), "total": round(tot, 4),
                         "metro_within_state_origin_untruncated": round(raw_m, 4)},
            "share": {"state_origin": round(s2_s / tot, 3), "metro_within_state_origin": round(s2_m / tot, 3), "county": round(s2_c / tot, 3)}}


def residual_cbsa_component(rows: list[dict]) -> dict:
    """Whole-CBSA (across state lines) shared part of the errors left after each state x start-year mean is removed:
    one-way random-effects component of CBSA x start-year groups on the residuals of metro counties."""
    so_mean: dict[tuple, float] = {}
    by_so: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        by_so[(r["s"], r["o"])].append(r["e"])
    for k, es in by_so.items():
        so_mean[k] = sum(es) / len(es)
    gs: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        if r["cbsa"]:
            gs[(r["cbsa"], r["o"])].append(r["e"] - so_mean[(r["s"], r["o"])])
    xs = [x for es in gs.values() for x in es]
    N, G = len(xs), len(gs)
    gm = sum(xs) / N
    ss_b = sum(len(es) * (sum(es) / len(es) - gm) ** 2 for es in gs.values())
    ss_w = sum(sum((x - sum(es) / len(es)) ** 2 for x in es) for es in gs.values())
    ms_b, ms_w = ss_b / (G - 1), ss_w / (N - G)
    n0 = (N - sum(len(es) ** 2 for es in gs.values()) / N) / (G - 1)
    s2 = max(0.0, (ms_b - ms_w) / n0)
    return {"n_metro_county_rows": N, "cbsa_origin_groups": G, "cross_state_groups": sum(1 for (c, o), es in gs.items() if len({r["s"] for r in rows if r["cbsa"] == c and r["o"] == o}) > 1),
            "variance_cbsa": round(s2, 4), "variance_within": round(ms_w, 4), "share_of_residual": round(s2 / (s2 + ms_w), 3)}


def group_bias(rows: list[dict]) -> dict:
    """Median of metro-group mean errors relative to their state x start-year mean (the metro part's bias)."""
    so: dict[tuple, list[float]] = defaultdict(list)
    gp: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        so[(r["s"], r["o"])].append(r["e"])
        gp[(r["grp"], r["o"])].append(r["e"])
    dev = [sum(es) / len(es) - st.mean(so[(g.split("|")[1], o)]) for (g, o), es in gp.items() if g.startswith("M")]
    rem = [sum(es) / len(es) - st.mean(so[(g.split("|")[1], o)]) for (g, o), es in gp.items() if g.startswith("R")]
    return {"metro_groups_median_deviation": round(st.median(dev), 4), "metro_groups_mean_abs_deviation": round(st.mean(abs(x) for x in dev), 4),
            "remainder_groups_median_deviation": round(st.median(rem), 4), "n_metro_group_origins": len(dev), "n_remainder_group_origins": len(rem)}


def aggregate_vs_sum(rows: list[dict]) -> dict:
    """How much a group's own error differs from its counties' typical error: the group-level log error of the summed
    model medians against the summed actuals, and the share of group-level error variance across groups."""
    gp: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        gp[(r["grp"], r["o"], r["s"])].append(r)
    e_grp = []
    for (g, o, s), rs in gp.items():
        e_grp.append({"g": g, "o": o, "s": s, "e": le(sum(r["a"] for r in rs), sum(r["m"] for r in rs)), "n": len(rs)})
    so: dict[tuple, list[float]] = defaultdict(list)
    for x in e_grp:
        so[(x["s"], x["o"])].append(x["e"])
    within = [x["e"] - st.mean(so[(x["s"], x["o"])]) for x in e_grp]
    return {"groups": len(e_grp), "group_level_median_error": round(st.median(x["e"] for x in e_grp), 4),
            "group_level_sd": round(st.pstdev(x["e"] for x in e_grp), 4), "group_level_sd_within_state_origin": round(st.pstdev(within), 4)}


def pairwise_icc(rows: list[dict]) -> dict:
    """Intra-group correlation of within-state x start-year residuals: mean product over county pairs in the same group
    divided by the mean squared residual (robust to unequal noise across groups; no truncation). Metro groups,
    remainder groups, and, as a placebo, pairs of counties in DIFFERENT metro groups of the same state x start-year."""
    so: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        so[(r["s"], r["o"])].append(r["e"])
    mean = {k: sum(v) / len(v) for k, v in so.items()}
    res = [(r, r["e"] - mean[(r["s"], r["o"])]) for r in rows]
    mq = {k: [x * x for r, x in res if r["grp"].startswith(k)] for k in ("M", "R")}
    msq = {k: sum(v) / len(v) for k, v in mq.items() if v}
    gp: dict[tuple, list[float]] = defaultdict(list)
    so_metro: dict[tuple, list[tuple[str, float]]] = defaultdict(list)
    for r, x in res:
        gp[(r["grp"], r["o"])].append(x)
        if r["grp"].startswith("M"):
            so_metro[(r["s"], r["o"])].append((r["grp"], x))
    out = {}
    for kind in ("M", "R"):
        num = n = 0.0
        for (g, o), xs in gp.items():
            if g.startswith(kind) and len(xs) > 1:
                t = sum(xs)
                num += (t * t - sum(x * x for x in xs)) / 2
                n += len(xs) * (len(xs) - 1) / 2
        out["metro" if kind == "M" else "remainder"] = {"icc": round(num / n / msq[kind], 4) if n else None, "pairs": int(n)}
    num = n = 0.0
    for k, gx in so_metro.items():
        t, tq = sum(x for _, x in gx), sum(x * x for _, x in gx)
        byg: dict[str, list[float]] = defaultdict(list)
        for g, x in gx:
            byg[g].append(x)
        same = sum((sum(v) ** 2 - sum(x * x for x in v)) / 2 for v in byg.values())
        allp = (t * t - tq) / 2
        num += allp - same
        m = len(gx)
        n += m * (m - 1) / 2 - sum(len(v) * (len(v) - 1) / 2 for v in byg.values())
    out["placebo_different_metros_same_state"] = {"icc": round(num / n / msq["M"], 4) if n else None, "pairs": int(n)}
    out["note"] = "mean residual product over pairs / mean squared residual of the counties of that kind (metro or remainder)"
    return out


def bias_parts(rows: list[dict]) -> dict:
    """Pooled median error and the medians of its state x start-year part and of the residual within it."""
    so: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        so[(r["s"], r["o"])].append(r["e"])
    mean = {k: sum(v) / len(v) for k, v in so.items()}
    return {"pooled_median": round(st.median(r["e"] for r in rows), 4),
            "state_origin_mean_median": round(st.median(mean.values()), 4),
            "within_state_origin_residual_median": round(st.median(r["e"] - mean[(r["s"], r["o"])] for r in rows), 4)}


def bootstrap_shares(rows: list[dict], reps: int = 200, seed: int = 120) -> dict:
    by_s: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_s[r["s"]].append(r)
    states = sorted(by_s)
    rng = random.Random(seed)
    out = defaultdict(list)
    for b in range(reps):
        sample = []
        for k, s in enumerate(rng.choice(states) for _ in states):
            sample += [r | {"s": f"{s}#{k}", "grp": f"{r['grp']}#{k}"} for r in by_s[s]]
        sh = nested_components(sample)["share"]
        for kk, v in sh.items():
            out[kk].append(v)
    q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))]
    return {k: [round(q(v, 0.025), 3), round(q(v, 0.975), 3)] for k, v in out.items()}


def cmd_diagnose(rows_file: str | None) -> None:
    d = load_delineations()
    if rows_file:
        path = ROOT / rows_file
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        path = OUT / "bt_prod_pre117.json"
        cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, ORIGINS)), "--early-permits", EP, "--calibrate-from", CAL,
               "--loo", "--rows", "yes", "--row-decimals", "3", "--row-quantiles", "--anchor-rows", "--statewide-pairs", "--out", str(path.relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(p.stderr[-3000:])
    raw = path.read_bytes()
    bt = json.loads(raw)
    s = bt["settings"]
    if s.get("origins") != ORIGINS or not (s.get("sealed_excluded") or {}).get("county_years_dropped") or "leave-one-origin-out" not in (s.get("calibration") or {}).get("mode", ""):
        raise SystemExit(f"{path}: not a production back-test on start years 2005-2019 with sealed county-years dropped and leave-one-origin-out widths")
    rows = []
    for r in bt["rows"]:
        cb = d["vintages"][d["origin_vintage"][str(r["o"])]]
        c = cb.get(r["g"])
        rows.append({"o": r["o"], "s": r["s"], "g": r["g"], "t": r["t"], "a": r["a"], "m": r["m"], "e": le(r["a"], r["m"]),
                     "cbsa": c, "grp": group_of(r["g"], r["s"], cb)})
    sets = {"all_2005_2019": ORIGINS, "bust_2005_2009": BUST, "expansion_2010_2019": EXPANSION}
    res: dict = {}
    for name, os_ in sets.items():
        sub = [r for r in rows if r["o"] in os_]
        res[name] = {"nested": nested_components(sub), "pairwise_icc_within_state_origin": pairwise_icc(sub), "metro_counties_only": nested_components([r for r in sub if r["cbsa"]]),
                     "whole_cbsa_after_state_origin": residual_cbsa_component(sub), "group_bias": group_bias(sub),
                     "group_level_errors": aggregate_vs_sum(sub),
                     "bias": bias_parts(sub)}
    res["all_2005_2019"]["nested_share_ci95_state_bootstrap"] = bootstrap_shares(rows)
    by_origin = {}
    for o in ORIGINS:
        sub = [r for r in rows if r["o"] == o]
        by_origin[o] = {"vintage": d["origin_vintage"][str(o)], "share": nested_components(sub)["share"], "n": len(sub),
                        "metro_county_rows": sum(1 for r in sub if r["cbsa"])}
    n_metro = sum(1 for r in rows if r["cbsa"])
    doc = {
        "id": "E-120", "decision": "D-154", "stage": "diagnosis (committed before the pre-registration)",
        "question": "How much of the county back-test error is shared at metro (CBSA) level, at state level, and county-idiosyncratic, start years 2005-2019?",
        "command": "node cli/baseline-backtest.ts --origins 2005,...,2019 --early-permits " + EP + " --calibrate-from " + CAL + " --loo --rows yes --row-decimals 3 --row-quantiles --anchor-rows --statewide-pairs --out <rows file>",
        "rows_file": str(path.relative_to(ROOT)), "rows_file_sha256": __import__("hashlib").sha256(raw).hexdigest(),
        "error": "log((actual + 1) / (model median + 1)), five-year county totals, production baseline at b527102 (before E-117), widths leave-one-origin-out; + = model too low",
        "groups": "metro group = a metropolitan statistical area's counties inside one state (delineation of each start year, real time); remainder = the state's non-metro counties (micropolitan and outside any CBSA)",
        "method": "method-of-moments variance components, nested state x start-year > group > county (unbalanced; Searle, Casella & McCulloch 1992); whole-CBSA component across state lines on the residuals after state x start-year means; state-block bootstrap (200 resamples) for the shares",
        "rows": len(rows), "metro_county_rows": n_metro, "sealed": s.get("sealed_excluded"),
        "results": res, "by_origin": by_origin,
    }
    a, b, x = (res[k] for k in ("all_2005_2019", "bust_2005_2009", "expansion_2010_2019"))
    doc["summary"] = {
        "all_counties_share_of_error_variance": a["nested"]["share"],
        "metro_counties_share_of_error_variance": {k: v["metro_counties_only"]["share"] for k, v in res.items()},
        "metro_pair_correlation_within_state_origin": {k: v["pairwise_icc_within_state_origin"]["metro"]["icc"] for k, v in res.items()},
        "placebo_pairs_in_different_metros": {k: v["pairwise_icc_within_state_origin"]["placebo_different_metros_same_state"]["icc"] for k, v in res.items()},
        "whole_cbsa_share_of_residual_across_state_lines": {k: v["whole_cbsa_after_state_origin"]["share_of_residual"] for k, v in res.items()},
        "bias": {k: v["bias"] for k, v in res.items()},
        "reading": ("The bias is shared at state x start-year level (its median equals the pooled bias in each phase; residuals within "
                    "state x start-year have a median near 0). Across all counties the metro part of the error variance is zero by "
                    "the nested estimate (remainder counties' noise dominates); among metro counties it is small next to the state part "
                    f"(full {a['metro_counties_only']['share']['metro_within_state_origin']}, bust {b['metro_counties_only']['share']['metro_within_state_origin']}, "
                    f"expansion {x['metro_counties_only']['share']['metro_within_state_origin']} against state {a['metro_counties_only']['share']['state_origin']}), though "
                    "metro counties' residuals do move together (pair correlation well above the different-metro placebo). Most error is "
                    "county-idiosyncratic. A metro-first structure can therefore change the noise and the shares, but not the shared "
                    "state x start-year level behind the cycle bias."),
    }
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "diagnosis.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps({k: {kk: v[kk] for kk in ("nested", "metro_counties_only", "pairwise_icc_within_state_origin", "whole_cbsa_after_state_origin", "group_bias", "group_level_errors", "bias")} for k, v in res.items()}, indent=1))
    print(json.dumps(res["all_2005_2019"]["nested_share_ci95_state_bootstrap"]))
    print(json.dumps({o: v["share"] for o, v in by_origin.items()}))


# ----------------------------------------------------------------------------------------------- E-120 candidate run

NAME = "E120"
CONFIG = "validation/experiments/e120/config.json"
POOLS = "validation/experiments/e120/pools.json"
TYPES = ["rural", "suburban", "urban"]
CASES = ["ca_adu_2017", "mpls_2040_2019", "nh_adu_2017", "houston_lot_size_2013", "portland_rip_2020", "austin_home_2023"]
SEALED_NEVER = {"grand_rapids_housing_now_2018", "raleigh_missing_middle_2021", "spokane_boca_2022"}
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
# Gate tolerances (fixed in the pre-registration).
TOL_BIAS_TYPE = 0.02
TOL_COVERAGE = 0.02
TOL_RETRO = 1.05
TOL_DOWNTURN = 0.05


def _bt(origins: list[int], out: Path, extra: list[str], humming: Path | None = None) -> None:
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", EP, "--calibrate-from", CAL, "--loo",
           "--rows", "yes", "--row-decimals", "3", "--row-quantiles", "--statewide-pairs", "--out", str(out.relative_to(ROOT)), *extra]
    if humming:
        cmd += ["--humming-rows", str(humming.relative_to(ROOT))]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"back-test failed: {' '.join(cmd)}\n{p.stderr[-3000:]}")


def cmd_score() -> None:
    from concurrent.futures import ThreadPoolExecutor
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [("prod", []), (NAME, ["--metro-first", CONFIG, "--write-metro-pools", POOLS])]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(lambda j: _bt(ORIGINS, OUT / f"bt_{j[0]}.json", j[1], OUT / f"hum_{j[0]}.json"), jobs))


def _retro_one(case_id: str, name: str) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in CASES and case_id not in SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / name / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if name == NAME:
        cmd += ["--baseline-metro", POOLS]
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {name}: run failed\n{p.stderr or p.stdout}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = float(json.loads((ROOT / f"validation/retrocasts/{case_id}/score.json").read_text())["actual"])  # no outcome loaded again
    return {"case": case_id, "candidate": name, "q": {k: q[k] for k in ("p10", "p50", "p90")}, "actual": y, "interval_score": round(interval_score(q, y), 1),
            "is_over_actual": round(interval_score(q, y) / y, 4), "log_error": round(math.log((y + 1) / (q["p50"] + 1)), 4),
            "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"]}


def cmd_retro() -> None:
    # D-206 (G0 item 4, E-157): the metro pools hold every back-test origin 2010-2019 (outcomes to 2024), so this as-of
    # leg read outcomes after each case's cutoff. cli/run.ts now refuses --baseline-metro with --as-of. E-120 was
    # rejected, so the leak favoured the candidate and the rejection stands; the committed retro.json is kept as scored.
    raise SystemExit("e120 retro leg: blocked by D-206 (all-origin metro pools in as-of runs read post-cutoff outcomes); E-120 stays rejected")
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: _retro_one(*j), [(c, n) for n in ["C0", NAME] for c in CASES]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_headlines() -> None:
    from concurrent.futures import ThreadPoolExecutor
    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e120/headline_{name}"]
        if name == NAME:
            cmd += ["--baseline-metro", POOLS]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(p.stderr)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in ["42", "33"]]))


SWAP = ["validation/baseline_benchmarks.json", "validation/baseline_humming_rows.json", "validation/baseline_cycle_bias.json"]


def cmd_humming() -> None:
    """Humming scorecard before (committed inputs) and after (the candidate's back-test files swapped in, then restored)."""
    OUT.mkdir(parents=True, exist_ok=True)
    def hum(dest: str) -> None:
        p = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.humming", "--out-dir", dest], cwd=ROOT, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(p.stderr[-3000:])
    hum("outputs/e120/humming_before")
    # The candidate's files, by the commands that wrote the committed ones (cli/baseline-backtest.ts header; pipeline/cycle_bias.py).
    bench, hrows, cyc_rows = OUT / "cand_baseline_benchmarks.json", OUT / "cand_baseline_humming_rows.json", OUT / "cand_cycle_rows.json"
    common = ["--early-permits", EP, "--exclude-sealed", "--calibrate-from", CAL, "--loo", "--metro-first", CONFIG]
    for cmd in (["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, E058)), *common, "--rows", "no", "--out", str(bench.relative_to(ROOT)), "--humming-rows", str(hrows.relative_to(ROOT))],
                ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, range(2005, 2021))), *common, "--rows", "yes", "--row-decimals", "6", "--out", str(cyc_rows.relative_to(ROOT))]):
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(p.stderr[-3000:])
    import signal
    saved = {f: (ROOT / f).read_bytes() for f in SWAP}
    backup = OUT / "swap_backup"
    backup.mkdir(parents=True, exist_ok=True)
    for f, b in saved.items():
        (backup / Path(f).name).write_bytes(b)  # restore by hand from here if the process is killed
    def restore(*_a) -> None:
        for f, b in saved.items():
            (ROOT / f).write_bytes(b)
        raise SystemExit("humming: interrupted; committed validation files restored")
    prev = signal.signal(signal.SIGTERM, restore)
    try:
        (ROOT / SWAP[0]).write_bytes(bench.read_bytes())
        h = json.loads(hrows.read_text())
        h["main_output"] = SWAP[0]  # the swapped-in table is the file the rows were written with (same bytes)
        (ROOT / SWAP[1]).write_text(json.dumps(h) + "\n")
        p = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.cycle_bias", "--rows", str(cyc_rows.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(p.stderr[-3000:] + p.stdout[-2000:])
        hum("outputs/e120/humming_after")
        for f in SWAP:
            (OUT / "humming_after" / Path(f).name).write_bytes((ROOT / f).read_bytes())
    finally:
        signal.signal(signal.SIGTERM, prev)
        for f, b in saved.items():
            (ROOT / f).write_bytes(b)
    if subprocess.run(["git", "diff", "--quiet", "--", *SWAP], cwd=ROOT).returncode:
        raise SystemExit(f"humming: {SWAP} differ from the commit after the swap; restore from {backup}")


def clustered(d: list[float], g: list[str]) -> tuple[float, float]:
    n = len(d)
    m = sum(d) / n
    sums: dict[str, float] = defaultdict(float)
    for x, k in zip(d, g):
        sums[k] += x - m
    G = len(sums)
    return m, math.sqrt(G / (G - 1) * sum(v * v for v in sums.values())) / n


def bias_reduction(prod: list[dict], new: list[dict], reps: int = 2000, seed: int = 105) -> dict:
    """|median signed error| reduction, production minus candidate; SE = SD over state-block bootstrap resamples."""
    key = lambda r: (r["o"], r["g"])
    nb = {key(r): r for r in new}
    pairs = [(le(r["a"], r["m"]), le(nb[key(r)]["a"], nb[key(r)]["m"]), r["s"]) for r in prod if key(r) in nb]
    red = lambda ps: abs(st.median(p[0] for p in ps)) - abs(st.median(p[1] for p in ps))
    by_s: dict[str, list] = defaultdict(list)
    for p in pairs:
        by_s[p[2]].append(p)
    states = sorted(by_s)
    rng = random.Random(seed)
    boots = sorted(red([p for s in (rng.choice(states) for _ in states) for p in by_s[s]]) for _ in range(reps))
    return {"production": round(st.median(p[0] for p in pairs), 4), "candidate": round(st.median(p[1] for p in pairs), 4),
            "reduction": round(red(pairs), 4), "bootstrap_se": round(st.pstdev(boots), 4), "n": len(pairs),
            "_raw": (red(pairs), st.pstdev(boots))}


def _paired(prod: list[dict], new: list[dict], f) -> dict:
    """Production minus candidate of a per-row score f(row) (> 0 = candidate better); SE clustered by state."""
    key = lambda r: (r["o"], r["g"])
    nb = {key(r): r for r in new}
    ps = [(f(r) - f(nb[key(r)]), r["s"]) for r in prod if key(r) in nb]
    m, se = clustered([p[0] for p in ps], [p[1] for p in ps])
    return {"production_minus_candidate": round(m, 4), "se_clustered_by_state": round(se, 4), "n": len(ps), "_raw": (m, se)}


def _state_rows(h: dict) -> list[dict]:
    cols = h["state_columns"]
    return [dict(zip(cols, r)) for r in h["state_rows"]]


def _metrics(bt: dict, h: dict) -> dict:
    rows = bt["rows"]
    lev = h["levels"]
    i80, i50 = lev.index(0.8), lev.index(0.5)
    cells = h["cells"]
    srows = _state_rows(h)
    sub = lambda os_: [r for r in rows if r["o"] in os_]
    smae = lambda f: st.mean(abs(le(r["a"], r[f])) for r in srows)
    return {
        "bias": {"pooled_2005_2019": round(st.median(le(r["a"], r["m"]) for r in rows), 4),
                 "bust_2005_2009": round(st.median(le(r["a"], r["m"]) for r in sub(BUST)), 4),
                 "expansion_2010_2019": round(st.median(le(r["a"], r["m"]) for r in sub(EXPANSION)), 4),
                 "by_type": {t: round(st.median(le(r["a"], r["m"]) for r in rows if r["t"] == t), 4) for t in TYPES}},
        "county_mae": round(st.mean(abs(le(r["a"], r["m"])) for r in rows), 4),
        "county_mae_last3": round(st.mean(abs(le(r["a"], r["last3"])) for r in rows), 4),
        "county_skill_vs_last3": bt["all"]["vs_model"]["last3"]["mean_abs_log_error"],
        "statewide_mae": round(smae("p50"), 4), "statewide_mae_last1": round(smae("last1"), 4),
        "statewide_skill_vs_last1": bt["statewide"]["vs_model_mean_abs_log_error"]["last1"],
        "coverage": {"county_80": cells["county|total|all"]["coverage"][i80], "county_50": cells["county|total|all"]["coverage"][i50],
                     "statewide_80": cells["state|total|all"]["coverage"][i80], "statewide_50": cells["state|total|all"]["coverage"][i50]},
        "county_interval_score_80": bt["all"]["forecasters"]["model"]["interval_score_80"],
        "rows": len(rows), "state_rows": len(srows),
    }


def cmd_gates() -> None:
    if not all((OUT / d / "humming.json").exists() for d in ("humming_before", "humming_after")):
        raise SystemExit("run `humming` first: the rule reports the humming scorecard before and after")
    if bc_meta := json.loads((OUT / f"bt_{NAME}.json").read_text())["settings"].get("metro_first", {}).get("band_fallbacks_without_pool_errors"):
        print("band fallbacks (no pool errors in a band):", bc_meta)
    load = lambda f: json.loads((OUT / f).read_text())
    bp, bc, hp, hc = load("bt_prod.json"), load(f"bt_{NAME}.json"), load("hum_prod.json"), load(f"hum_{NAME}.json")
    for b in (bp, bc):
        if b["settings"]["origins"] != ORIGINS or not b["settings"]["sealed_excluded"]:
            raise SystemExit("back-test files not written by `score`")
    mp, mc = _metrics(bp, hp), _metrics(bc, hc)
    sub = lambda rows, os_: [r for r in rows if r["o"] in os_]
    br = {k: bias_reduction(sub(bp["rows"], os_), sub(bc["rows"], os_)) for k, os_ in [("pooled_2005_2019", ORIGINS), ("bust_2005_2009", BUST), ("expansion_2010_2019", EXPANSION)]}
    county = _paired(bp["rows"], bc["rows"], lambda r: abs(le(r["a"], r["m"])))
    sp = {(r["o"], r["s"]): r for r in _state_rows(hp)}
    sc = {(r["o"], r["s"]): r for r in _state_rows(hc)}
    ks = sorted(set(sp) & set(sc))
    sd, sse = clustered([abs(le(sp[k]["a"], sp[k]["p50"])) - abs(le(sc[k]["a"], sc[k]["p50"])) for k in ks], [k[1] for k in ks])
    if any(sp[k]["a"] != sc[k]["a"] for k in ks):
        raise SystemExit("statewide actuals differ between the runs")
    down = _paired(sub(bp["rows"], BUST), sub(bc["rows"], BUST), lambda r: abs(le(r["a"], r["m"])))
    retro = json.loads((OUT / "retro.json").read_text())
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    cr = {r["case"]: r for r in retro if r["candidate"] == NAME}
    is0, is1 = st.mean(c0[k]["is_over_actual"] for k in CASES), st.mean(cr[k]["is_over_actual"] for k in CASES)
    left = [k for k in CASES if c0[k]["inside_80"] and not cr[k]["inside_80"]]
    cov = lambda m, k, c: abs(m["coverage"][k] - c)
    gates = {
        # Gates compare unrounded values; the report rounds.
        "T1_pooled_bias_reduced_by_1se": br["pooled_2005_2019"]["_raw"][0] > br["pooled_2005_2019"]["_raw"][1],
        "T2_bust_bias_reduced_by_1se": br["bust_2005_2009"]["_raw"][0] > br["bust_2005_2009"]["_raw"][1],
        "T3_expansion_bias_reduced_by_1se": br["expansion_2010_2019"]["_raw"][0] > br["expansion_2010_2019"]["_raw"][1],
        "T4_county_skill_vs_last3_improves_by_1se": county["_raw"][0] > county["_raw"][1],
        "T5_state_skill_vs_last1_improves_by_1se": sd > sse,
        "N1_coverage_80_no_worse_than_production_plus_0_02": all(cov(mc, k, 0.8) <= cov(mp, k, 0.8) + TOL_COVERAGE for k in ("county_80", "statewide_80")),
        "N2_coverage_50_no_worse_than_production_plus_0_02": all(cov(mc, k, 0.5) <= cov(mp, k, 0.5) + TOL_COVERAGE for k in ("county_50", "statewide_50")),
        "N3_bias_by_type_no_worse_than_production_plus_0_02": all(abs(mc["bias"]["by_type"][t]) <= abs(mp["bias"]["by_type"][t]) + TOL_BIAS_TYPE for t in TYPES),
        "N4_retrocasts_within_1_05x_none_leaves_range": is1 <= TOL_RETRO * is0 and not left,
        "N5_downturn_county_mae_not_worse_than_0_05": -down["_raw"][0] <= TOL_DOWNTURN,
    }
    for x in [*br.values(), county, down]:
        x.pop("_raw")
    heads = {}
    for n in ["before", NAME]:
        for s_ in ["42", "33"]:
            run = json.loads((OUT / f"headline_{n}/run_{s_}.json").read_text())
            b = run["baseline"]["five_year_total"]
            heads[f"{n}_{s_}"] = {"run_id": run["run_id"], "baseline": {k: round(b[k]) for k in ("p10", "p50", "p90")}}
    def hum(d: str) -> dict:
        h = json.loads((OUT / d / "humming.json").read_text())
        return {"summary": h.get("summary"), **{str(c.get("id", i)): {"status": c.get("status"), "parts": [[pp.get("part"), pp.get("status")] for pp in c.get("parts", []) if isinstance(pp, dict)]}
                                                 for i, c in enumerate(h.get("criteria", []))}}
    res = {"id": "E-120", "decision_record": "D-154", "candidate": "metro-first: aggregates (metro area inside a state; non-metro remainder) by the baseline's method, allocated by pooled shares with out-of-sample share noise",
           "pools": json.loads((ROOT / POOLS).read_text()) | {"share_errors": "(in pools.json)", "group_errors": "(in pools.json)"},
           "fold_k": bc["settings"].get("metro_first", {}).get("k_by_origin"),
           "band_fallbacks_without_pool_errors": bc["settings"].get("metro_first", {}).get("band_fallbacks_without_pool_errors"),
           "production": mp, "candidate": mc, "bias_reduction": br, "county_mae_change": county,
           "statewide_mae_change": {"production_minus_candidate": round(sd, 4), "se_clustered_by_state": round(sse, 4), "n": len(ks)},
           "downturn_2005_2009_county_mae_change": down,
           "retrocasts": {"C0": list(c0.values()), NAME: list(cr.values()), "mean_is_over_actual": {"C0": round(is0, 4), NAME: round(is1, 4), "ratio": round(is1 / is0, 4), "left_80_range": left}},
           "headlines_pa_nh_five_year": heads,
           "humming": {"before": hum("humming_before"), "after": hum("humming_after")},
           "gates": gates, "passes_all": all(gates.values())}
    res["decision"] = "ADOPT" if res["passes_all"] else "REJECT: production unchanged"
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "result.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({k: res[k] for k in ("production", "candidate", "bias_reduction", "county_mae_change", "statewide_mae_change", "downturn_2005_2009_county_mae_change", "gates", "headlines_pa_nh_five_year")}, indent=1))
    print(json.dumps(res["retrocasts"]["mean_is_over_actual"]), res["decision"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "diagnose", "score", "retro", "headlines", "humming", "gates"])
    ap.add_argument("--rows")
    a = ap.parse_args()
    if a.cmd == "diagnose":
        cmd_diagnose(a.rows)
    else:
        {"fetch": cmd_fetch, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines, "humming": cmd_humming, "gates": cmd_gates}[a.cmd]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
