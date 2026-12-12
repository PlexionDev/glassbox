"""D-336 ranges (Paul, 2026-11-07, verbatim: "Adopt register"): freeze-3's medians with the E-188 range layer only.

What:   Builds the range pools for freeze-3's point forecasts with E-188's C1 (ranges mapped on log(x + 1)) and C2 (a county
        residual by county type and as-of size band, plus one state shock per state, origin and draw shared by the state's
        counties), with the ratio_1993 state series splice and the last3_vs_normal regime state shock of amendment 2
        (D-327). There is no C3, no C4 (momentum) and no C5, so the C4 trough guard does not arise. Every pool is made of
        freeze-3's own errors, so the state shock and the county residuals are consistent with the medians published:
          county  e = log((A + 1) / (F + 1)), F = 5 x last3 of units_total (the freeze-3 point rule, anchor weight 1,
                  D-150, as the E-188 registration states it); r = e - s(j, o'), s the median of e over the state's
                  counties at o'; pools by type and band, the 200-row floor and its fallbacks (pipeline/e188_pools.py
                  county_pools); centred on the pool median;
          state   E = log((A_j + 1) / (F_j + 1)), F_j = 5 x last3 of the state's units_total on the ratio_1993 series
                  (pipeline/e188_pools.py state_series); per regime (above normal, at or below normal, as-of), centred on
                  that regime's median; fewer than 60 same-regime rows: the full pool.
        Washington, North Carolina, Michigan and Montana are left out of every pool row, as in E-188; their own state
        series sets only their regime at the production origin (an input, never a pool row). Sealed county-years are
        dropped at load (pipeline/sealed.py).
Commands:
        production  validation/baseline_range_errors_d336.json for cli/run.ts (years 2 to 6 of data through 2025, every
                    observed origin: county pool origins 1994 to 2019, state pool origins 1984 to 2019).
        diagnostic  the D-336 arm on the spent E-188 rows (development and confirmation): coverage and WIS against
                    freeze-3, written to validation/d336/diagnostic.json. Chosen after the confirmation result; a
                    diagnostic, not a test. Nothing is chosen from it.
Guard:  both commands refuse unless the E-188 confirmation result exists (the confirmation set is spent; scored once) and
        docs/DECISIONS.md records D-336. This is its own guard: pipeline/e188_pools.py production still refuses without an
        E-188 PASS, and the E-188 refusing reader is unchanged.
Usage:  uv run --frozen python -m pipeline.d336_ranges production
        uv run --frozen python -m pipeline.d336_ranges diagnostic [--confirmation-rows DIR] [--development-rows DIR]
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import random
from pathlib import Path

from pipeline import e188_pools as P
from pipeline import protocol_v2 as v2

ROOT = Path(__file__).resolve().parent.parent
DECISION = "D-336"
RULING = "Adopt register"
RESULT = ROOT / "validation/accuracy/e188_result.json"
DECISIONS = ROOT / "docs/DECISIONS.md"
PRODUCTION_FILE = ROOT / "validation/baseline_range_errors_d336.json"
DIAGNOSTIC_FILE = ROOT / "validation/d336/diagnostic.json"
SPLICE, REGIME = "ratio_1993", "last3_vs_normal"
LABEL = "County ranges: D-336 (adopted after the E-188 result, not independently confirmed; being tested on 2026 county permits, E-189). State ranges: freeze-3."
DIAGNOSTIC_LABEL = "chosen after the confirmation result; diagnostic, not a test"
QL = (0.1, 0.25, 0.5, 0.75, 0.9)
DRAWS = 1000


class D336Refused(SystemExit):
    pass


def require_d336(root: Path = ROOT) -> dict:
    """The D-336 guard: the E-188 confirmation set is spent (its result exists, scored once) and D-336 is recorded."""
    res = root / "validation/accuracy/e188_result.json"
    if not res.exists():
        raise D336Refused("pipeline/d336_ranges.py: refused (D-336): validation/accuracy/e188_result.json does not exist, so the "
                          "E-188 confirmation set is not spent")
    rec = json.loads(res.read_text())
    if rec.get("mode") != "confirmation" or rec.get("verdict") not in ("PASS", "FAIL"):
        raise D336Refused("pipeline/d336_ranges.py: refused (D-336): the E-188 result is not a scored confirmation result")
    dec = root / "docs/DECISIONS.md"
    if not any(line.startswith(f"| {DECISION} |") for line in dec.read_text().splitlines()):
        raise D336Refused(f"pipeline/d336_ranges.py: refused (D-336): docs/DECISIONS.md has no {DECISION} row")
    return {"decision": DECISION, "e188_verdict": rec["verdict"], "e188_result_sha256": P.sha256(res)}


# ------------------------------------------------------------------------------------------------------- pools


def f3_point(last3: float) -> float:
    """Freeze-3's point rule on a five-year total: 5 x last3 of units_total."""
    return 5 * last3


