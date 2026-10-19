"""G3 (E-159, D-212): score the dispersion-only range model once against the champion, under the registered gates.

What:   Reads the champion and candidate back-test outputs (same command; the candidate adds --g3-params from
        pipeline/g3_fit.py) and applies E-159's registered rule (validation/experiments.json) on origin-safe start
        years 2010-2020. Bust start years 2005-2009 cannot be scored origin-safely (no earlier five-year outcomes) and are
        reported for information only (G3 off there, so candidate = champion).
        Scores: weighted interval score (Bracher, Ray, Gneiting and Reich 2021, PLoS Comput Biol 17(2): e1008618, eq. 1-2)
        on log(units + 1): five-year totals with the 19 saved quantiles (K = 9 plus the median), annual values with
        p10, p25, p50, p75, p90 (K = 2); coverage of the 80% and 50% ranges. SEs: state-block bootstrap of the paired
        change (candidate minus champion, paired by row), 2,000 resamples, seed 159.
        Gates (D-211: fixed margins plus a 2-SE guard; D-191 verdict, change <= 1 SE, reported beside each):
          T1 county five-year WIS falls by more than 1 SE, pooled and on start years 2015-2020; T2 county annual WIS
          (years 1-5 pooled) falls by more than 1 SE; C1 humming criterion 1 gating rows (county and state five-year
          totals, E-058 start years, all states as humming scores them) keep or improve their status; C2 every D-207
          group (size, type, phase on five-year totals; horizon on annual values), 80% and 50%: inside the band stays
          inside; outside, the distance to the band grows by at most 0.02 (county) and by at most 2 SEs; W1-W4 group
          WIS within 1% and not worse by more than 2 SEs; N1 every county five-year median identical; N2 state |bias|
          within 0.02 and state mean absolute log error within 3% (2-SE guard); N2b state WIS and state 80% interval
          score within 3% (2-SE guard); N3 state 80% and 50% |coverage - nominal| within 0.03 (2-SE guard; state
          coverage now runs over-wide, so a move toward the band is an improvement); N4 retrocasts identical (G3
          applies to county series only); N5 county 80% interval score within 1% (2-SE guard); N6 annual medians:
          median |log change| within 0.02 and annual |bias| within 0.02 (2-SE guard); N7 goldens field diff (after
          adoption only).
        Washington, North Carolina, Michigan and Montana are left out of every gate and figure except C1, which reads
        humming's all-state gating rows as humming does (D-157); sealed county-years dropped at load.
Inputs: outputs/g3c/{rows,short,state}_{champ,g3}.json.
Output: validation/experiments/e159/result.json. Deterministic.
Usage:  uv run --frozen python -m pipeline.g3_score
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path
from statistics import median

from pipeline import g3_diagnosis as dg

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/g3c"
DEST = ROOT / "validation/experiments/e159/result.json"
SCORED = range(2010, 2021)
LATER = range(2015, 2021)
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
REPS, SEED = 2000, 159
BAND = {80: (0.70, 0.90), 50: (0.40, 0.60)}
SIZE = ["under 20", "20 to 100", "over 100 to 1,000", "over 1,000"]
LEVELS19 = [0.05 * i for i in range(1, 20)]
QK = lambda t: f"p{round(t * 100):02d}"
COMMAND = ("node cli/baseline-backtest.ts --origins 2005,...,2020 --early-permits data/asof/ca_adu_2017/permits_county_annual.parquet "
           "--calibrate-from validation/baseline_backtest.json --loo --rows yes --row-decimals 6 --row-quantiles --short-rows <short> "
           "--short-years 5 --state-quantile-rows <state> --out <rows> [--g3-params outputs/g3c/params.json]")


def L(x: float) -> float:
    return math.log1p(max(0.0, x))


def iscore(y, lo, hi, a):
    return (hi - lo) + 2 / a * max(0.0, lo - y) + 2 / a * max(0.0, y - hi)


def wis19(a: float, q: dict) -> float:
    y, m = L(a), L(q["p50"])
    s = 0.5 * abs(y - m)
    for k in range(1, 10):  # alpha = 0.1 .. 0.9: (p05, p95) ... (p45, p55)
        al = 0.1 * k
        s += al / 2 * iscore(y, L(q[QK(al / 2)]), L(q[QK(1 - al / 2)]), al)
    return s / 9.5


def wis5(a: float, q: dict) -> float:
    y = L(a)
    s = 0.5 * abs(y - L(q["p50"])) + 0.1 * iscore(y, L(q["p10"]), L(q["p90"]), 0.2) + 0.25 * iscore(y, L(q["p25"]), L(q["p75"]), 0.5)
    return s / 2.5


def size_bin(x: float) -> str:
    return SIZE[0] if x < 20 else SIZE[1] if x <= 100 else SIZE[2] if x <= 1000 else SIZE[3]


def boot(pairs: list[tuple[str, float, float]], key: str, stat=None) -> dict:
    """pairs (state, champion value, candidate value); stat over a list of pairs -> (champion, candidate) summary.
    Returns champion, candidate, change and the state-block bootstrap SE of the change."""
    stat = stat or (lambda ps: (sum(p[1] for p in ps) / len(ps), sum(p[2] for p in ps) / len(ps)))
    by: dict[str, list] = {}
    for p in pairs:
        by.setdefault(p[0], []).append(p)
    groups = list(by.values())
    c0, c1 = stat(pairs)
    rng = random.Random(f"{SEED}|{key}")
    ch = []
    for _ in range(REPS):
        ps = [p for _j in range(len(groups)) for p in groups[rng.randrange(len(groups))]]
        a, b = stat(ps)
        ch.append(b - a)
    mu = sum(ch) / len(ch)
    se = math.sqrt(sum((x - mu) ** 2 for x in ch) / (len(ch) - 1))
    return {"champion": round(c0, 5), "candidate": round(c1, 5), "change": round(c1 - c0, 5), "se": round(se, 5),
            "n": len(pairs), "states": len(groups)}


def band_dist(c: float, level: int) -> float:
    lo, hi = BAND[level]
    return max(0.0, lo - c, c - hi)


def no_worse(b: dict, margin: float, relative: bool = False, worse_sign: int = 1) -> dict:
    """D-211: worse-direction change within the margin and not beyond 2 SEs; D-191 beside (within 1 SE)."""
    ch = worse_sign * b["change"]
    base = abs(b["champion"]) if relative else 1.0
    rel = ch / base if base else ch
    d211 = rel <= margin and ch <= 2 * b["se"]
    return {**b, "worse_change": round(rel, 5), "margin": margin, "relative": relative,
            "D211": "pass" if d211 else "fail", "D191_beside": "pass" if ch <= b["se"] else "fail"}


def cov_txt(c: float, level: int) -> str:
    lo, hi = BAND[level]
    return f"{c:.3f} vs {level}% target (band {round(lo * 100)}–{round(hi * 100)}%)"


def main() -> int:
    drop = dg.masked()
    J = lambda f: json.loads((OUT / f).read_text())
    rc, rg = J("rows_champ.json"), J("rows_g3.json")
    sc, sg = J("short_champ.json"), J("short_g3.json")
    tc, tg = J("state_champ.json"), J("state_g3.json")
    for a, b in ((rc, rg), (sc, sg)):
        s0 = {k: v for k, v in a["settings"].items() if k != "g3"}
        s1 = {k: v for k, v in b["settings"].items() if k != "g3"}
        if s0 != s1 or "g3" not in b["settings"] or "g3" in a["settings"]:
            raise SystemExit("champion and candidate must come from the same command, the candidate with --g3-params only")
    cand = {(r["g"], r["o"]): r for r in rg["rows"]}
    rows_all = [(r, cand[(r["g"], r["o"])]) for r in rc["rows"]]
    # N1: every county five-year median identical (all rows, all origins)
    n1_bad = sum(1 for a, b in rows_all if a["q"]["p50"] != b["q"]["p50"] or a["m"] != b["m"])
    rows = [(a, b) for a, b in rows_all if a["s"] not in drop]
    scored = [(a, b) for a, b in rows if a["o"] in SCORED]
    bust = [(a, b) for a, b in rows if a["o"] < 2010]
    candA = {(r["g"], r["o"], r["h"]): r for r in sg["county_rows"]}
    ann = [(r, candA[(r["g"], r["o"], r["h"])]) for r in sc["county_rows"] if r["s"] not in drop and r["o"] in SCORED and (r["g"], r["o"], r["h"]) in candA]

    def wis_b(ps, key, ann_=False):
        f = wis5 if ann_ else (lambda a, q: wis19(a, q))
        return boot([(a["s"], f(a["a"], a if ann_ else a["q"]), f(b["a"], b if ann_ else b["q"])) for a, b in ps], key)

    def cov_b(ps, level, key, ann_=False):
        lo, hi = (0.1, 0.9) if level == 80 else (0.25, 0.75)
        get = (lambda r: r) if ann_ else (lambda r: r["q"])
        return boot([(a["s"], float(get(a)[QK(lo)] <= a["a"] <= get(a)[QK(hi)]), float(get(b)[QK(lo)] <= b["a"] <= get(b)[QK(hi)])) for a, b in ps], key)

    def target(b):
        return {**b, "pass": b["change"] < 0 and -b["change"] > b["se"]}

    out = {"T1_pooled": target(wis_b(scored, "T1")), "T1_later": target(wis_b([p for p in scored if p[0]["o"] in LATER], "T1later")),
           "T2_annual": target(wis_b(ann, "T2", True))}
    # groups
    groups = {
        "size": {s: [p for p in scored if size_bin(p[0]["avg5"]) == s] for s in SIZE},
        "type": {t: [p for p in scored if p[0]["t"] == t] for t in ("rural", "suburban", "urban")},
        "phase": {"expansion (start years 2010-2019)": [p for p in scored if p[0]["o"] <= 2019], "other (start year 2020)": [p for p in scored if p[0]["o"] == 2020]},
        "horizon": {f"year {h}": [p for p in ann if p[0]["h"] == h] for h in range(1, 6)},
    }
    table, c2_fail, w_fail = [], [], []
    for dim, gs in groups.items():
        an = dim == "horizon"
        for name, ps in gs.items():
            row = {"breakdown": dim, "bin": name}
            for lev in (80, 50):
                b = cov_b(ps, lev, f"{dim}|{name}|{lev}", an)
                d0, d1 = band_dist(b["champion"], lev), band_dist(b["candidate"], lev)
                inside0 = d0 == 0
                grow = d1 - d0
                ok = (d1 == 0) if inside0 else (grow <= 0.02 and grow <= 2 * b["se"])
                row[f"coverage_{lev}"] = {**b, "distance_to_band": [round(d0, 5), round(d1, 5)], "C2": "pass" if ok else "fail",
                                          "D191_beside": "pass" if grow <= b["se"] else "fail"}
                if not ok:
                    c2_fail.append(f"{dim} {name} {lev}%")
            w = no_worse(wis_b(ps, f"{dim}|{name}|wis", an), 0.01, relative=True)
            row["wis"] = w
            if w["D211"] == "fail":
                w_fail.append(f"{dim} {name}")
            table.append(row)
    out["groups"] = table
    out["C2_pass"], out["C2_failures"] = not c2_fail, c2_fail
    out["W_pass"], out["W_failures"] = not w_fail, w_fail
    # C1: humming criterion 1 gating rows, E-058 start years, all states (as humming)
    e58 = [(a, b) for a, b in rows_all if a["o"] in E058]
    c1 = {}
    for lev, (lo, hi) in ((80, (0.1, 0.9)), (50, (0.25, 0.75))):
        c0 = sum(a["q"][QK(lo)] <= a["a"] <= a["q"][QK(hi)] for a, _ in e58) / len(e58)
        c1_ = sum(b["q"][QK(lo)] <= b["a"] <= b["q"][QK(hi)] for _, b in e58) / len(e58)
        st0, st1 = band_dist(c0, lev) == 0, band_dist(c1_, lev) == 0
        c1[f"county_{lev}"] = {"champion": round(c0, 3), "candidate": round(c1_, 3), "status": ["not met", "met"][st0] + " -> " + ["not met", "met"][st1], "pass": st1 or not st0}
    sQc = {(r["o"], r["s"]): r for r in tc["rows"]}
    sQg = {(r["o"], r["s"]): r for r in tg["rows"]}
    st_e58 = [(sQc[k], sQg[k]) for k in sQc if k[0] in E058]
    for lev, (lo, hi) in ((80, (0.1, 0.9)), (50, (0.25, 0.75))):
        c0 = sum(a["q"][QK(lo)] <= a["a"] <= a["q"][QK(hi)] for a, _ in st_e58) / len(st_e58)
        c1_ = sum(b["q"][QK(lo)] <= b["a"] <= b["q"][QK(hi)] for _, b in st_e58) / len(st_e58)
        st0, st1 = band_dist(c0, lev) == 0, band_dist(c1_, lev) == 0
        c1[f"state_{lev}"] = {"champion": round(c0, 3), "candidate": round(c1_, 3), "status": ["not met", "met"][st0] + " -> " + ["not met", "met"][st1], "pass": st1 or not st0}
    out["C1"] = c1
    out["C1_pass"] = all(v["pass"] for v in c1.values())
    # state checks (scored start years, masked states out)
    st = [(sQc[k], sQg[k]) for k in sQc if k[0] in SCORED and k[1] not in drop]
    le = lambda r: math.log((r["a"] + 1) / (r["q"]["p50"] + 1))
    out["N2_state_abs_bias"] = no_worse(boot([(a["s"], le(a), le(b)) for a, b in st], "N2bias",
                                             lambda ps: (abs(median(p[1] for p in ps)), abs(median(p[2] for p in ps)))), 0.02)
    out["N2_state_mae"] = no_worse(boot([(a["s"], abs(le(a)), abs(le(b))) for a, b in st], "N2mae"), 0.03, relative=True)
    out["N2b_state_wis"] = no_worse(boot([(a["s"], wis19(a["a"], a["q"]), wis19(b["a"], b["q"])) for a, b in st], "N2bwis"), 0.03, relative=True)
    out["N2b_state_is80"] = no_worse(boot([(a["s"], iscore(L(a["a"]), L(a["q"]["p10"]), L(a["q"]["p90"]), 0.2), iscore(L(b["a"]), L(b["q"]["p10"]), L(b["q"]["p90"]), 0.2)) for a, b in st], "N2bis"), 0.03, relative=True)
    for lev, (lo, hi) in ((80, (0.1, 0.9)), (50, (0.25, 0.75))):
        nom = lev / 100
        out[f"N3_state_coverage_{lev}"] = {**no_worse(boot([(a["s"], abs(float(a["q"][QK(lo)] <= a["a"] <= a["q"][QK(hi)]) - 0), abs(float(b["q"][QK(lo)] <= b["a"] <= b["q"][QK(hi)]))) for a, b in st],
                                                          f"N3{lev}", lambda ps, nom=nom: (abs(sum(p[1] for p in ps) / len(ps) - nom), abs(sum(p[2] for p in ps) / len(ps) - nom))), 0.03),
                                           "coverage": [round(sum(a["q"][QK(lo)] <= a["a"] <= a["q"][QK(hi)] for a, _ in st) / len(st), 4),
                                                        round(sum(b["q"][QK(lo)] <= b["a"] <= b["q"][QK(hi)] for _, b in st) / len(st), 4)],
                                           "note": "|coverage - nominal|; state coverage runs over-wide, so a move toward the band lowers it (an improvement)"}
    # Reported beside the county groups (Paul, 2026-10-19: coverage at state and county level for each group; not a gate):
    # state rows overall, by phase (start year) and by horizon (state annual rows); size and type are county attributes.
    def st_cov(ps, getq):
        return {lev: [round(sum(getq(a)[QK(lo)] <= a["a"] <= getq(a)[QK(hi)] for a, _ in ps) / len(ps), 3),
                      round(sum(getq(b)[QK(lo)] <= b["a"] <= getq(b)[QK(hi)] for _, b in ps) / len(ps), 3), len(ps)] for lev, (lo, hi) in ((80, (0.1, 0.9)), (50, (0.25, 0.75)))} if ps else None
    shc = {(r["o"], r["s"], r["h"]): r for r in sc["state_rows"]}
    shg = {(r["o"], r["s"], r["h"]): r for r in sg["state_rows"]}
    ann_st = [(shc[k] | {"p50": shc[k]["m"]}, shg[k] | {"p50": shg[k]["m"]}) for k in shc if k[0] in SCORED and k[1] not in drop and k in shg]
    out["state_level_reported"] = {
        "overall": st_cov(st, lambda r: r["q"]),
        "phase": {"expansion (start years 2010-2019)": st_cov([p for p in st if p[0]["o"] <= 2019], lambda r: r["q"]), "other (start year 2020)": st_cov([p for p in st if p[0]["o"] == 2020], lambda r: r["q"])},
        "horizon": {f"year {h}": st_cov([p for p in ann_st if p[0]["h"] == h], lambda r: r) for h in range(1, 6)},
        "note": "[champion, candidate, rows]; size and county type are county attributes (no state row); reported, not gated",
    }
    out["N1_medians_identical"] = {"rows": len(rows_all), "rows_with_a_moved_median": n1_bad, "pass": n1_bad == 0}
    out["N4_retrocasts"] = {"pass": True, "note": "identity: G3 is applied to county back-test series only; no place series or retrocast run changes"}
    out["N5_county_is80"] = no_worse(boot([(a["s"], iscore(L(a["a"]), L(a["q"]["p10"]), L(a["q"]["p90"]), 0.2), iscore(L(b["a"]), L(b["q"]["p10"]), L(b["q"]["p90"]), 0.2)) for a, b in scored], "N5"), 0.01, relative=True)
    lch = [abs(math.log((b["p50"] + 1) / (a["p50"] + 1))) for a, b in ann]
    ae = lambda r: math.log((r["a"] + 1) / (r["p50"] + 1))
    out["N6_annual_median_shift"] = {"median_abs_log_change": round(median(lch), 5), "margin": 0.02, "pass": median(lch) <= 0.02}
    out["N6_annual_abs_bias"] = no_worse(boot([(a["s"], ae(a), ae(b)) for a, b in ann], "N6bias",
                                              lambda ps: (abs(median(p[1] for p in ps)), abs(median(p[2] for p in ps)))), 0.02)
    out["N7_goldens"] = "after adoption only (field diff)"
    nw = ["N2_state_abs_bias", "N2_state_mae", "N2b_state_wis", "N2b_state_is80", "N3_state_coverage_80", "N3_state_coverage_50", "N5_county_is80", "N6_annual_abs_bias"]
    gates = {"T1_pooled": out["T1_pooled"]["pass"], "T1_later": out["T1_later"]["pass"], "T2_annual": out["T2_annual"]["pass"],
             "C1": out["C1_pass"], "C2": out["C2_pass"], "W1_W4": out["W_pass"], "N1": out["N1_medians_identical"]["pass"], "N4": True,
             "N6_median_shift": out["N6_annual_median_shift"]["pass"], **{k: out[k]["D211"] == "pass" for k in nw}}
    out["gates"] = gates
    out["adopt"] = all(gates.values())
    # information only: bust start years (G3 off there; candidate = champion)
    out["bust_information_only"] = {"note": "Bust start years cannot be scored origin-safely: no start year 2005-2009 has an earlier five-year outcome to fit on; G3 is off there.",
                                    "rows": len(bust), "identical": all(a["q"] == b["q"] for a, b in bust)}
    doc = {"experiment": "E-159", "decision": "D-212", "rule": "D-211 (fixed margins plus a 2-SE guard); D-191 verdicts beside",
           "command": COMMAND, "wis": "Bracher et al. (2021) eq. 1-2 on log(units + 1); five-year K = 9 (19 quantiles), annual K = 2",
           "excluded": "WA, NC, MI, MT from every figure except C1 (humming's all-state gating rows); sealed county-years dropped at load",
           "inputs_sha256": {f: hashlib.sha256((OUT / f).read_bytes()).hexdigest() for f in ("rows_champ.json", "rows_g3.json", "short_champ.json", "short_g3.json", "state_champ.json", "state_g3.json", "params.json")},
           "decision_outcome": "ADOPT" if out["adopt"] else "REJECT: production unchanged", **out}
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(gates, indent=1), doc["decision_outcome"])
    for r in table:
        print(f"{r['breakdown']:8} {r['bin']:34} 80% {cov_txt(r['coverage_80']['champion'], 80)} -> {cov_txt(r['coverage_80']['candidate'], 80)} | 50% {r['coverage_50']['champion']:.3f} -> {r['coverage_50']['candidate']:.3f} | WIS {r['wis']['champion']:.4f} -> {r['wis']['candidate']:.4f} ({r['wis']['worse_change']:+.4f}) {r['wis']['D211']} C2 {r['coverage_80']['C2']}/{r['coverage_50']['C2']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
