"""E-120 (D-154): metro-first baseline structure: diagnosis, delineations, scoring and gates.

What:   fetch     downloads the OMB metropolitan delineations as published (adapters/national/census_cbsa_delineation.py)
                  into data/raw_asof/e120_cbsa/ (git-ignored, cached) and writes
                  validation/experiments/e120/delineations.json (metro county -> CBSA per vintage, the vintage each
                  back-test origin uses, and the production vintage) with each file's URL, bytes and SHA-256.
        diagnose  decomposes the production back-test's county errors (five-year totals, log((a + 1) / (m + 1)),
                  start years 2005-2019, sealed county-years dropped at load) into a state x start-year part, a metro
                  part within it and a county part, with each start year's own delineation (non-metro counties are
                  their state's remainder group) -> validation/experiments/e120/diagnosis.json.
        (score, retro, headlines, gates: added with the pre-registration.)
Why:    Paul (2026-10-17): "forecast at metro/state level first, then allocate to counties by their recent shares, so
        shared metro cycles are captured. (Structural, test first.)" The diagnosis says how much error a metro level
        could hold before any candidate is built.
Usage:  uv run python -m pipeline.e120_metro fetch
        uv run python -m pipeline.e120_metro diagnose [--rows outputs/e120/<production back-test with rows>]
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
        "origin_vintage": {str(o): delin.vintage_for_origin(o) for o in range(2005, 2021)},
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "diagnose"])
    ap.add_argument("--rows")
    a = ap.parse_args()
    if a.cmd == "fetch":
        cmd_fetch()
    else:
        cmd_diagnose(a.rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
