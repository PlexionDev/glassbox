"""E-152 (D-200): the E-127 design brought forward (Paul, 2026-10-19): forecast 1-4 unit and 5+ unit permits
separately, the 5+ component pooled at state or metro level to absorb project lumpiness.

What:   diagnose  (training rows only: the E-058 back-test rows in validation/baseline_backtest.json, start years 2010-2014,
                  2016, 2018, 2019; sealed county-years dropped, D-087/D-151; masked states only inside pooled figures)
                  (a) how much of the suburban and urban low bias comes from 5+ versus 1-4 units: each row's error if one
                      component were forecast exactly (the model median split by the county's recent composition);
                  (b) the 5+ share of units by county type;
                  (c) lumpiness: share of county-years with no 5+ units; the recent 3-year level against the 15-year mean
                      for each component (a lumpy series' recent level sits below its mean in most counties);
                  (d) pooling level by a rule stated here, before any outcome: the finest level among county, metro area
                      (inside a state; OMB delineation in force at the start year, E-120's file) and state at which at
                      least 75% of the units' 5+ series average at least 10 buildings with 5+ units a year over the
                      15-year fit window (bldgs_5p; a count of projects, not an outcome).
Data:   Census BPS county files by structure size (units_1, units_2, units_34, units_5p, bldgs_5p), public domain;
        data/processed and the 1990s as-of early table; nothing restricted.
Usage:  uv run python -m pipeline.e152_lumpy diagnose | score | retro | headlines | gates | humming
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
from pathlib import Path

import polars as pl

from pipeline import sealed

ROOT = Path(__file__).resolve().parent.parent
VAL = ROOT / "validation/experiments/e152"
W, SL, H = 15, 3, 5
TYPES = ["rural", "suburban", "urban"]
MIN_BLDGS, MIN_SHARE = 10.0, 0.75


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def load_permits() -> dict[tuple[str, int], tuple[float, float, float]]:
    """(geoid, year) -> (units 1-4, units 5+, buildings 5+), sealed county-years dropped at load."""
    cols = ["geoid", "year", "units_1", "units_2", "units_34", "units_5p", "bldgs_5p"]
    main = sealed.read_county_permits(sealed.PERMITS, cols)
    early = sealed.read_county_permits(ROOT / "data/asof/ca_adu_2017/permits_county_annual.parquet", cols).filter(pl.col("year") < main["year"].min())
    cast = [pl.col("geoid").cast(pl.Utf8), pl.col("year").cast(pl.Int64)] + [pl.col(c).cast(pl.Float64) for c in cols[2:]]
    df = pl.concat([early.select(cast), main.select(cast)])
    sealed.assert_no_sealed(df, "E-152 permits")
    return {(g, y): (u1 + u2 + u34, u5, b5) for g, y, u1, u2, u34, u5, b5 in df.iter_rows()}


def groups_for(origin: int) -> dict[str, str]:
    """county -> metro id (OMB delineation in force at the start year, E-120's file); absent = non-metro."""
    d = json.loads((ROOT / "validation/experiments/e120/delineations.json").read_text())
    vin = d["origin_vintage"].get(str(origin)) or d["origin_vintage"][max(d["origin_vintage"])]
    return d["vintages"][vin]


def cmd_diagnose() -> None:
    P = load_permits()
    rows = json.loads((ROOT / "validation/baseline_backtest.json").read_text())["rows"]
    out: dict = {"basis": "validation/baseline_backtest.json rows (E-058 start years; the training rows); sealed county-years dropped",
                 "error": "log((actual + 1) / (model median + 1)), five-year county totals; + = model too low; medians over rows"}
    dec = {t: {"production": [], "if_5plus_exact": [], "if_1_4_exact": []} for t in TYPES}
    share5 = {t: [] for t in TYPES}
    lump = {t: {"zero_5plus_years": [], "recent_vs_mean_5plus": [], "recent_vs_mean_1_4": [], "c_err_5plus": [], "c_err_1_4": []} for t in TYPES}
    used = 0
    for r in rows:
        o, g, t = r["o"], r["g"], r["t"]
        fut = [P.get((g, y)) for y in range(o + 1, o + H + 1)]
        rec = [P.get((g, y)) for y in range(o - SL + 1, o + 1)]
        win = [P.get((g, y)) for y in range(o - W + 1, o + 1)]
        if any(x is None for x in fut + rec + win):
            continue
        used += 1
        a_s, a_l = sum(x[0] for x in fut), sum(x[1] for x in fut)
        l_s, l_l = sum(x[0] for x in rec) / SL, sum(x[1] for x in rec) / SL
        m = r["m"]
        tot = l_s + l_l
        ms, ml = (m * l_s / tot, m * l_l / tot) if tot > 0 else (m, 0.0)
        a = a_s + a_l
        dec[t]["production"].append(le(r["a"], m))
        dec[t]["if_5plus_exact"].append(le(a, ms + a_l))
        dec[t]["if_1_4_exact"].append(le(a, a_s + ml))
        share5[t].append((sum(x[1] for x in win), sum(x[0] + x[1] for x in win)))
        lump[t]["zero_5plus_years"].append(sum(1 for x in win if x[1] == 0) / W)
        mean_l, mean_s = sum(x[1] for x in win) / W, sum(x[0] for x in win) / W
        if mean_l > 0:
            lump[t]["recent_vs_mean_5plus"].append(le(l_l, mean_l))
        lump[t]["recent_vs_mean_1_4"].append(le(l_s, mean_s))
        lump[t]["c_err_5plus"].append(le(a_l, 5 * l_l))
        lump[t]["c_err_1_4"].append(le(a_s, 5 * l_s))
    md = lambda xs: round(st.median(xs), 4) if xs else None
    out["rows_used"] = used
    out["decomposition_by_type"] = {t: {k: md(v) for k, v in d.items()} for t, d in dec.items()}
    out["decomposition_overall"] = {k: md([x for t in TYPES for x in dec[t][k]]) for k in ("production", "if_5plus_exact", "if_1_4_exact")}
    out["share_5plus_of_units_fit_window"] = {t: round(sum(a for a, _ in v) / sum(b for _, b in v), 4) for t, v in share5.items()}
    out["lumpiness_by_type"] = {t: {"median_share_of_years_with_no_5plus": md(d["zero_5plus_years"]),
                                     "median_log_recent3_over_15yr_mean_5plus": md(d["recent_vs_mean_5plus"]),
                                     "median_log_recent3_over_15yr_mean_1_4": md(d["recent_vs_mean_1_4"]),
                                     "median_component_error_vs_last3_5plus": md(d["c_err_5plus"]),
                                     "median_component_error_vs_last3_1_4": md(d["c_err_1_4"])} for t, d in lump.items()}
    # (d) pooling level by the stated rule: buildings with 5+ units per year over the fit window (counts only)
    level = {}
    for o in sorted({r["o"] for r in rows}):
        cbsa = groups_for(o)
        counties = sorted({g for (g, y) in P if y == o})
        b5 = {g: sum(P.get((g, y), (0, 0, 0))[2] for y in range(o - W + 1, o + 1)) / W for g in counties}
        agg = {"county": {}, "metro": {}, "state": {}}
        for g, b in b5.items():
            agg["county"][g] = agg["county"].get(g, 0) + b
            agg["metro"][f"M{cbsa[g]}|{g[:2]}" if g in cbsa else f"R|{g[:2]}"] = agg["metro"].get(f"M{cbsa[g]}|{g[:2]}" if g in cbsa else f"R|{g[:2]}", 0) + b
            agg["state"][g[:2]] = agg["state"].get(g[:2], 0) + b
        level[str(o)] = {k: round(sum(1 for v in a.values() if v >= MIN_BLDGS) / len(a), 3) for k, a in agg.items()}
    share = {k: round(st.mean(v[k] for v in level.values()), 3) for k in ("county", "metro", "state")}
    chosen = next((k for k in ("county", "metro", "state") if share[k] >= MIN_SHARE), "state")
    out["pooling_rule"] = (f"finest of county, metro (inside a state; non-metro remainder per state), state at which at least {MIN_SHARE:.0%} of units "
                           f"average >= {MIN_BLDGS:.0f} buildings with 5+ units a year over the {W}-year fit window (mean over the training start years)")
    out["pooling_share_meeting_rule"] = share
    out["pooling_share_by_start_year"] = level
    out["pooling_level_chosen"] = chosen
    VAL.mkdir(parents=True, exist_ok=True)
    (VAL / "diagnosis.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "pooling_share_by_start_year"}, indent=1))


# ------------------------------------------------------------------------------------------------- scoring (registered)

import random  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import os  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402

from pipeline import e121_price_cost as E  # noqa: E402
from pipeline.http import sha256_of  # noqa: E402

OUT = ROOT / "outputs/e152"
CONFIG = VAL / "config.json"
ORIGINS = list(range(2005, 2020))
E058 = E.E058
BUST = list(range(2005, 2010))
EXPANSION = list(range(2010, 2020))
SEED, REPS = 152, 2000
NAME = "E152"
HEAD_STATES = ["42", "33"]


def _bt(origins: list[int], out: str, hr: str, extra: list[str], rows: bool) -> None:
    cmd = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, origins)), "--early-permits", E.EP,  # the CLI drops sealed county-years at load (D-087)
           "--calibrate-from", E.CAL, "--loo", "--out", out, "--humming-rows", hr]
    cmd += ["--rows", "yes", "--annual-rows", "--statewide-pairs", "--row-decimals", "3"] if rows else ["--rows", "no"]
    p = subprocess.run(cmd + extra, cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"back-test failed: {' '.join(cmd + extra)}\n{p.stderr[-3000:]}")