def county_residuals(B: P.Builder, origins) -> list[dict]:
    out: list[dict] = []
    for o in origins:
        rows = B.features(o)
        out += P.residual_rows(rows, [f3_point(r["lv"]["ut"][1]) for r in rows])[0]
    return out


def state_rows_f3(sser: dict[str, dict[int, float]], window: str, origins) -> list[tuple[int, str, float]]:
    """Long-history state rows (j, o'): E = log((A_j + 1) / (5 last3_j + 1)) over the scored window."""
    b = P.WINDOWS[window]["bridge"]
    out = []
    for st, ser in sorted(sser.items()):
        for o in origins:
            if any(y not in ser for y in range(o - 4, o + 6 + b)):
                continue
            l3 = sum(ser[y] for y in range(o - 2, o + 1)) / 3
            A = sum(ser[y] for y in range(o + 1 + b, o + 6 + b))
            out.append((o, st, math.log((A + 1) / (f3_point(l3) + 1))))
    return out


def state_pools(srows: list[tuple[int, str, float]], o: int, h: int, states, sser: dict) -> dict:
    """The full centred pool of rows with o' <= o - h, the regime pools (pipeline/e188_pools.py regime_pools' rule) and
    each state's pick at o (its own regime when that pool has at least REGIME_FLOOR rows, else the full pool)."""
    sel = [(x, st, E) for (x, st, E) in srows if x <= o - h]
    out: dict = {"full": P.centred([E for (_x, _s, E) in sel]), "rows": len(sel), "regime": {}, "regime_rows": {}, "pick": {}, "regime_at_origin": {}}
    for reg in ("above", "normal"):
        rr = [E for (x, st, E) in sel if P.state_regime(sser[st], x) == reg]
        out["regime_rows"][reg] = len(rr)
        if len(rr) >= P.REGIME_FLOOR:
            out["regime"][reg] = P.centred(rr)
    for st in sorted(states):
        reg = P.state_regime(sser[st], o) if st in sser else None
        out["regime_at_origin"][st] = reg
        out["pick"][st] = reg if reg in out["regime"] else "all"
    return out


def pools_for_origins(mode: str, window: str, panel: dict, types: dict, sser: dict) -> dict[int, dict]:
    """Per scored origin of an E-188 mode: the D-336 county pools and state pools, from rows whose windows close by it
    (confirmation: county pool origins from 1994, state from 1984; development: E-188's development basis, origins
    1995 to 2004 left out of every pool)."""
    mo = P.mode_origins(mode, window)
    h = P.WINDOWS[window]["h"]
    B = P.Builder(window, panel, types)
    pool_os = [o for o in range(mo["pool_first"], max(mo["scored"]) - h + 1) if o not in mo["skip"]]
    resid = {o: county_residuals(B, [o]) for o in pool_os}
    srows = state_rows_f3(sser, window, [o for o in range(1984, max(mo["scored"]) - h + 1) if o not in mo["skip"]])
    out = {}
    for o in mo["scored"]:
        po = [x for x in pool_os if x <= o - h]
        if not po:
            continue
        cp = P.county_pools([x for o2 in po for x in resid[o2]])
        out[o] = {"county": cp, "state": state_pools(srows, o, h, sorted(sser), sser), "pool_origins": [po[0], po[-1]]}
    return out


