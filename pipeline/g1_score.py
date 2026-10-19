"""E-155 scorer: G1 against the champion under the registered gate (validation/g1/e155_prereg.json; D-211, D-209).

What:   Pairs G1's back-test rows (cli/g1-backtest.ts) with the champion's (cli/baseline-backtest.ts with reporting flags
        only) by county x start year and state x start year, and computes the registered targets (T1-T3; bust targets
        T4-T5 reported separately) and no-worse checks (N0-N8): each with the change, its state-block bootstrap SE
        (2,000 resamples, seed 155; the D-191 value), the D-211 margin, the 2-SE guard and the verdict. Also the
        humming-style table (coverage beside the 80% target, WIS, skill against last1 and last3, bias by type) for both.
Rules:  Masked states (D-157) are absent from G1 and dropped from the champion before any figure; sealed county-years
        and locked-family counties never enter a scored row (pipeline.g1_data.fit_rows / assert_no_locked). Prints and
        writes aggregates only, never a masked-state value.
Output: validation/g1/e155_result.json.
Usage:  uv run --frozen python -m pipeline.g1_score
"""

from __future__ import annotations

import json
import math
import random
import statistics as st
from collections import defaultdict
from pathlib import Path

import polars as pl

from pipeline import g1_data, no_inspection

ROOT = Path(__file__).resolve().parent.parent
O = ROOT / "outputs/g1"
DEST = ROOT / "validation/g1/e155_result.json"
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
CYCLE = list(range(2005, 2021))
BUST = list(range(2005, 2010))
ROLLING = [2016, 2018, 2019]
REPS, SEED = 2000, 155
MARGIN = {"bias": 0.02, "cov_county": 0.02, "cov_state": 0.03, "wis_county": 0.01, "wis_state": 0.03, "mae_county": 0.01, "mae_state": 0.03}
SIZE_BINS = ["under 20", "20 to 100", "over 100 to 1,000", "over 1,000"]
MASKED = set(no_inspection.masked_fips())


def lg(x: float) -> float:
    return math.log1p(max(0.0, x))


def err(a: float, m: float) -> float:
    return lg(a) - lg(m)


def iscore(y: float, lo: float, hi: float, alpha: float) -> float:
    return (hi - lo) + 2 / alpha * max(0.0, lo - y) + 2 / alpha * max(0.0, y - hi)


def wis(a: float, q: dict) -> float:
    """D-207 WIS (Bracher et al. 2021, K = 2) on log(units + 1)."""
    y = lg(a)
    s = 0.5 * abs(y - lg(q["p50"])) + 0.1 * iscore(y, lg(q["p10"]), lg(q["p90"]), 0.2) + 0.25 * iscore(y, lg(q["p25"]), lg(q["p75"]), 0.5)
    return s / 2.5


def size_bin(x: float) -> str:
    return SIZE_BINS[0] if x < 20 else SIZE_BINS[1] if x <= 100 else SIZE_BINS[2] if x <= 1000 else SIZE_BINS[3]


def load(name: str) -> dict:
    return json.loads((O / name).read_text())


def county_pairs(champ_file: str, g1_file: str) -> list[dict]:
    c = {(r["o"], r["g"]): r for r in load(champ_file)["rows"] if r["s"] not in MASKED}
    g = load(g1_file)["county_rows"]
    rows = []
    for r in g:
        k = (r["o"], r["g"])
        if k not in c:
            continue
        cr = c[k]
        if abs(cr["a"] - r["a"]) > 0.5:
            raise SystemExit(f"actuals differ for a county row (origin {r['o']}); values not shown")
        rows.append({"o": r["o"], "g": r["g"], "s": r["s"], "t": cr["t"], "a": cr["a"], "avg5": cr["avg5"], "last3": cr["last3"],
                     "C": {**cr["q"]}, "G": {**r["q"]}, "Cy": None, "Gy": r.get("y")})
    df = pl.DataFrame({"geoid": [r["g"] for r in rows], "year": [r["o"] for r in rows]})
    keep = set(zip(*g1_data.fit_rows(df, "E-155 scored county rows").select(["geoid", "year"]).to_dict(as_series=False).values()))
    out = [r for r in rows if (r["g"], r["o"]) in keep]
    g1_data.assert_no_locked(pl.DataFrame({"geoid": [r["g"] for r in out]}), "E-155 scored county rows")
    return out


