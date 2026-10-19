"""G2 (D-215): score one signal's state drift once against the champion, under its registered gates (E-160 onward).

What:   Reads outputs/g2/champion/* and outputs/g2/<signal>/* (pipeline/g2_signals.py: the same back-test command, the
        candidate adding --cycle-drift) and applies the registration's rule (validation/experiments.json):
          T1 county five-year WIS (pooled start years 2005-2020) falls by more than 1 SE; T2 state five-year WIS falls
          by more than 1 SE; C1 humming criterion 1 gating rows (origin-safe widths, start years 2016, 2018, 2019;
          county and state 80%) keep or improve their status; C2 every county group (size, type, phase, horizon), 80%
          and 50%: inside the band stays inside, outside the distance grows by at most 0.02 and 2 SEs; W county WIS by
          group within 1% (2-SE guard); B |median log error| by county type and by phase within 0.02 (2-SE guard);
          S county mean absolute log error within 1%, state within 3% (2-SE guard), skill against last3 (county)
          reported; N state WIS within 3% and state 80% / 50% |coverage - nominal| within 0.03 (2-SE guard);
          R retrocasts: mean interval score over actual within 5% and no case leaves its 80% range.
        D-211 margins plus the 2-SE guard; the D-191 verdict (worse by at most 1 SE) is reported beside each check.
        WIS: Bracher et al. (2021) eq. 1-2 on log(units + 1), five-year K = 9, annual K = 2. SEs: state-block
        bootstrap of the paired change, 2,000 resamples, seed of the signal. The four no-inspection states (D-157)
        are left out of every figure except C1 (humming's all-state gating rows); sealed county-years are dropped by
        the back-test.
Output: validation/experiments/e<NNN>/result.json. Deterministic.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from statistics import median

from pipeline import g3_score as G
from pipeline.g2_signals import ORIGINS, SIGNALS, out_dir, val_dir
from pipeline.g3_diagnosis import masked

ROOT = Path(__file__).resolve().parent.parent
BUST, EXPANSION, LAST = range(2005, 2010), range(2010, 2020), range(2020, 2021)
I80, I50 = 7, 4  # index of the 0.8 and 0.5 levels in the humming cells' coverage lists (levels 0.1 .. 0.9)


def L(x: float) -> float:
    return math.log1p(max(0.0, x))


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def main(sig: str) -> int:
    G.SEED = SIGNALS[sig]["seed"]
    drop = masked()
    C, K = out_dir("champion"), out_dir(sig)
    J = lambda d, f: json.loads((d / f).read_text())
    rc, rg, sc, sg, tc, tg = J(C, "rows.json"), J(K, "rows.json"), J(C, "short.json"), J(K, "short.json"), J(C, "state.json"), J(K, "state.json")
    strip = lambda s: {k: v for k, v in s.items() if "cycle" not in k.lower() and "drift" not in k.lower()}
    for a, b in ((rc, rg), (sc, sg)):
        if strip(a["settings"]) != strip(b["settings"]):
            raise SystemExit("champion and candidate must come from the same command; the candidate adds --cycle-drift only")
    cand = {(r["g"], r["o"]): r for r in rg["rows"]}
    rows = [(r, cand[(r["g"], r["o"])]) for r in rc["rows"] if r["s"] not in drop and r["o"] in ORIGINS and (r["g"], r["o"]) in cand]
    candA = {(r["g"], r["o"], r["h"]): r for r in sg["county_rows"]}
    ann = [(r, candA[(r["g"], r["o"], r["h"])]) for r in sc["county_rows"] if r["s"] not in drop and r["o"] in ORIGINS and (r["g"], r["o"], r["h"]) in candA]
    sQc, sQg = {(r["o"], r["s"]): r for r in tc["rows"]}, {(r["o"], r["s"]): r for r in tg["rows"]}
    st = [(sQc[k], sQg[k]) for k in sQc if k[0] in ORIGINS and k[1] not in drop and k in sQg]

    def wis_b(ps, key, ann_=False):
        f = G.wis5 if ann_ else (lambda a, q: G.wis19(a, q))
        return G.boot([(a["s"], f(a["a"], a if ann_ else a["q"]), f(b["a"], b if ann_ else b["q"])) for a, b in ps], key)

    def cov_b(ps, level, key, ann_=False):
        lo, hi = (0.1, 0.9) if level == 80 else (0.25, 0.75)
        get = (lambda r: r) if ann_ else (lambda r: r["q"])
        return G.boot([(a["s"], float(get(a)[G.QK(lo)] <= a["a"] <= get(a)[G.QK(hi)]), float(get(b)[G.QK(lo)] <= b["a"] <= get(b)[G.QK(hi)])) for a, b in ps], key)

    def improves(b):
        return {**b, "pass": b["change"] < 0 and -b["change"] > b["se"]}

    out: dict = {}
    out["T1_county_wis"] = improves(wis_b(rows, "T1"))
    out["T2_state_wis"] = improves(G.boot([(a["s"], G.wis19(a["a"], a["q"]), G.wis19(b["a"], b["q"])) for a, b in st], "T2"))
    phase = lambda o: "bust (start years 2005-2009)" if o in BUST else "expansion (start years 2010-2019)" if o in EXPANSION else "2020"
    groups = {
        "size": {s: [p for p in rows if G.size_bin(p[0]["avg5"]) == s] for s in G.SIZE},
        "type": {t: [p for p in rows if p[0]["t"] == t] for t in ("rural", "suburban", "urban")},
        "phase": {ph: [p for p in rows if phase(p[0]["o"]) == ph] for ph in ("bust (start years 2005-2009)", "expansion (start years 2010-2019)", "2020")},
        "horizon": {f"year {h}": [p for p in ann if p[0]["h"] == h] for h in range(1, 6)},
    }
    table, c2_fail, w_fail = [], [], []
    for dim, gs in groups.items():
        an = dim == "horizon"
        for name, ps in gs.items():
            if not ps:
                continue
            row = {"breakdown": dim, "bin": name, "rows": len(ps)}
            for lev in (80, 50):
                b = cov_b(ps, lev, f"{dim}|{name}|{lev}", an)
                d0, d1 = G.band_dist(b["champion"], lev), G.band_dist(b["candidate"], lev)
                grow = d1 - d0
                ok = (d1 == 0) if d0 == 0 else (grow <= 0.02 and grow <= 2 * b["se"])
                row[f"coverage_{lev}"] = {**b, "distance_to_band": [round(d0, 5), round(d1, 5)], "C2": "pass" if ok else "fail",
                                          "D191_beside": "pass" if grow <= b["se"] else "fail"}
                if not ok:
                    c2_fail.append(f"{dim} {name} {lev}%")
            w = G.no_worse(wis_b(ps, f"{dim}|{name}|wis", an), 0.01, relative=True)
            row["wis"] = w
            if w["D211"] == "fail":
                w_fail.append(f"{dim} {name}")
            if dim in ("type", "phase"):
                row["abs_bias"] = G.no_worse(G.boot([(a["s"], le(a["a"], a["q"]["p50"]), le(b["a"], b["q"]["p50"])) for a, b in ps], f"{dim}|{name}|bias",
                                                    lambda q: (abs(median(p[1] for p in q)), abs(median(p[2] for p in q)))), 0.02)
                row["median_log_error"] = [round(median(le(a["a"], a["q"]["p50"]) for a, _ in ps), 4), round(median(le(b["a"], b["q"]["p50"]) for _, b in ps), 4)]
            table.append(row)
    out["groups"] = table
    out["C2_pass"], out["C2_failures"] = not c2_fail, c2_fail
    out["W_pass"], out["W_failures"] = not w_fail, w_fail
    b_fail = [f"{r['breakdown']} {r['bin']}" for r in table if "abs_bias" in r and r["abs_bias"]["D211"] == "fail"]
    out["B_pass"], out["B_failures"] = not b_fail, b_fail
    # C1: humming criterion 1 gating rows, origin-safe widths
    hc, hg = J(C, "hr_rolling.json"), J(K, "hr_rolling.json")
    c1 = {}
    for lvl in ("county", "state"):
        a, b = hc["cells"][f"{lvl}|total|all"]["coverage"][I80], hg["cells"][f"{lvl}|total|all"]["coverage"][I80]
        s0, s1 = G.band_dist(a, 80) == 0, G.band_dist(b, 80) == 0
        c1[f"{lvl}_80"] = {"champion": a, "candidate": b, "champion_txt": G.cov_txt(a, 80), "candidate_txt": G.cov_txt(b, 80),
                           "status": ["not met", "met"][s0] + " -> " + ["not met", "met"][s1],
                           "pass": s1 or not s0}  # as registered: keep or improve the status
    out["C1"], out["C1_pass"] = c1, all(v["pass"] for v in c1.values())
    # S: skill
    out["S_county_mae"] = G.no_worse(G.boot([(a["s"], abs(le(a["a"], a["q"]["p50"])), abs(le(b["a"], b["q"]["p50"]))) for a, b in rows], "Smae"), 0.01, relative=True)
    out["S_state_mae"] = G.no_worse(G.boot([(a["s"], abs(le(a["a"], a["q"]["p50"])), abs(le(b["a"], b["q"]["p50"]))) for a, b in st], "Smaest"), 0.03, relative=True)
    mae = lambda xs: sum(xs) / len(xs)
    l3 = [(a, b) for a, b in rows if a.get("last3") is not None]  # same rows for all three figures
    srow = {(r["o"], r["s"]): r for r in json.loads((ROOT / "validation/experiments/e137/state_series.json").read_text())["rows"]}
    s1 = [(a, b, srow[(a["o"], a["s"])]["last1"]) for a, b in st if srow.get((a["o"], a["s"]), {}).get("last1") is not None]
    out["S_skill_reported"] = {
        "county_vs_last3": {"rows": len(l3), "mae_last3": round(mae([abs(le(a["a"], a["last3"])) for a, _ in l3]), 5),
                            "mae_champion": round(mae([abs(le(a["a"], a["q"]["p50"])) for a, _ in l3]), 5), "mae_candidate": round(mae([abs(le(b["a"], b["q"]["p50"])) for _, b in l3]), 5)},
        "state_vs_last1": {"rows": len(s1), "mae_last1_x5": round(mae([abs(le(a["a"], 5 * l1)) for a, _, l1 in s1]), 5),
                           "mae_champion": round(mae([abs(le(a["a"], a["q"]["p50"])) for a, _, _ in s1]), 5), "mae_candidate": round(mae([abs(le(b["a"], b["q"]["p50"])) for _, b, _ in s1]), 5)}}
    # N: state interval and coverage checks
    out["N_state_wis"] = G.no_worse(G.boot([(a["s"], G.wis19(a["a"], a["q"]), G.wis19(b["a"], b["q"])) for a, b in st], "Nwis"), 0.03, relative=True)
    for lev, (lo, hi) in ((80, (0.1, 0.9)), (50, (0.25, 0.75))):
        nom = lev / 100
        inside = lambda r: float(r["q"][G.QK(lo)] <= r["a"] <= r["q"][G.QK(hi)])
        out[f"N_state_coverage_{lev}"] = {**G.no_worse(G.boot([(a["s"], inside(a), inside(b)) for a, b in st], f"Ncov{lev}",
                                                              lambda q, nom=nom: (abs(sum(p[1] for p in q) / len(q) - nom), abs(sum(p[2] for p in q) / len(q) - nom))), 0.03),
                                          "coverage": [round(sum(inside(a) for a, _ in st) / len(st), 4), round(sum(inside(b) for _, b in st) / len(st), 4)]}
    # R: retrocasts
    retro = J(K, "retro.json")
    c0 = {r["case"]: r for r in retro if r["candidate"] == "champion"}
    c1r = {r["case"]: r for r in retro if r["candidate"] == sig}
    is0, is1 = sum(r["is_over_actual"] for r in c0.values()) / len(c0), sum(r["is_over_actual"] for r in c1r.values()) / len(c1r)
    left = [k for k in c0 if c0[k]["inside_80"] and not c1r[k]["inside_80"]]
    out["R_retrocasts"] = {"mean_is_over_actual": [round(is0, 4), round(is1, 4)], "ratio": round(is1 / is0, 4), "left_80_range": left,
                           "pass": is1 <= 1.05 * is0 and not left, "cases": [{k: r[k] for k in ("case", "candidate", "is_over_actual", "inside_80", "drift_meta")} for r in retro]}
    # county 80% coverage overall (reported beside the target)
    out["county_coverage_reported"] = {lev: [round(cov_b(rows, lev, f"all|{lev}")[k], 4) for k in ("champion", "candidate")] for lev in (80, 50)}
    nw = ["S_county_mae", "S_state_mae", "N_state_wis", "N_state_coverage_80", "N_state_coverage_50"]
    gates = {"T1_county_wis": out["T1_county_wis"]["pass"], "T2_state_wis": out["T2_state_wis"]["pass"], "C1": out["C1_pass"], "C2": out["C2_pass"],
             "W": out["W_pass"], "B": out["B_pass"], **{k: out[k]["D211"] == "pass" for k in nw}, "R": out["R_retrocasts"]["pass"]}
    out["gates"], out["adopt"] = gates, all(gates.values())
    files = [C / f for f in ("rows.json", "short.json", "state.json", "hr_rolling.json")] + [K / f for f in ("rows.json", "short.json", "state.json", "hr_rolling.json", "drift.json", "retro.json")]
    doc = {"experiment": SIGNALS[sig]["experiment"], "decision": "D-215", "signal": sig, "rule": "D-211 (fixed margins plus a 2-SE guard); D-191 verdicts beside",
           "excluded": "the four no-inspection states (D-157) from every figure except C1; sealed county-years dropped by the back-test",
           "inputs_sha256": {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
           "decision_outcome": "ADOPT" if out["adopt"] else "REJECT: champion unchanged", **out}
    d = val_dir(sig)
    d.mkdir(parents=True, exist_ok=True)
    (d / "result.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(gates, indent=1), doc["decision_outcome"])
    print("C1", {k: (v["champion_txt"], v["candidate_txt"], v["status"]) for k, v in c1.items()})
    print("T1", out["T1_county_wis"], "\nT2", out["T2_state_wis"])
    for r in table:
        print(f"{r['breakdown']:8} {r['bin']:36} 80% {r['coverage_80']['champion']:.3f}->{r['coverage_80']['candidate']:.3f} | WIS {r['wis']['champion']:.4f}->{r['wis']['candidate']:.4f} {r['wis']['D211']}"
              + (f" | bias {r['median_log_error']} {r['abs_bias']['D211']}" if "abs_bias" in r else ""))
    return 0