def production_doc(panel: dict, types: dict, sser: dict, sser_all: dict) -> dict:
    window = "h2_6"
    h = P.WINDOWS[window]["h"]
    B = P.Builder(window, panel, types)
    pool_os = list(range(1994, P.PRODUCTION_ORIGIN - h + 1))
    cp = P.county_pools(county_residuals(B, pool_os))
    srows = state_rows_f3(sser, window, range(1984, P.PRODUCTION_ORIGIN - h + 1))
    sp = state_pools(srows, P.PRODUCTION_ORIGIN + 0, h, sorted(sser_all), sser_all)  # every state's regime, the four included
    return {
        "decision": DECISION, "ruling": RULING, "kind": "D-336 production range pools: freeze-3 medians with E-188's C1 and C2",
        "label": LABEL,
        "construction": ("County draw total max(0, (M + 1) exp(S + r) - 1), M = the county's freeze-3 median (the freeze-3 run's own "
                         "five-year P50), r from the county's residual pool by type and as-of size band, S the state's shock for the "
                         "draw (one per state and draw, shared by its counties); every year of the draw scaled by the same factor. "
                         "Published medians are freeze-3's (county and state, five-year and by year); published range ends and "
                         "quantiles are those of the D-336 draws (state: of the per-draw sums)."),
        "window": window, "last_data_year": P.PRODUCTION_ORIGIN, "pool_origins": pool_os,
        "state_pool_origins": sorted({x for (x, _s, _E) in srows}),
        "point_rule_of_the_pools": "freeze-3: 5 x last3 of units_total (anchor weight 1, D-150)",
        "state_splice": SPLICE, "state_regime": REGIME, "state_regime_floor": P.REGIME_FLOOR,
        "county_pools": {"resolve": cp["resolve"], "pools": cp["pools"], "rows": cp["n"]},
        "state_pool": sp["full"], "state_pool_rows": sp["rows"], "state_pool_regime": sp["regime"], "state_regime_rows": sp["regime_rows"],
        "state_pick": sp["pick"], "state_regime_at_origin": sp["regime_at_origin"],
        "excluded_states_from_pools": sorted(P.FOUR), "sealed_excluded": {"rule": "pipeline/sealed.py at load"},
        "no_c3_c4_c5": "no C3, no C4 (momentum) and no C5; the C4 trough guard therefore does not arise",
    }


def cmd_production() -> None:
    guard = require_d336()
    panel = P.county_panel()
    doc = production_doc(panel, P.county_types(panel), P.state_series(SPLICE), P.state_series(SPLICE, include_four=True))
    doc["guard"] = guard
    PRODUCTION_FILE.write_text(json.dumps(doc) + "\n")
    print(f"wrote {PRODUCTION_FILE.relative_to(ROOT)} ({len(doc['county_pools']['pools'])} county pools, {doc['state_pool_rows']} state rows)")


# ------------------------------------------------------------------------------------------------------- diagnostic


def interp(q: list[float], u: float) -> float:
    n = len(q)
    pos = u * (n - 1)
    lo = int(math.floor(pos))
    hi = min(n - 1, lo + 1)
    return q[lo] + (q[hi] - q[lo]) * (pos - lo)


def quantile(sorted_x: list[float], p: float) -> float:
    return interp(sorted_x, p)


def stratified(pool: list[float], rng: random.Random, D: int) -> list[float]:
    """Pool quantiles at (pi(d) + 0.5) / D for a seeded permutation pi (the C2 draw rule)."""
    perm = list(range(D))
    rng.shuffle(perm)
    return [interp(pool, (p + 0.5) / D) for p in perm]


def load(path: Path) -> tuple[dict, list[dict], list[dict]]:
    meta, c, s = None, [], []
    with gzip.open(path, "rt") as f:
        for line in f:
            r = json.loads(line)
            (c if r["k"] == "c" else s if r["k"] == "s" else []).append(r)
            if r["k"] == "meta":
                meta = r
    return meta or {}, c, s