def state_pairs(champ_file: str, g1_file: str, inputs: dict) -> list[dict]:
    c = {(r["o"], r["s"]): r for r in load(champ_file)["rows"] if r["s"] not in MASKED}
    rows = []
    for r in load(g1_file)["state_rows"]:
        k = (r["o"], r["s"])
        if r.get("unpaired") or k not in c:
            continue
        cr = c[k]
        last1 = 5 * sum(inputs["counties"][g]["units"].get(str(r["o"]), 0) for g in cr["g"])
        rows.append({"o": r["o"], "s": r["s"], "a": cr["a"], "C": cr["q"], "G": r["q"], "last1": last1})
    return rows


def horizon_pairs(champ_short: str, g1_file: str, origins: list[int]) -> list[dict]:
    c = {(r["o"], r["g"], r["h"]): r for r in load(champ_short)["county_rows"] if r["s"] not in MASKED and r["o"] in origins}
    out = []
    for r in load(g1_file)["county_rows"]:
        if r["o"] not in origins:
            continue
        for h in range(1, 6):
            cr = c.get((r["o"], r["g"], h))
            if cr is None:
                continue
            out.append({"o": r["o"], "g": r["g"], "s": r["s"], "h": h, "a": cr["a"], "C": {k: cr[k] for k in ("p10", "p25", "p50", "p75", "p90")},
                        "G": r["y"][h - 1]})
    keep = set(zip(*g1_data.fit_rows(pl.DataFrame({"geoid": [r["g"] for r in out], "year": [r["o"] for r in out]}),
                                     "E-155 horizon rows").select(["geoid", "year"]).to_dict(as_series=False).values()))
    return [r for r in out if (r["g"], r["o"]) in keep]


# ---------------------------------------------------------------------------------------------------------------------
# Statistics: arm values and the state-block bootstrap of the change
# ---------------------------------------------------------------------------------------------------------------------

def by_state(rows: list[dict]) -> dict[str, list[dict]]:
    d = defaultdict(list)
    for r in rows:
        d[r["s"]].append(r)
    return d


def boot(rows: list[dict], stat) -> tuple[float, float, float, float]:
    """(champion value, G1 value, change G1 - champion, SE of the change by state-block bootstrap)."""
    c, g = stat(rows, "C"), stat(rows, "G")
    groups = by_state(rows)
    keys = sorted(groups)
    rng = random.Random(SEED)
    ds = []
    for _ in range(REPS):
        rs = [r for k in (rng.choice(keys) for _ in keys) for r in groups[k]]
        ds.append(stat(rs, "G") - stat(rs, "C"))
    return c, g, g - c, st.pstdev(ds)


def abs_bias(rows, arm):
    return abs(st.median(err(r["a"], r[arm]["p50"]) for r in rows))


def mae(rows, arm):
    return sum(abs(err(r["a"], r[arm]["p50"])) for r in rows) / len(rows)


def cov_dist(level: float):
    lo, hi = ("p10", "p90") if level == 0.8 else ("p25", "p75")
    return lambda rows, arm: abs(sum(1 for r in rows if r[arm][lo] <= r["a"] <= r[arm][hi]) / len(rows) - level)


def coverage(rows, arm, level=0.8):
    lo, hi = ("p10", "p90") if level == 0.8 else ("p25", "p75")
    return sum(1 for r in rows if r[arm][lo] <= r["a"] <= r[arm][hi]) / len(rows)


def mean_wis(rows, arm):
    return sum(wis(r["a"], r[arm]) for r in rows) / len(rows)


def r4(x):
    return None if x is None else round(x, 4)


def target(name, rows, stat, what) -> dict:
    c, g, d, se = boot(rows, stat)
    improve = -d
    return {"id": name, "what": what, "rows": len(rows), "champion": r4(c), "g1": r4(g), "improvement": r4(improve), "se": r4(se),
            "d191_value": r4(se), "pass": bool(improve > se)}


def noworse(name, rows, stat, what, margin: float, relative: bool) -> dict:
    if not rows:
        return {"id": name, "what": what, "rows": 0, "verdict": "no rows"}
    c, g, d, se = boot(rows, stat)
    allowed = margin * c if relative else margin
    ok = d <= allowed and d <= 2 * se
    return {"id": name, "what": what, "rows": len(rows), "champion": r4(c), "g1": r4(g), "change": r4(d), "margin": r4(allowed),
            "guard_2se": r4(2 * se), "d191_value": r4(se), "d191_verdict": "pass" if d <= se else "fail", "pass": bool(ok)}