def cmd_score() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = ["--split-5plus", str(CONFIG.relative_to(ROOT))]
    jobs = [lambda: _bt(ORIGINS, "outputs/e152/bt_prod.json", "outputs/e152/hr_prod.json", [], True),
            lambda: _bt(ORIGINS, f"outputs/e152/bt_{NAME}.json", f"outputs/e152/hr_{NAME}.json", cfg, True),
            lambda: _bt(E058, f"outputs/e152/bench_{NAME}.json", f"outputs/e152/bench_hr_{NAME}.json", cfg + ["--write-split-pools", "outputs/e152/pools.json"], False)]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda f: f(), jobs))


def _retro_one(case_id: str, label: str) -> dict:
    from pipeline.retrocast import extract, interval_score, load_case, run_command
    assert case_id in E.CASES and case_id not in E.SEALED_NEVER
    case = load_case(case_id)
    run_dir = OUT / "retro" / label / case_id
    run_dir.mkdir(parents=True, exist_ok=True)
    cmd = run_command(case, ROOT / f"data/asof/{case_id}", run_dir, ROOT / f"validation/retrocasts/{case_id}")
    if label != "C0":
        # D-206 (G0 item 4, E-157): outputs/e152/pools.json holds every origin 2010-2019 (outcomes to 2024); cli/run.ts now
        # refuses --baseline-split with --as-of. E-152 was rejected, so the leak favoured the candidate and the rejection stands.
        raise SystemExit("e152 retro leg: blocked by D-206 (all-origin split pools in as-of runs read post-cutoff outcomes); E-152 stays rejected")
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"{case_id} {label}: run failed\n{(p.stderr or p.stdout)[-2000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    q = extract(run, case["forecast"])
    y = E.actual(case_id)
    return {"case": case_id, "state": case["state"], "candidate": label, "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"], "run_id": run["run_id"]}