def simulate(pools: dict[int, dict], crows: list[dict], srows: list[dict], D: int = DRAWS) -> tuple[list[dict], list[dict], dict]:
    """The D-336 arm on interval rows: county q = draw quantiles with the published median (freeze-3's P50) in the middle;
    state q = quantiles of the per-draw sums with freeze-3's state P50 in the middle. Returns rows with q["d336"]."""
    ic = [r for r in crows if "q" in r and "freeze3" in r["q"] and r["o"] in pools]
    by = {}
    for r in ic:
        by.setdefault((r["o"], r["s"]), []).append(r)
    st_by = {(r["o"], r["s"]): r for r in srows if "q" in r}
    checks = {"state_rows_n_match": 0, "state_rows_n_mismatch": 0, "state_rows_a_mismatch": 0, "fallback_full_pool": 0}
    out_c, out_s = [], []
    for (o, st), rows in sorted(by.items()):
        pp = pools[o]
        pick = pp["state"]["pick"].get(st, "all")
        spool = pp["state"]["full"] if pick == "all" else pp["state"]["regime"][pick]
        checks["fallback_full_pool"] += pick == "all"
        S = stratified(spool, random.Random(f"d336|S|{st}|{o}"), D)
        tot = [0.0] * D
        for r in rows:
            key = pp["county"]["resolve"][f"{r['t']}|{r['b']}"]
            R = stratified(pp["county"]["pools"][key], random.Random(f"d336|r|{r['g']}|{o}"), D)
            M = r["q"]["freeze3"][2]  # freeze-3's published county median
            v = [max(0.0, (M + 1) * math.exp(S[d] + R[d]) - 1) for d in range(D)]
            for d in range(D):
                tot[d] += v[d]
            sv = sorted(v)
            q = [quantile(sv, p) for p in QL]
            q[2] = M
            out_c.append({**r, "q": {**r["q"], "d336": q}, "d336_draw_median": quantile(sv, 0.5)})
        srow = st_by.get((o, st))
        if srow is None:
            continue
        if srow.get("n") == len(rows):
            checks["state_rows_n_match"] += 1
        else:
            checks["state_rows_n_mismatch"] += 1
        if abs(sum(r["a"] for r in rows) - srow["a"]) > 1e-6:
            checks["state_rows_a_mismatch"] += 1
        st_sorted = sorted(tot)
        q = [quantile(st_sorted, p) for p in QL]
        q[2] = srow["q"]["freeze3"][2]
        out_s.append({**srow, "q": {**srow["q"], "d336": q}, "d336_sum_median": quantile(st_sorted, 0.5)})
    return out_c, out_s, checks


def metrics(rows: list[dict], arm: str) -> dict:
    if not rows:
        return {}
    cov80 = sum(1 for r in rows if r["q"][arm][0] <= r["a"] <= r["q"][arm][4]) / len(rows) * 100
    cov50 = sum(1 for r in rows if r["q"][arm][1] <= r["a"] <= r["q"][arm][3]) / len(rows) * 100
    wis = sum(v2.wis(r["a"], dict(zip(QL, r["q"][arm])))["wis"] for r in rows) / len(rows)
    above = sum(1 for r in rows if r["a"] > r["q"][arm][4]) / len(rows) * 100
    below = sum(1 for r in rows if r["a"] < r["q"][arm][0]) / len(rows) * 100
    return {"rows": len(rows), "coverage_80": round(cov80 / 100, 4), "coverage_50": round(cov50 / 100, 4), "wis": round(wis, 4),
            "above_p90": round(above / 100, 4), "below_p10": round(below / 100, 4)}


def ordered(q: list[float]) -> bool:
    return all(q[i] <= q[i + 1] + 1e-9 for i in range(len(q) - 1))


