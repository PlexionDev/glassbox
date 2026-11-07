"""D-207: weighted interval scores and coverage by horizon, county size, county type and cycle phase (reporting only).

What:   From the held-out baseline back-test rows, per breakdown bin: coverage of the 80% (p10-p90) and 50% (p25-p75)
        ranges with state-cluster 95% intervals, and the mean weighted interval score (WIS) with its state-cluster SE
        and 95% interval; rows, independent cases (states) and state x start-year folds. Breakdowns (fixed before any
        figure was computed, validation/experiments/d207/spec.json):
          horizon       forecast years 1-5, each year's own draws (E-058 rows);
          county size   permits in the five years before the start year (the avg5 benchmark point, known when the
                        forecast is made): under 20, 20 to 100, over 100 to 1,000, over 1,000 (E-058 rows);
          county type   rural, suburban, urban (E-058 rows);
          cycle phase   bust (start years 2005-2009), expansion (2010-2019), other (2020), as
                        validation/baseline_cycle_bias.json (E-108b full-cycle rows).
        Washington, North Carolina, Michigan and Montana are dropped before any figure is computed (D-157,
        validation/no_inspection.json); sealed county-years were dropped by the back-test at load (D-087, D-151).
Why:    Paul (2026-10-19): "add weighted interval scores and coverage by horizon, county size, type and cycle phase".
WIS:    Bracher, Ray, Gneiting and Reich (2021), PLoS Comput Biol 17(2): e1008618, equations (1)-(2):
        WIS = 1 / (K + 1/2) x (1/2 |y - m| + sum_k (alpha_k / 2) IS_alpha_k), IS_alpha = (u - l) + (2 / alpha)(l - y)1(y < l)
        + (2 / alpha)(y - u)1(y > u). Here K = 2 (the 80% and 50% ranges) and m = p50, on log(units + 1), as the
        back-test's existing 80% interval score; lower is better.
Inputs: the back-test rows written by the two commands below (run here unless --e058 / --cycle name existing outputs);
        validation/baseline_humming_rows.json and validation/baseline_cycle_bias.json (checks only).
Checks: refuses to write unless the rows reproduce the committed E-058 county coverage (80% and 50%; five-year total
        and every horizon year, all states) and the cycle file's bust, expansion and full-cycle medians.
Output: validation/experiments/d207/eval_breakdowns.json (aggregates only; rows stay in outputs/d207/, git-ignored).
        Deterministic: seeded bootstraps, no timestamp.
Usage:  uv run --frozen python -m pipeline.eval_breakdowns [--e058 <rows> --short <short rows>] [--cycle <rows>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

from pipeline.humming import I50, I80, cluster_ci, cluster_mean_se, r3

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/d207"
DEST = ROOT / "validation/experiments/d207/eval_breakdowns.json"
SPEC = "validation/experiments/d207/spec.json"
BUILT_FROM = ["validation/baseline_humming_rows.json", "validation/baseline_benchmarks.json", "validation/baseline_cycle_bias.json", "validation/baseline_backtest.json"]
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
CAL = "validation/baseline_backtest.json"
E058 = [2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]
CYCLE = list(range(2005, 2021))
CMD_E058 = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, E058)), "--early-permits", EP, "--calibrate-from", CAL, "--loo",
            "--rows", "yes", "--row-decimals", "6", "--row-quantiles", "--exclude-sealed", "--short-years", "5", "--pre-d324"]  # + --short-rows, --out; --pre-d324: as written (D-324)
CMD_CYCLE = ["node", "cli/baseline-backtest.ts", "--origins", ",".join(map(str, CYCLE)), "--early-permits", EP, "--calibrate-from", CAL, "--loo",
             "--rows", "yes", "--row-decimals", "6", "--row-quantiles", "--pre-d324"]  # + --out; --pre-d324: as written (D-324)
PHASES = {"bust": range(2005, 2010), "expansion": range(2010, 2020), "other": range(2020, 2021)}
PHASE_LABEL = {"bust": "bust (start years 2005-2009)", "expansion": "expansion (start years 2010-2019)", "other": "other (start year 2020)"}
SIZE_BINS = ["under 20", "20 to 100", "over 100 to 1,000", "over 1,000"]
TYPES = ["rural", "suburban", "urban"]
ALPHAS = ((0.2, "p10", "p90"), (0.5, "p25", "p75"))  # K = 2: the 80% and 50% central ranges


def masked() -> set[str]:
    return {s["fips"] for s in json.loads((ROOT / "validation/no_inspection.json").read_text())["states"]}


def interval_score(y: float, lo: float, hi: float, alpha: float) -> float:
    return (hi - lo) + 2 / alpha * max(0.0, lo - y) + 2 / alpha * max(0.0, y - hi)


def wis(y: float, q: dict) -> float:
    """Bracher et al. (2021) eq. (1)-(2) on log(units + 1); q holds p10, p25, p50, p75, p90 in units."""
    t = lambda x: math.log1p(max(0.0, x))
    yy = t(y)
    s = 0.5 * abs(yy - t(q["p50"])) + sum(a / 2 * interval_score(yy, t(q[lo]), t(q[hi]), a) for a, lo, hi in ALPHAS)
    return s / (len(ALPHAS) + 0.5)


def size_bin(x: float) -> str:
    return SIZE_BINS[0] if x < 20 else SIZE_BINS[1] if x <= 100 else SIZE_BINS[2] if x <= 1000 else SIZE_BINS[3]


def summarise(rows: list[dict], key: str) -> dict:
    """rows: dicts with s (state), o (start year), a (actual) and q (p10..p90)."""
    cl: dict[str, list[float]] = {}
    for r in rows:
        v = cl.setdefault(r["s"], [0, 0, 0])
        v[0] += 1
        v[1] += r["q"]["p10"] <= r["a"] <= r["q"]["p90"]
        v[2] += r["q"]["p25"] <= r["a"] <= r["q"]["p75"]
    n = len(rows)
    ci = cluster_ci(list(cl.values()), [1, 2], "d207|" + key)
    w = cluster_mean_se([wis(r["a"], r["q"]) for r in rows], [r["s"] for r in rows], "d207|wis|" + key)
    return {"n_obs": n, "n_independent_cases_states": len(cl), "n_folds": len({(r["s"], r["o"]) for r in rows}),
            "coverage_80": r3(sum(v[1] for v in cl.values()) / n), "ci95_80": ci[0],
            "coverage_50": r3(sum(v[2] for v in cl.values()) / n), "ci95_50": ci[1],
            "wis": {"mean": w["mean"], "se": w["se"], "ci95": w["ci95"]}}


def _check(name: str, have, want) -> None:
    if have != want:
        raise SystemExit(f"D-207 check failed ({name}): {have} vs committed {want}")


def build(e058: dict, short: dict, cyc: dict) -> dict:
    hr = json.loads((ROOT / "validation/baseline_humming_rows.json").read_text())
    cb = json.loads((ROOT / "validation/baseline_cycle_bias.json").read_text())
    for name, bt, origins in (("E-058", e058, E058), ("cycle", cyc, CYCLE)):
        st = bt["settings"]
        if st.get("origins") != origins or (st.get("calibration") or {}).get("file") != CAL or not (st.get("sealed_excluded") or {}).get("county_years_dropped"):
            raise SystemExit(f"{name} rows: not written by this module's command (origins, {CAL} leave-one-origin-out, sealed county-years dropped)")
    tot = [{"s": r["s"], "o": r["o"], "g": r["g"], "t": r["t"], "a": r["a"], "avg5": r["avg5"], "q": r["q"]} for r in e058["rows"]]
    scored = {(r["o"], r["g"]) for r in tot}
    hz = [{"s": r["s"], "o": r["o"], "h": r["h"], "a": r["a"], "q": r} for r in short["county_rows"] if (r["o"], r["g"]) in scored]
    cy = [{"s": r["s"], "o": r["o"], "a": r["a"], "m": r["m"], "q": r["q"]} for r in cyc["rows"]]

    # Checks on all states (the committed figures include them; nothing from them is written).
    cov = lambda rs, lo, hi: round(sum(r["q"][lo] <= r["a"] <= r["q"][hi] for r in rs) / len(rs), 3)
    cell = hr["cells"]["county|total|all"]["coverage"]
    _check("E-058 county five-year coverage 80 / 50", (cov(tot, "p10", "p90"), cov(tot, "p25", "p75")), (cell[I80], cell[I50]))
    bb = json.loads((ROOT / "validation/baseline_benchmarks.json").read_text())["all"]["forecasters"]["model"]
    is80 = sum(interval_score(math.log1p(r["a"]), math.log1p(r["q"]["p10"]), math.log1p(r["q"]["p90"]), 0.2) for r in tot) / len(tot)
    _check("E-058 county 80% interval score (the WIS's alpha = 0.2 term)", round(is80, 3), bb["interval_score_80"])
    for h in range(1, 6):
        c = hr["cells"][f"county|h{h}|all"]
        sub = [r for r in hz if r["h"] == h]
        _check(f"E-058 county year {h} rows / coverage 80 / 50", (len(sub), cov(sub, "p10", "p90"), cov(sub, "p25", "p75")), (c["n"], c["coverage"][I80], c["coverage"][I50]))
    le = lambda r: math.log((r["a"] + 1) / (r["m"] + 1))
    for w, os in (("bust", range(2005, 2010)), ("expansion", range(2010, 2020)), ("full_cycle", CYCLE)):
        errs = sorted(le(r) for r in cy if r["o"] in os)
        n = len(errs)
        med = errs[n // 2] if n % 2 else (errs[n // 2 - 1] + errs[n // 2]) / 2
        _check(f"cycle median {w}", round(med, 3), cb["windows"][w]["overall"]["median_signed_log_error"])

    drop = masked()
    tot, hz, cy = ([r for r in rs if r["s"] not in drop] for rs in (tot, hz, cy))
    out = {
        "horizon": [{"bin": f"year {h}", **summarise([r for r in hz if r["h"] == h], f"horizon|{h}")} for h in range(1, 6)],
        "county_size": [{"bin": b, **summarise([r for r in tot if size_bin(r["avg5"]) == b], f"size|{b}")} for b in SIZE_BINS],
        "county_type": [{"bin": t, **summarise([r for r in tot if r["t"] == t], f"type|{t}")} for t in TYPES],
        "cycle_phase": [{"bin": PHASE_LABEL[p], **summarise([r for r in cy if r["o"] in os], f"phase|{p}")} for p, os in PHASES.items()],
    }
    ref = {"five_year_total_e058": summarise(tot, "ref|e058"), "five_year_total_cycle": summarise(cy, "ref|cycle")}
    return {
        "description": "D-207 evaluation breakdowns (reporting only, not gating): coverage of the 80% and 50% ranges and the weighted interval score by horizon, county size, county type and cycle phase, on held-out back-test rows.",
        "decision": "D-207", "spec": SPEC, "spec_sha256": hashlib.sha256((ROOT / SPEC).read_bytes()).hexdigest(),
        "wis_definition": "Bracher, Ray, Gneiting and Reich (2021), PLoS Comput Biol 17(2): e1008618, eq. (1)-(2): WIS = 1/(K + 1/2) x (1/2 |y - m| + sum_k (alpha_k/2) IS_alpha_k); K = 2 (alpha 0.2 and 0.5: the 80% and 50% ranges), m = p50; on log(units + 1); mean over rows; lower is better",
        "ci": "state-cluster bootstrap as pipeline/humming.py (2,000 replicates, seed 143); WIS SE = SD of the bootstrap means",
        "rows": {"horizon": "E-058 held-out rows (start years 2010-2014, 2016, 2018, 2019), county annual values of the county x start-year rows scored as five-year totals",
                 "county_size": "E-058 held-out rows, county five-year totals; size = permits in the five years before the start year (avg5 point): x < 20; 20 <= x <= 100; 100 < x <= 1000; x > 1000",
                 "county_type": "E-058 held-out rows, county five-year totals",
                 "cycle_phase": "E-108b full-cycle rows (start years 2005-2020), county five-year totals; phases as validation/baseline_cycle_bias.json"},
        "excluded_states": sorted(drop), "excluded_rule": "D-157: Washington, North Carolina, Michigan and Montana dropped before any figure is computed; sealed county-years dropped at load (D-087, D-151); no locked baseline unit exists (validation/locked_test_set.json)",
        "commands": {"e058": " ".join(CMD_E058) + " --short-rows <short rows> --out <rows>", "cycle": " ".join(CMD_CYCLE) + " --out <rows>"},
        "checks": "rows reproduce the committed E-058 county coverage (80% and 50%; five-year total and years 1-5), its 80% interval score (validation/baseline_benchmarks.json) and the cycle file's bust, expansion and full-cycle medians: passed",
        "built_from": {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in BUILT_FROM},
        "gating": False, "reference_all_bins": ref, "breakdowns": out,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--e058", help="existing output of the E-058 command (rows with q)")
    ap.add_argument("--short", help="existing --short-rows output of the same E-058 run")
    ap.add_argument("--cycle", help="existing output of the cycle command (rows with q)")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    e058, short, cyc = Path(a.e058 or OUT / "rows_e058.json"), Path(a.short or OUT / "short_e058.json"), Path(a.cycle or OUT / "rows_cycle.json")
    runs = []
    if not (a.e058 and a.short):
        runs.append(subprocess.run([*CMD_E058, "--short-rows", str(short.relative_to(ROOT)), "--out", str(e058.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True))
    if not a.cycle:
        runs.append(subprocess.run([*CMD_CYCLE, "--out", str(cyc.relative_to(ROOT))], cwd=ROOT, capture_output=True, text=True))
    for p in runs:
        if p.returncode != 0:
            raise SystemExit(f"back-test failed:\n{p.stderr[-3000:]}")
    doc = build(*(json.loads(p.read_text()) for p in (e058, short, cyc)))
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    for dim, rows in doc["breakdowns"].items():
        for r in rows:
            print(f"{dim:12} {r['bin']:36} 80% {r['coverage_80']:.3f}  50% {r['coverage_50']:.3f}  WIS {r['wis']['mean']:.4f} (SE {r['wis']['se']:.4f})  n {r['n_obs']} states {r['n_independent_cases_states']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