def cmd_retro() -> None:
    # D-206 (G0 item 4, E-157): refuse before any leg starts (the candidate leg used all-origin split pools as-of).
    raise SystemExit("e152 retro leg: blocked by D-206 (all-origin split pools in as-of runs read post-cutoff outcomes); E-152 stays rejected")
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda j: _retro_one(*j), [(c, n) for n in ["C0", NAME] for c in E.CASES]))
    (OUT / "retro.json").write_text(json.dumps(res, indent=1))


def cmd_headlines() -> None:
    def one(j):
        name, s = j
        cmd = ["node", "cli/run.ts", "--state", s, "--sensitivity", "skip", "--out-dir", f"outputs/e152/headline_{name}"]
        if name == NAME:
            cmd += ["--baseline-split", "outputs/e152/pools.json"]
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if r.returncode not in (0, 2):
            raise SystemExit(r.stderr[-2000:])
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, [(n, s) for n in ["before", NAME] for s in HEAD_STATES]))


def _cr1(d: list[float], g: list[str]) -> tuple[float, float]:
    return E.clustered(d, g)


def _boot_bias_change(P: dict, C: dict, keys: list, seed: int = SEED) -> dict:
    """|median| production minus candidate (the reduction) and the signed change, with state-block bootstrap SDs."""
    by: dict[str, list] = {}
    for k in keys:
        by.setdefault(P[k]["s"], []).append((E.le(P[k]["a"], P[k]["m"]), E.le(C[k]["a"], C[k]["m"])))
    states = sorted(by)
    allp = [x for v in by.values() for x in v]
    red = lambda ps: abs(st.median(p for p, _ in ps)) - abs(st.median(c for _, c in ps))
    rng = random.Random(seed)
    boots = []
    for _ in range(REPS):
        ps = [x for s in (rng.choice(states) for _ in states) for x in by[s]]
        boots.append(red(ps))
    return {"production": round(st.median(p for p, _ in allp), 4), "candidate": round(st.median(c for _, c in allp), 4),
            "reduction": round(red(allp), 4), "bootstrap_se": round(st.pstdev(boots), 4), "n": len(allp)}


