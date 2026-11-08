"""E-189 guard G-E (docs/TEST-GUARDS.md; D-338): the development reading of every D-336 component, including the ones
that look fine, on the two E-189 gating metrics, before the E-189 unlock.

What:   On the E-188 development rows only (origins 2005-2020, already seen; never the E-188 confirmation rows, never a
        2026 value), the D-336 county ranges as pipeline/d336_ranges.py diagnostic builds them (freeze-3's published
        county median M, 1,000 draws of max(0, (M + 1) exp(S + r) - 1), r from the county residual pool by type and as-of
        size band, S the state's shared shock from the ratio_1993 series in the last3_vs_normal regime), and the same
        arm with one component taken out at a time (leave one out):
          C1_units_fix                   mapped on log x instead of log(x + 1): M exp(S + r)
          C2_county_residual             one county residual pool for every type and band (no type x band pools)
          C2_state_shock                 no shared state shock (S = 0)
          ratio_1993_splice              the state shock pools from the registered state series (no ratio_1993 splice)
          state_regime_last3_vs_normal   every state draws from the full state pool (no regime pick)
          c4_trough_guard                no C4 in D-336, so the guard never acts: the reading is the whole arm's
        For each arm and each E-188 phase (registration phase rule) the readings are
          county_coverage80_distance_points   |80% county coverage - 80| in points
          county_coverage80_no_worse_points   that distance minus freeze-3's on the same rows
        on the years 1-5 window (h1_5, the window that holds year 1, the year E-189 scores) and, beside it, years 2-6
        (h2_6, the production window the D-336 pools are built on). Readings are reported, never used to choose.
        Writes validation/accuracy/e189/component_audit.json.
Why:    E-188's momentum change passed the pooled development reading and nobody challenged it (G-E). Leave one out is
        used because the components are layers of one range model: the splice and the regime pick act only inside the
        state shock, and the trough guard has no C4 to act on, so none of them can be added to freeze-3 alone.
Usage:  uv run --frozen python -m pipeline.e189_component_audit [--development-rows DIR] [--jobs N]
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import math
import random
from pathlib import Path

from pipeline import d336_ranges as R
from pipeline import e188_pools as P

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/accuracy/e189/component_audit.json"
DEV_ROWS = Path.home() / "Projects/permit-f4final/outputs/e188/development_amend2/adopted"
WINDOWS = (("h1_5", "y1_5"), ("h2_6", "y2_6"))
M_DIST, M_NOWORSE = "county_coverage80_distance_points", "county_coverage80_no_worse_points"
VARIANTS = {
    "D336_ranges": {},
    "C1_units_fix": {"c1": False},
    "C2_county_residual": {"one_pool": True},
    "C2_state_shock": {"state_shock": False},
    "ratio_1993_splice": {"splice": "registered"},
    "state_regime_last3_vs_normal": {"regime": False},
}
WHAT = {
    "D336_ranges": "the whole D-336 county range layer (every component)",
    "C1_units_fix": "D-336 without C1: mapped on log x, M exp(S + r)",
    "C2_county_residual": "D-336 without the type x band county pools: one county residual pool",
    "C2_state_shock": "D-336 without the shared state shock (S = 0)",
    "ratio_1993_splice": "D-336 without the ratio_1993 splice: state pools from the registered state series",
    "state_regime_last3_vs_normal": "D-336 without the regime pick: every state on the full state pool",
    "c4_trough_guard": "not applicable: D-336 has no C4, so the trough guard never acts; the reading is the whole arm's",
}


def phase(o: int, bridge: int) -> str:
    """The E-188 phase rule (pipeline/e188_gate.py phase)."""
    n = sum(1 for y in range(o + 1 + bridge, o + 6 + bridge) if y in (1990, 1991) or 2006 <= y <= 2011)
    return "bust" if n >= 3 else "expansion" if n == 0 else "turn"


def _pools(window: str, splice: str) -> dict:
    """D-336 development pools per scored origin (pipeline/d336_ranges.py pools_for_origins), plus one pooled residual."""
    panel = P.county_panel()
    types = P.county_types(panel)
    sser = P.state_series(splice)
    pools = R.pools_for_origins("development", window, panel, types, sser)
    mo = P.mode_origins("development", window)
    h = P.WINDOWS[window]["h"]
    B = P.Builder(window, panel, types)
    pool_os = [o for o in range(mo["pool_first"], max(mo["scored"]) - h + 1) if o not in mo["skip"]]
    resid = {o: R.county_residuals(B, [o]) for o in pool_os}
    for o, pp in pools.items():
        pp["one_pool"] = P.centred([x["r"] for o2 in pool_os if o2 <= o - h for x in resid[o2]])
    return pools


def _arm(crows: list[dict], pools: dict, c1: bool = True, one_pool: bool = False, state_shock: bool = True,
         regime: bool = True, D: int = R.DRAWS) -> list[tuple[int, int, int]]:
    """(origin, in80 D-336 variant, in80 freeze-3) per county row (draw rule of pipeline/d336_ranges.py simulate)."""
    by: dict = {}
    for r in crows:
        if "q" in r and "freeze3" in r["q"] and r["o"] in pools:
            by.setdefault((r["o"], r["s"]), []).append(r)
    out = []
    for (o, st), rows in sorted(by.items()):
        pp = pools[o]
        pick = pp["state"]["pick"].get(st, "all") if regime else "all"
        spool = pp["state"]["full"] if pick == "all" else pp["state"]["regime"][pick]
        S = R.stratified(spool, random.Random(f"d336|S|{st}|{o}"), D) if state_shock else [0.0] * D
        for r in rows:
            pool = pp["one_pool"] if one_pool else pp["county"]["pools"][pp["county"]["resolve"][f"{r['t']}|{r['b']}"]]
            rr = R.stratified(pool, random.Random(f"d336|r|{r['g']}|{o}"), D)
            M = r["q"]["freeze3"][2]
            v = sorted(max(0.0, (M + 1) * math.exp(S[d] + rr[d]) - 1) if c1 else M * math.exp(S[d] + rr[d]) for d in range(D))
            lo, hi = R.quantile(v, 0.1), R.quantile(v, 0.9)
            f = r["q"]["freeze3"]
            out.append((o, int(lo <= r["a"] <= hi), int(f[0] <= r["a"] <= f[4])))
    return out


def _readings(rows: list[tuple[int, int, int]], bridge: int) -> dict:
    out = {}
    for ph in ("expansion", "turn", "bust"):
        sel = [r for r in rows if phase(r[0], bridge) == ph]
        if not sel:
            out[ph] = {"rows": 0, "origins": []}
            continue
        c = sum(r[1] for r in sel) / len(sel) * 100
        f = sum(r[2] for r in sel) / len(sel) * 100
        out[ph] = {"rows": len(sel), "origins": sorted({r[0] for r in sel}), "coverage80_pct": round(c, 2), "freeze3_coverage80_pct": round(f, 2),
                   M_DIST: round(abs(c - 80), 2), M_NOWORSE: round(abs(c - 80) - abs(f - 80), 2)}
    return out


def _job(args: tuple[str, str, str, str]) -> tuple[str, str, dict]:
    name, window, gw, rows_dir = args
    spec = VARIANTS[name]
    pools = _pools(window, spec.get("splice", R.SPLICE))
    _meta, crows, _srows = R.load(Path(rows_dir) / f"rows_{window}.jsonl.gz")
    kw = {k: v for k, v in spec.items() if k != "splice"}
    return name, gw, _readings(_arm(crows, pools, **kw), P.WINDOWS[window]["bridge"])


def audit(rows_dir: Path, jobs: int = 6) -> dict:
    guard = R.require_d336()
    meta = {}
    for window, gw in WINDOWS:
        m, _c, _s = R.load(rows_dir / f"rows_{window}.jsonl.gz")
        if "development" not in str(m.get("label", "")):
            raise SystemExit(f"e189 component audit: {rows_dir}/rows_{window}.jsonl.gz is not labelled development rows; refused")
        meta[gw] = {"rows_file": str(rows_dir / f"rows_{window}.jsonl.gz").replace(str(Path.home()), "~"),
                    "rows_file_sha256": P.sha256(rows_dir / f"rows_{window}.jsonl.gz"), "rows_label": m.get("label")}
    tasks = [(n, w, gw, str(rows_dir)) for n in VARIANTS for w, gw in WINDOWS]
    res: dict = {n: {} for n in VARIANTS}
    with cf.ProcessPoolExecutor(jobs) as ex:
        for name, gw, rd in ex.map(_job, tasks):
            res[name][gw] = rd
    res["c4_trough_guard"] = res["D336_ranges"]
    return {"experiment": "E-189", "decision": "D-338", "guard": "G-E", "d336_guard": guard,
            "label": "development rows only (E-188 origins 2005-2020, already seen); reported, never used to choose; no 2026 value",
            "method": __doc__.split("What:")[1].split("Why:")[0].strip(), "rows": meta,
            "primary_window": "y1_5", "draws": R.DRAWS, "components": {n: {"what": WHAT[n], "readings": res[n]} for n in WHAT}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--development-rows", default=str(DEV_ROWS))
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    doc = audit(Path(a.development_rows), a.jobs)
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    for n, c in doc["components"].items():
        e = c["readings"]["y1_5"]["expansion"]
        print(f"{n:30s} expansion y1_5: {M_DIST} {e.get(M_DIST)}  {M_NOWORSE} {e.get(M_NOWORSE)}  rows {e['rows']}")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