def diagnose(mode: str, rows_dir: Path, panel: dict, types: dict, sser: dict) -> dict:
    out: dict = {}
    for wdw, gw in (("h1_5", "y1_5"), ("h2_6", "y2_6")):
        meta, crows, srows = load(rows_dir / f"rows_{wdw}.jsonl.gz")
        pools = pools_for_origins(mode, wdw, panel, types, sser)
        c, s, checks = simulate(pools, crows, srows)
        arms = ("freeze3", "d336", "champion")
        unordered = sum(1 for r in c + s if not ordered(r["q"]["d336"]))
        by_origin = {}
        for o in sorted({r["o"] for r in c}):
            co, so = [r for r in c if r["o"] == o], [r for r in s if r["o"] == o]
            by_origin[str(o)] = {"county": {a: metrics(co, a) for a in ("freeze3", "d336")}, "state": {a: metrics(so, a) for a in ("freeze3", "d336")}}
        types_out = {t: {a: metrics([r for r in c if r["t"] == t], a) for a in ("freeze3", "d336")} for t in ("rural", "suburban", "urban")}
        g = {a: metrics(c, a) for a in arms}
        gs = {a: metrics(s, a) for a in arms}
        out[gw] = {
            "rows_file": str(rows_dir / f"rows_{wdw}.jsonl.gz").replace(str(Path.home() / "Projects"), "<projects folder>").replace(str(Path.home()), "<home folder>"), "rows_file_sha256": P.sha256(rows_dir / f"rows_{wdw}.jsonl.gz"),
            "rows_label": meta.get("label"), "interval_origins": sorted({r["o"] for r in c}),
            "county": g, "state": gs,
            "county_wis_gain_vs_freeze3": round(1 - g["d336"]["wis"] / g["freeze3"]["wis"], 4) if c else None,
            "state_wis_gain_vs_freeze3": round(1 - gs["d336"]["wis"] / gs["freeze3"]["wis"], 4) if s else None,
            "by_county_type": types_out, "by_origin": by_origin,
            "draw_median_vs_published_median": {
                "county_median_abs_log_gap": round(sorted(abs(math.log1p(r["d336_draw_median"]) - math.log1p(r["q"]["freeze3"][2])) for r in c)[len(c) // 2], 5) if c else None,
                "state_median_log_gap_sum_vs_freeze3": round(sorted(math.log1p(r["d336_sum_median"]) - math.log1p(r["q"]["freeze3"][2]) for r in s)[len(s) // 2], 5) if s else None},
            "quantiles_out_of_order": unordered, "checks": checks,
        }
    return out


def cmd_diagnostic(conf_dir: Path, dev_dir: Path) -> None:
    guard = require_d336()
    panel = P.county_panel()
    types = P.county_types(panel)
    sser = P.state_series(SPLICE)
    doc = {
        "decision": DECISION, "label": DIAGNOSTIC_LABEL, "guard": guard,
        "units": "coverage and the shares above P90 and below P10 as fractions of rows; WIS in log points",
        "what": ("The D-336 arm (freeze-3 medians, E-188 C1 and C2 ranges from freeze-3's own errors, ratio_1993 splice, "
                 "last3_vs_normal regime state shock) on the spent E-188 rows, against freeze-3 and, for reference, the E-188 champion. "
                 "County quantiles: 1,000 draws of max(0, (M + 1) exp(S + r) - 1) with M freeze-3's published county median (its "
                 "calibrated P50 in the E-188 rows); P50 is that median. State: quantiles of the per-draw sums over the state's "
                 "scored counties, with freeze-3's state P50 in the middle. WIS on log(units + 1) over P10, P25, P50, P75, P90 "
                 "(pipeline/protocol_v2.py wis); coverage of the 80% (P10-P90) and 50% (P25-P75) ranges. Pools as E-188 built them "
                 "for each mode (confirmation: county pool origins from 1994, state from 1984; development: E-188's development "
                 "basis). A Python implementation of the C2 draw rule (seeded permutations, not the back-test's streams)."),
        "nothing_chosen": "No value, option or setting of D-336 was chosen from these readings.",
        "confirmation": diagnose("confirmation", conf_dir, panel, types, sser),
        "development": diagnose("development", dev_dir, panel, types, sser),
    }
    DIAGNOSTIC_FILE.parent.mkdir(parents=True, exist_ok=True)
    DIAGNOSTIC_FILE.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {DIAGNOSTIC_FILE.relative_to(ROOT)} ({DIAGNOSTIC_LABEL})")
    for mode in ("confirmation", "development"):
        for w, x in doc[mode].items():
            print(mode, w, "county", {a: (x["county"][a].get("coverage_80"), x["county"][a].get("wis")) for a in x["county"]},
                  "state", {a: (x["state"][a].get("coverage_80"), x["state"][a].get("wis")) for a in x["state"]})


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("production")
    d = sub.add_parser("diagnostic")
    d.add_argument("--confirmation-rows", default=str(Path.home() / "Projects/permit-cv/outputs/e188/confirmation"))
    d.add_argument("--development-rows", default=str(Path.home() / "Projects/permit-f4final/outputs/e188/development_amend2/adopted"))
    a = ap.parse_args()
    if a.cmd == "production":
        cmd_production()
    else:
        cmd_diagnostic(Path(a.confirmation_rows), Path(a.development_rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