def _cov_cells(hp: dict, hc: dict, level: str, L: float, origins: list[int]) -> dict:
    i = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9].index(L)
    Sp, Sc, n = {}, {}, {}
    for o in origins:
        cp, cc = hp["cells"].get(f"{level}|total|origin={o}"), hc["cells"].get(f"{level}|total|origin={o}")
        if not cp:
            continue
        if not cc or set(cc["clusters"]) != set(cp["clusters"]):
            raise SystemExit(f"{level} origin {o}: cells differ")
        for s, v in cp["clusters"].items():
            w = cc["clusters"][s]
            if w[0] != v[0]:
                raise SystemExit(f"{level} origin {o}: cell sizes differ")
            Sp[s] = Sp.get(s, 0) + v[1 + i]
            Sc[s] = Sc.get(s, 0) + w[1 + i]
            n[s] = n.get(s, 0) + v[0]
    N, G = sum(n.values()), len(n)
    cp_, cc_ = sum(Sp.values()) / N, sum(Sc.values()) / N
    D = cc_ - cp_
    se = math.sqrt(G / (G - 1) * sum(((Sc[s] - Sp[s]) - n[s] * D) ** 2 for s in n)) / N
    return {"production": round(cp_, 4), "candidate": round(cc_, 4), "change": round(D, 4), "se_paired_state_clustered": round(se, 4)}