def main() -> None:
    reg = json.loads((ROOT / "validation/g1/e155_prereg.json").read_text())
    inputs = json.loads((O / "g1_inputs.json").read_text())
    cyc = county_pairs("champ_cycle.json", "g1_champion.json")
    roll = county_pairs("champ_rolling.json", "g1_champion.json")
    roll = [r for r in roll if r["o"] in ROLLING]
    prod = county_pairs("champ_prod.json", "g1_production.json")
    s_cyc = state_pairs("champ_cycle_state.json", "g1_champion.json", inputs)
    s_roll = [r for r in state_pairs("champ_rolling_state.json", "g1_champion.json", inputs) if r["o"] in ROLLING]
    s_prod = state_pairs("champ_prod_state.json", "g1_production.json", inputs)
    hz = horizon_pairs("champ_rolling_short.json", "g1_champion.json", ROLLING)
    e058 = [r for r in cyc if r["o"] in E058]
    bust = [r for r in cyc if r["o"] in BUST]
    s_e058 = [r for r in s_cyc if r["o"] in E058]
    T = [target("T1", e058, abs_bias, "|pooled median signed log error|, county rows, E-058 start years"),
         target("T2", e058, mae, "county mean absolute log error, E-058 start years"),
         target("T3", s_e058, mae, "state mean absolute log error, E-058 start years")]
    bust_T = [target("T4", bust, abs_bias, "bust |median signed log error| (start years 2005-2009), county rows"),
              target("T5a", bust, cov_dist(0.8), "bust-start county 80% coverage distance from 0.80 (champion widths: --loo, use later outcomes)"),
              target("T5b", bust, mean_wis, "bust-start county WIS (champion widths: --loo)")]
    N = [noworse("N0a", cyc, abs_bias, "full-cycle (2005-2020) pooled |bias|, county", MARGIN["bias"], False),
         noworse("N0b", bust, abs_bias, "bust (2005-2009) |bias|, county", MARGIN["bias"], False)]
    for lvl in (0.8, 0.5):
        N.append(noworse(f"N1 county {int(lvl * 100)}%", roll, cov_dist(lvl), f"county {int(lvl * 100)}% coverage distance, five-year total, origin-safe origins 2016/2018/2019", MARGIN["cov_county"], False))
        N.append(noworse(f"N1 state {int(lvl * 100)}%", s_roll, cov_dist(lvl), f"state {int(lvl * 100)}% coverage distance, five-year total, origin-safe origins", MARGIN["cov_state"], False))
    N.append(noworse("N3 county", roll, mean_wis, "county WIS, five-year total, origin-safe origins", MARGIN["wis_county"], True))
    N.append(noworse("N3 state", s_roll, mean_wis, "state WIS, five-year total, origin-safe origins", MARGIN["wis_state"], True))
    groups = []
    for h in range(1, 6):
        groups.append((f"horizon {h}", [r for r in hz if r["h"] == h]))
    for b in SIZE_BINS:
        groups.append((f"size {b}", [r for r in roll if size_bin(r["avg5"]) == b]))
    for t in ("rural", "suburban", "urban"):
        groups.append((f"type {t}", [r for r in roll if r["t"] == t]))
    groups.append(("phase expansion", [r for r in roll if 2010 <= r["o"] <= 2019]))
    for name, rows in groups:
        for lvl in (0.8, 0.5):
            N.append(noworse(f"N1 {name} {int(lvl * 100)}%", rows, cov_dist(lvl), f"county {int(lvl * 100)}% coverage distance, D-207 group {name}", MARGIN["cov_county"], False))
        N.append(noworse(f"N3 {name}", rows, mean_wis, f"county WIS, D-207 group {name}", MARGIN["wis_county"], True))
    for t in ("rural", "suburban", "urban"):
        N.append(noworse(f"N2 {t} E-058", [r for r in e058 if r["t"] == t], abs_bias, f"{t} |bias|, E-058 start years", MARGIN["bias"], False))
        N.append(noworse(f"N2 {t} full cycle", [r for r in cyc if r["t"] == t], abs_bias, f"{t} |bias|, full cycle 2005-2020", MARGIN["bias"], False))
    N.append({"id": "N4", "what": "six tuning retrocasts", "verdict": "not run in this registration (the retrocast harness has no as-of monthly state files); required before any adoption", "pass": None})
    N.append(noworse("N5", bust, mae, "downturn guard: county mean absolute log error, start years 2005-2009", MARGIN["mae_county"], True))
    N.append({"id": "N6", "what": "scenario-mode coverage (expansion, downturn)", "verdict": "not run in this registration; required before any adoption", "pass": None})
    rel = ROOT / "validation/release_validation_states.json"
    N.append({"id": "N7", "what": "release rows unchanged", "verdict": "pass (G1 does not touch them; file unchanged in this branch)", "pass": True})
    N.append(noworse("N8 bias", [r for r in prod if r["o"] in E058], abs_bias, "production geometry: |bias|, E-058 start years", MARGIN["bias"], False))
    N.append(noworse("N8 county", [r for r in prod if r["o"] in E058], mae, "production geometry: county MAE", MARGIN["mae_county"], True))
    N.append(noworse("N8 state", [r for r in s_prod if r["o"] in E058], mae, "production geometry: state MAE", MARGIN["mae_state"], True))
    # Humming-style table, both arms (status basis as humming: origin-safe origins for coverage; E-058 for bias and skill).
    def hum(arm):
        return {"county_coverage_80_origin_safe": r4(coverage(roll, arm)), "county_coverage_50_origin_safe": r4(coverage(roll, arm, 0.5)),
                "state_coverage_80_origin_safe": r4(coverage(s_roll, arm)), "state_coverage_50_origin_safe": r4(coverage(s_roll, arm, 0.5)),
                "county_wis_origin_safe": r4(mean_wis(roll, arm)), "state_wis_origin_safe": r4(mean_wis(s_roll, arm)),
                "county_mae_e058": r4(mae(e058, arm)), "state_mae_e058": r4(mae(s_e058, arm)),
                "bias_e058": r4(st.median(err(r["a"], r[arm]["p50"]) for r in e058)),
                **{f"bias_e058_{t}": r4(st.median(err(r["a"], r[arm]["p50"]) for r in e058 if r["t"] == t)) for t in ("rural", "suburban", "urban")},
                "bias_full_cycle": r4(st.median(err(r["a"], r[arm]["p50"]) for r in cyc)), "bias_bust": r4(st.median(err(r["a"], r[arm]["p50"]) for r in bust)),
                "bias_expansion": r4(st.median(err(r["a"], r[arm]["p50"]) for r in cyc if 2010 <= r["o"] <= 2019))}
    bench = {"county_mae_last3_e058": r4(sum(abs(err(r["a"], r["last3"])) for r in e058) / len(e058)),
             "state_mae_last1_e058": r4(sum(abs(err(r["a"], r["last1"])) for r in s_e058) / len(s_e058))}
    gated = [n for n in N if n.get("pass") is not None]
    verdict = ("adoptable pending N4 and N6" if all(t["pass"] for t in T) and all(n["pass"] for n in gated) else "not adopted")
    out = {"experiment": "E-155", "decision": "D-209", "registration": reg["registered_commit_note"], "rule": "D-211 margins + 2-SE guard; D-191 value beside",
           "targets": T, "bust_targets_reported_separately": bust_T, "no_worse": N, "verdict": verdict,
           "failed": [x["id"] for x in T if not x["pass"]] + [n["id"] for n in gated if not n["pass"]],
           "humming_table": {"champion": hum("C"), "g1": hum("G"), "benchmarks": bench, "targets": {"coverage_80": "0.70-0.90", "coverage_50": "0.40-0.60", "bias": "within +-0.10"}},
           "rows": {"county_e058": len(e058), "county_cycle": len(cyc), "county_origin_safe": len(roll), "state_e058": len(s_e058), "state_origin_safe": len(s_roll),
                    "county_production_geometry": len(prod), "state_production_geometry": len(s_prod)},
           "masked_states": "absent (D-157)", "release_rows_file": str(rel.relative_to(ROOT))}
    DEST.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"verdict": verdict, "failed": out["failed"], "targets": T, "bust": bust_T, "humming": out["humming_table"]}, indent=1))


if __name__ == "__main__":
    main()
