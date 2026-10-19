"""G3 small-county retry holding every year's median (E-165, D-221): score once against the champion under the registered
gates (D-211; D-191 beside). Third look at these rows (after E-159 and E-164).

What:   Champion and candidate back-test outputs from the same command (the candidate adds --g3-params from
        pipeline/g3e_fit.py; parameters only for counties under 20 homes in the five years before the start year).
        Scored start years 2010-2020 (origin-safe); 2005-2009 reported only (no parameters there). Masked states (D-157)
        left out of every figure except C1, which reads humming's all-state gating rows as humming does.
        TARGETS (under-20 group, five-year totals): T1 WIS falls by more than 1 SE; T2 the distance of 80% coverage from
        its band (70-90%) falls by more than 1 SE.
        NO WORSE (D-211 margins plus a 2-SE guard; D-191, within 1 SE, beside): U1 under-20 annual WIS (years 1-5
        pooled) within 1%; U2 under-20 50% coverage: distance to its band grows by at most 0.02; U3 under-20 annual
        medians: IDENTITY, every parameterised county's annual medians equal to the champion's (as saved, three
        decimals) and its five-year median bit for bit, plus annual |bias| within 0.02; Y1 horizon year 1 50% coverage
        (all counties): inside the band stays inside; outside, the distance grows by at most 0.02 and 2 SEs; I1 identity: every county row not
        parameterised (20 homes or more, or a median below 0.5), at every start year and in every state, has
        byte-identical five-year quantiles and annual p10-p90 (tested, all rows); I2 every county five-year median
        identical; G every D-207 group of counties (size, type, phase on five-year totals; horizon on annual values): WIS
        within 1% and 80%/50% coverage C2 rule (inside stays inside; outside, distance grows by at most 0.02 and 2 SEs);
        S state rows (within-draw sums over counties, so they move only through the under-20 counties): |bias| within
        0.02, mean absolute log error, WIS and 80% interval score within 3%, 80% and 50% |coverage - nominal| within
        0.03; C1 humming criterion 1 gating rows keep or improve their status.
        ADOPT only if every gate holds.
Inputs: outputs/g3e/{rows,short,state}_{champ,g3}.json, outputs/g3e/params.json.
Output: validation/experiments/e165/result.json. Deterministic (bootstraps seeded from 160).
Usage:  uv run --frozen python -m pipeline.g3e_score
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from statistics import median

from pipeline import g3_diagnosis as dg
from pipeline import g3_score as gs
from pipeline.g3_score import BAND, QK, L, band_dist, iscore, no_worse, size_bin, wis19, wis5

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/g3e"
DEST = ROOT / "validation/experiments/e165/result.json"
SCORED = range(2010, 2021)
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
COMMAND = ("node cli/baseline-backtest.ts --origins 2005,...,2020 --early-permits data/asof/ca_adu_2017/permits_county_annual.parquet "
           "--calibrate-from validation/baseline_backtest.json --loo --rows yes --row-decimals 6 --row-quantiles --short-years 5 "
           "--short-rows <short> --state-quantile-rows <state> --out <rows> [--g3-params outputs/g3e/params.json]")
gs.SEED = 165


def main() -> int:
    drop = dg.masked()
    J = lambda f: json.loads((OUT / f).read_text())
    rc, rg, sc, sg, tc, tg = (J(f) for f in ("rows_champ.json", "rows_g3.json", "short_champ.json", "short_g3.json", "state_champ.json", "state_g3.json"))
    params = J("params.json")["by_origin"]
    for a, b in ((rc, rg), (sc, sg)):
        if {k: v for k, v in a["settings"].items() if k != "g3"} != {k: v for k, v in b["settings"].items() if k != "g3"} or "g3" not in b["settings"] or "g3" in a["settings"]:
            raise SystemExit("champion and candidate must come from the same command, the candidate with --g3-params only")
    cand = {(r["g"], r["o"]): r for r in rg["rows"]}
    if set(cand) != {(r["g"], r["o"]) for r in rc["rows"]}:
        raise SystemExit("champion and candidate rows differ")
    pairs_all = [(r, cand[(r["g"], r["o"])]) for r in rc["rows"]]
    candA = {(r["g"], r["o"], r["h"]): r for r in sg["county_rows"]}
    if set(candA) != {(r["g"], r["o"], r["h"]) for r in sc["county_rows"]}:
        raise SystemExit("champion and candidate annual rows differ")
    is_p = lambda g, o: g in params.get(str(o), {})
    # I1 / I2 (all rows, every state; counts only)
    i1_bad = sum(1 for a, b in pairs_all if not is_p(a["g"], a["o"]) and a["q"] != b["q"])
    i1_bad += sum(1 for r in sc["county_rows"] if not is_p(r["g"], r["o"]) and any(r[k] != candA[(r["g"], r["o"], r["h"])][k] for k in ("p10", "p25", "p50", "p75", "p90")))
    i2_bad = sum(1 for a, b in pairs_all if a["q"]["p50"] != b["q"]["p50"])
    rows = [(a, b) for a, b in pairs_all if a["s"] not in drop and a["o"] in SCORED]
    ann = [(r, candA[(r["g"], r["o"], r["h"])]) for r in sc["county_rows"] if r["s"] not in drop and r["o"] in SCORED]
    scale = {(r["g"], r["o"]): r["avg5"] for r in rc["rows"]}
    U = [p for p in rows if p[0]["avg5"] < 20]
    UA = [p for p in ann if scale.get((p[0]["g"], p[0]["o"]), 1e9) < 20]

    def wis_b(ps, key, an=False):
        f = (lambda r: wis5(r["a"], r)) if an else (lambda r: wis19(r["a"], r["q"]))
        return gs.boot([(a["s"], f(a), f(b)) for a, b in ps], key)

    def hits(r, lev, an=False):
        q = r if an else r["q"]
        lo, hi = ("p10", "p90") if lev == 80 else ("p25", "p75")
        return float(q[lo] <= r["a"] <= q[hi])

    def dist_b(ps, lev, key, an=False):
        return gs.boot([(a["s"], hits(a, lev, an), hits(b, lev, an)) for a, b in ps], key,
                       lambda xs, lev=lev: (band_dist(sum(p[1] for p in xs) / len(xs), lev), band_dist(sum(p[2] for p in xs) / len(xs), lev)))

    def cov_b(ps, lev, key, an=False):
        return gs.boot([(a["s"], hits(a, lev, an), hits(b, lev, an)) for a, b in ps], key)

    out: dict = {}
    t1 = wis_b(U, "T1")
    out["T1_under20_wis"] = {**t1, "pass": t1["change"] < 0 and -t1["change"] > t1["se"], "D191_beside": "pass" if t1["change"] <= t1["se"] else "fail"}
    t2 = dist_b(U, 80, "T2")
    out["T2_under20_cov80_distance"] = {**t2, "coverage_80": [cov_b(U, 80, "T2c")[k] for k in ("champion", "candidate")],
                                        "pass": t2["change"] < 0 and -t2["change"] > t2["se"]}
    out["U1_under20_annual_wis"] = no_worse(wis_b(UA, "U1", True), 0.01, relative=True)
    u2 = dist_b(U, 50, "U2")
    out["U2_under20_cov50_distance"] = {**no_worse(u2, 0.02), "coverage_50": [cov_b(U, 50, "U2c")[k] for k in ("champion", "candidate")]}
    u3_bad = sum(1 for r in sc["county_rows"] if is_p(r["g"], r["o"]) and r["p50"] != candA[(r["g"], r["o"], r["h"])]["p50"])
    u3_bad += sum(1 for a, b in pairs_all if is_p(a["g"], a["o"]) and a["q"]["p50"] != b["q"]["p50"])
    out["U3_annual_medians_identical"] = {"rows_with_a_moved_median": u3_bad, "pass": u3_bad == 0}
    ae = lambda r: math.log((r["a"] + 1) / (r["p50"] + 1))
    out["U3_under20_annual_abs_bias"] = no_worse(gs.boot([(a["s"], ae(a), ae(b)) for a, b in UA], "U3b",
                                                         lambda xs: (abs(median(p[1] for p in xs)), abs(median(p[2] for p in xs)))), 0.02)
    out["I1_identity_not_parameterised"] = {"rows_checked": len(pairs_all) + len(sc["county_rows"]), "rows_changed": i1_bad, "pass": i1_bad == 0}
    out["I2_medians_identical"] = {"rows": len(pairs_all), "rows_with_a_moved_median": i2_bad, "pass": i2_bad == 0}
    groups = {
        "size": {s: [p for p in rows if size_bin(p[0]["avg5"]) == s] for s in gs.SIZE},
        "type": {t: [p for p in rows if p[0]["t"] == t] for t in ("rural", "suburban", "urban")},
        "phase": {"expansion (start years 2010-2019)": [p for p in rows if p[0]["o"] <= 2019], "other (start year 2020)": [p for p in rows if p[0]["o"] == 2020]},
        "horizon": {f"year {h}": [p for p in ann if p[0]["h"] == h] for h in range(1, 6)},
    }
    table, gfail = [], []
    for dim, gsx in groups.items():
        an = dim == "horizon"
        for name, ps in gsx.items():
            row = {"breakdown": dim, "bin": name}
            for lev in (80, 50):
                b = cov_b(ps, lev, f"{dim}|{name}|{lev}", an)
                d0, d1 = band_dist(b["champion"], lev), band_dist(b["candidate"], lev)
                ok = (d1 == 0) if d0 == 0 else (d1 - d0 <= 0.02 and d1 - d0 <= 2 * b["se"])
                row[f"coverage_{lev}"] = {**b, "C2": "pass" if ok else "fail", "D191_beside": "pass" if d1 - d0 <= b["se"] else "fail"}
                if not ok and not (dim == "size" and name == "under 20"):
                    gfail.append(f"{dim} {name} {lev}%")
            w = no_worse(wis_b(ps, f"{dim}|{name}|wis", an), 0.01, relative=True)
            row["wis"] = w
            if w["D211"] == "fail" and not (dim == "size" and name == "under 20"):
                gfail.append(f"{dim} {name} WIS")
            table.append(row)
    out["G_groups"] = table
    out["G_pass"], out["G_failures"] = not gfail, gfail
    # state rows (within-draw sums), scored start years, masked out
    sQc = {(r["o"], r["s"]): r for r in tc["rows"]}
    sQg = {(r["o"], r["s"]): r for r in tg["rows"]}
    st = [(sQc[k], sQg[k]) for k in sQc if k[0] in SCORED and k[1] not in drop]
    le = lambda r: math.log((r["a"] + 1) / (r["q"]["p50"] + 1))
    out["S_abs_bias"] = no_worse(gs.boot([(a["s"], le(a), le(b)) for a, b in st], "Sb", lambda xs: (abs(median(p[1] for p in xs)), abs(median(p[2] for p in xs)))), 0.02)
    out["S_mae"] = no_worse(gs.boot([(a["s"], abs(le(a)), abs(le(b))) for a, b in st], "Sm"), 0.03, relative=True)
    out["S_wis"] = no_worse(gs.boot([(a["s"], wis19(a["a"], a["q"]), wis19(b["a"], b["q"])) for a, b in st], "Sw"), 0.03, relative=True)
    out["S_is80"] = no_worse(gs.boot([(a["s"], iscore(L(a["a"]), L(a["q"]["p10"]), L(a["q"]["p90"]), 0.2), iscore(L(b["a"]), L(b["q"]["p10"]), L(b["q"]["p90"]), 0.2)) for a, b in st], "Si"), 0.03, relative=True)
    for lev in (80, 50):
        nom = lev / 100
        b = gs.boot([(a["s"], hits(a, lev), hits(b, lev)) for a, b in st], f"Sc{lev}", lambda xs, nom=nom: (abs(sum(p[1] for p in xs) / len(xs) - nom), abs(sum(p[2] for p in xs) / len(xs) - nom)))
        out[f"S_cov{lev}"] = {**no_worse(b, 0.03), "coverage": [cov_b(st, lev, f"Scc{lev}")[k] for k in ("champion", "candidate")]}
    rel = [abs(b["q"][k] / a["q"][k] - 1) for a, b in st for k in ("p10", "p50", "p90") if a["q"][k] > 0]
    out["S_max_relative_change_p10_p50_p90"] = round(max(rel), 6)
    shc = {(r["o"], r["s"], r["h"]): r for r in sc["state_rows"]}
    shg = {(r["o"], r["s"], r["h"]): r for r in sg["state_rows"]}
    sa = [(shc[k], shg[k]) for k in shc if k[0] in SCORED and k[1] not in drop and k in shg]
    rep = lambda ps, an=False: {lev: [round(sum(hits(a, lev, an) for a, _ in ps) / len(ps), 3), round(sum(hits(b, lev, an) for _, b in ps) / len(ps), 3), len(ps)] for lev in (80, 50)}
    out["state_level_reported"] = {"overall": rep(st), "expansion (start years 2010-2019)": rep([p for p in st if p[0]["o"] <= 2019]),
                                   "other (start year 2020)": rep([p for p in st if p[0]["o"] == 2020]),
                                   **{f"year {h}": rep([p for p in sa if p[0]["h"] == h], True) for h in range(1, 6)},
                                   "note": "[champion, candidate, rows]; size and type are county attributes"}
    out["county_overall_reported"] = {lev: [round(sum(hits(a, lev) for a, _ in rows) / len(rows), 3), round(sum(hits(b, lev) for _, b in rows) / len(rows), 3), len(rows)] for lev in (80, 50)}
    # C1: humming gating rows (E-058 start years, all states, as humming)
    e58 = [p for p in pairs_all if p[0]["o"] in E058]
    s58 = [(sQc[k], sQg[k]) for k in sQc if k[0] in E058]
    c1 = {}
    for name, ps in (("county", e58), ("state", s58)):
        for lev in (80, 50):
            c0 = sum(hits(a, lev) for a, _ in ps) / len(ps)
            c1_ = sum(hits(b, lev) for _, b in ps) / len(ps)
            s0, s1 = band_dist(c0, lev) == 0, band_dist(c1_, lev) == 0
            c1[f"{name}_{lev}"] = {"champion": round(c0, 3), "candidate": round(c1_, 3), "pass": s1 or not s0}
    out["C1"] = c1
    nw = ["U1_under20_annual_wis", "U2_under20_cov50_distance", "U3_under20_annual_abs_bias", "S_abs_bias", "S_mae", "S_wis", "S_is80", "S_cov80", "S_cov50"]
    y1 = next(r for r in table if r["breakdown"] == "horizon" and r["bin"] == "year 1")["coverage_50"]
    out["Y1_year1_cov50"] = y1
    gates = {"T1": out["T1_under20_wis"]["pass"], "T2": out["T2_under20_cov80_distance"]["pass"], "U3_identity": out["U3_annual_medians_identical"]["pass"],
             "Y1": y1["C2"] == "pass",
             "I1": out["I1_identity_not_parameterised"]["pass"], "I2": out["I2_medians_identical"]["pass"], "G": out["G_pass"],
             "C1": all(v["pass"] for v in c1.values()), **{k: out[k]["D211"] == "pass" for k in nw}}
    out["gates"] = gates
    out["adopt"] = all(gates.values())
    doc = {"experiment": "E-165", "decision": "D-221", "rule": "D-211 (fixed margins plus a 2-SE guard); D-191 verdicts beside",
           "command": COMMAND, "excluded": "the masked states (D-157) from every figure except C1; sealed county-years dropped at load",
           "inputs_sha256": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in ("rows_champ.json", "rows_g3.json", "short_champ.json", "short_g3.json", "state_champ.json", "state_g3.json", "params.json")},
           "decision_outcome": "ADOPT" if out["adopt"] else "REJECT: production unchanged", **out}
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(gates, indent=1), doc["decision_outcome"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