def cmd_gates() -> None:
    load = lambda f: json.loads((OUT / f).read_text())
    bp, bc, hp, hc = load("bt_prod.json"), load(f"bt_{NAME}.json"), load("hr_prod.json"), load(f"hr_{NAME}.json")
    key = lambda r: (r["o"], r["g"])
    P = {key(r): r for r in bp["rows"] if r["o"] in ORIGINS}
    C = {key(r): r for r in bc["rows"] if r["o"] in ORIGINS}
    if set(P) != set(C):
        raise SystemExit("production and candidate rows differ")
    e058 = [k for k in P if k[0] in E058]
    T = {"overall": _boot_bias_change(P, C, e058), **{t: _boot_bias_change(P, C, [k for k in e058 if P[k]["t"] == t]) for t in TYPES}}
    full = {"full_cycle_2005_2019": _boot_bias_change(P, C, sorted(P)), "bust_2005_2009": _boot_bias_change(P, C, [k for k in P if k[0] in BUST]),
            "expansion_2010_2019": _boot_bias_change(P, C, [k for k in P if k[0] in EXPANSION]),
            **{f"full_cycle_{t}": _boot_bias_change(P, C, [k for k in P if P[k]["t"] == t]) for t in TYPES}}
    # D-191 tolerances: one state-clustered SE of the candidate's own paired change, computed here
    def paired(keys, f):
        d = [f(C[k]) - f(P[k]) for k in keys]
        m, se = _cr1(d, [P[k]["s"] for k in keys])
        return {"change": round(m, 4), "se_paired_state_clustered": round(se, 4)}
    ae = lambda r: abs(E.le(r["a"], r["m"]))
    from pipeline.e128_releases import interval_score
    isl = lambda r: interval_score(math.log(r["p10"] + 1), math.log(r["p90"] + 1), math.log(r["a"] + 1), 0.2)  # 80% range: alpha 0.2
    county_mae = paired(e058, ae)
    county_is = paired(e058, isl)
    down = paired([k for k in P if k[0] in BUST], ae)
    cols = ["o", "s", "a", "p10", "m", "p90"]
    sp = {(r[0], r[1]): dict(zip(cols, r)) for r in hp["state_rows"] if r[0] in E058}
    sc = {(r[0], r[1]): dict(zip(cols, r)) for r in hc["state_rows"] if r[0] in E058}
    if set(sp) != set(sc) or any(sp[k]["a"] != sc[k]["a"] for k in sp):
        raise SystemExit("statewide rows differ between production and candidate")
    sk = sorted(sp)
    dd = [abs(E.le(sc[k]["a"], sc[k]["m"])) - abs(E.le(sp[k]["a"], sp[k]["m"])) for k in sk]
    m_, se_ = _cr1(dd, [k[1] for k in sk])
    state_mae = {"change": round(m_, 4), "se_paired_state_clustered": round(se_, 4)}
    cov = {f"{lvl}_{int(L * 100)}": _cov_cells(hp, hc, lvl, L, E058) for lvl in ("county", "state") for L in (0.8, 0.5)}
    rural = T["rural"]
    # rural: the change in |median| with its state-block bootstrap SD (the paired change, clustered by state)
    retro = load("retro.json")
    c0 = {r["case"]: r for r in retro if r["candidate"] == "C0"}
    c1 = {r["case"]: r for r in retro if r["candidate"] == NAME}
    rd = [c1[k]["is_over_actual"] - c0[k]["is_over_actual"] for k in E.CASES]
    rm, rse = _cr1(rd, [c0[k]["state"] for k in E.CASES])
    left = [k for k in E.CASES if c0[k]["inside_80"] and not c1[k]["inside_80"]]
    rel_ok = json.loads(subprocess.run(["git", "show", "HEAD:validation/release_validation_states.json"], cwd=ROOT, capture_output=True, text=True).stdout) == json.loads((ROOT / "validation/release_validation_states.json").read_text())
    pl_ = json.loads((ROOT / "validation/noise_tolerances.json").read_text())
    placebo = {"county": pl_["tolerances"]["county"], "state": pl_["tolerances"]["state"], "retrocasts_is_over_actual": pl_["tolerances"]["retrocasts_is_over_actual"],
               "release_rows": pl_["release_rows"]["tolerances"]}
    gates = {
        "T1_overall_bias_reduced_by_1se": T["overall"]["reduction"] > T["overall"]["bootstrap_se"],
        "T2_suburban_bias_reduced_by_1se": T["suburban"]["reduction"] > T["suburban"]["bootstrap_se"],
        "T3_urban_bias_reduced_by_1se": T["urban"]["reduction"] > T["urban"]["bootstrap_se"],
        "NW1_county_skill": county_mae["change"] <= county_mae["se_paired_state_clustered"],
        "NW2_state_skill": state_mae["change"] <= state_mae["se_paired_state_clustered"],
        "NW3_coverage_80_50_county_state": all(abs(v["candidate"] - (0.8 if k.endswith("80") else 0.5)) - abs(v["production"] - (0.8 if k.endswith("80") else 0.5)) <= v["se_paired_state_clustered"] for k, v in cov.items()),
        "NW4_county_interval_score_80": county_is["change"] <= county_is["se_paired_state_clustered"],
        "NW5_rural_bias": -rural["reduction"] <= rural["bootstrap_se"],
        "NW6_retrocasts": rm <= rse and not left,
        "NW7_downturn_2005_2009_county_mae": down["change"] <= down["se_paired_state_clustered"],
        "NW8_release_rows_unchanged": rel_ok,
    }
    heads = {}
    for n in ["before", NAME]:
        for s_ in HEAD_STATES:
            b = json.loads((OUT / f"headline_{n}/run_{s_}.json").read_text())["baseline"]["five_year_total"]
            heads[f"{n}_{s_}"] = {k: round(b[k]) for k in ("p10", "p50", "p90")}
    doc = {"id": "E-152", "decision_record": "D-200", "targets_e058_rows": T, "bias_full_cycle_and_phases_reported": full,
           "county_mae": county_mae, "state_mae": state_mae, "coverage": cov, "county_interval_score_80": county_is, "rural_bias": rural,
           "retrocasts": {"mean_change_is_over_actual": round(rm, 4), "se_paired_clustered_by_case_state": round(rse, 4), "left_80_range": left,
                          "cases": retro}, "downturn": down, "release_rows_unchanged": rel_ok, "placebo_values_reported_not_gating": placebo,
           "headlines_pa_nh_five_year": heads, "split_pools": {k: v for k, v in load("pools.json").items() if k not in ("share_errors",)},
           "k_by_fold": bc["settings"].get("split_5plus", {}).get("k_by_fold_counts"),
           "gates": gates, "passes_all": all(gates.values()),
           "inputs": {f: sha256_of(OUT / f) for f in ["bt_prod.json", "hr_prod.json", f"bt_{NAME}.json", f"hr_{NAME}.json", "pools.json", "retro.json"]}}
    doc["decision"] = "ADOPT" if doc["passes_all"] else "REJECT: production unchanged"
    (VAL / "result.json").write_text(json.dumps(doc, indent=1, default=str) + "\n")
    print(json.dumps({k: doc[k] for k in ("gates", "targets_e058_rows", "bias_full_cycle_and_phases_reported", "county_mae", "state_mae", "coverage",
                                          "county_interval_score_80", "downturn", "headlines_pa_nh_five_year")}, indent=1, default=str))
    print("retro", doc["retrocasts"]["mean_change_is_over_actual"], doc["retrocasts"]["se_paired_clustered_by_case_state"], left)
    print(doc["decision"])


def cmd_humming() -> None:
    sh = OUT / "shadow"
    if sh.exists():
        shutil.rmtree(sh)
    (sh / "validation").mkdir(parents=True)
    for f in ROOT.iterdir():
        if f.name not in ("validation", "pipeline", "outputs", ".git"):
            os.symlink(f, sh / f.name)
    shutil.copytree(ROOT / "pipeline", sh / "pipeline")
    for f in (ROOT / "validation").iterdir():
        if f.name not in ("baseline_benchmarks.json", "baseline_humming_rows.json"):
            os.symlink(f, sh / "validation" / f.name)
    shutil.copy(OUT / f"bench_{NAME}.json", sh / "validation/baseline_benchmarks.json")
    shutil.copy(OUT / f"bench_hr_{NAME}.json", sh / "validation/baseline_humming_rows.json")
    after = OUT / "humming_after"
    subprocess.run(["uv", "run", "--frozen", "--project", str(ROOT), "python", "-m", "pipeline.humming", "--out-dir", str(after)], cwd=sh, check=True, stdout=subprocess.DEVNULL)

    def lines(h):
        c = h.get("criteria", h)
        c = c if isinstance(c, list) else list(c.values())
        return {str(x.get("id", x.get("number"))): {"status": x.get("status"), "summary": x.get("summary", x.get("line"))} for x in c}
    doc = {"description": "E-152 humming: before = committed validation/humming.json; after = the same report in a shadow tree whose E-058 benchmark table and humming "
                          "rows come from the candidate (the builder-rule table and cycle-bias rows are production's, not re-run). Reported only.",
           "before": lines(json.loads((ROOT / "validation/humming.json").read_text())), "after": lines(json.loads((after / "humming.json").read_text()))}
    (VAL / "humming_compare.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for k in doc["after"]:
        print(k, doc["before"][k]["status"], "->", doc["after"][k]["status"], "|", str(doc["after"][k]["summary"])[:200])


def cmd_noise_off() -> None:
    """POST-RESULT diagnostic (E-152 review; reported only, verdict unchanged): the candidate re-run on the E-058 start
    years with the 5+ share-allocation noise switched off (config share_noise false), to test whether the noise,
    renormalised within the state, moved 5+ units away from large-share (urban) counties."""
    cfg = json.loads(CONFIG.read_text()) | {"share_noise": False}
    p = OUT / "config_noise_off.json"
    p.write_text(json.dumps(cfg))
    _bt(E058, "outputs/e152/bt_noise_off.json", "outputs/e152/hr_noise_off.json", ["--split-5plus", str(p.relative_to(ROOT))], True)
    key = lambda r: (r["o"], r["g"])
    P = {key(r): r for r in json.loads((OUT / "bt_prod.json").read_text())["rows"] if r["o"] in E058}
    C = {key(r): r for r in json.loads((OUT / f"bt_{NAME}.json").read_text())["rows"] if r["o"] in E058}
    N = {key(r): r for r in json.loads((OUT / "bt_noise_off.json").read_text())["rows"]}
    out = {"label": "POST-RESULT diagnostic, reported only (E-152 verdict unchanged)", "rows": "E-058 start years", "by_type": {}}
    for t in ["overall", *TYPES]:
        ks = [k for k in P if t == "overall" or P[k]["t"] == t]
        b = lambda X: round(st.median(E.le(X[k]["a"], X[k]["m"]) for k in ks), 4)
        sh = lambda X: round(st.median(math.log((X[k]["m"] + 1) / (P[k]["m"] + 1)) for k in ks), 4)
        out["by_type"][t] = {"bias_production": b(P), "bias_candidate": b(C), "bias_candidate_share_noise_off": b(N),
                             "median_log_shift_vs_production_candidate": sh(C), "median_log_shift_vs_production_noise_off": sh(N)}
    (VAL / "post_result_share_noise_off.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser()
    cmds = {"diagnose": cmd_diagnose, "score": cmd_score, "retro": cmd_retro, "headlines": cmd_headlines, "gates": cmd_gates, "humming": cmd_humming,
            "noise-off": cmd_noise_off}
    ap.add_argument("cmd", choices=list(cmds))
    cmds[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
