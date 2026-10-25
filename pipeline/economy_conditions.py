"""E-134 (D-169): economic conditions a user chooses (typical, expansion, downturn), built from the held-out back-test.

What:   build   Reads the E-108b back-test rows (pipeline/cycle_bias.py COMMAND: cli/baseline-backtest.ts, start years
                2005-2020, production settings, sealed county-years dropped at load, D-087); refuses unless their SHA-256
                equals validation/baseline_cycle_bias.json rows_file_sha256. For each condition and county type
                (rural, suburban, urban; D-136: one mechanism, pooled by type) over that condition's start years
                (downturn = the 2005-2009 bust starts, expansion = the 2010-2019 starts; E-108b's phases):
                  e     = log((actual + 1) / (model median + 1)) of each five-year county total (+ = model too low);
                  shift = median of e (the phase's median miss, applied by the model as a level shift);
                  width errors = e - shift, sorted, 4 decimals (the phase's own error quantiles, used for range width
                          as validation/baseline_range_errors.json is in production).
                'typical' is the production baseline: no shift, production widths.
                Check G2 (E-134): the phase medians overall and by type reproduce baseline_cycle_bias.json exactly.
                Check G3 (E-134): leave-one-state-out, each state's rows in a phase scored with shift and widths from the
                other states' rows of that phase and type, applied as the model applies them (80% bounds M exp(q10),
                M exp(q90) of the uncentred errors; M the row's back-test median): coverage and median error.
        runs    Runs PA and NH and the masked states (D-157, validation/no_inspection.json; pass/fail only; the list is empty since D-284 lifted WA, NC, MI, MT) under each condition and
                without the flag, and checks G4: the chosen condition's headline equals its block entry, the typical
                entry equals production, ADU / missing-middle / TOD increments identical under typical and expansion (E-135:
                the downturn's carry the E-043 recession stress path), parking and
                fee P50 ordered downturn < typical < expansion, P10 <= P50 <= P90.
Why:    Paul (2026-10-18): cycle phase as an explicit condition; Glassbox compares policies under a chosen economy
        (typical, expansion or downturn, built from historical periods); it does not forecast the housing cycle (D-168).
Output: validation/economy_conditions.json (read by node cli/run.ts --economy); validation/experiments/e134/check.json
        (G2, G3) and runs.json (G4; PA and NH figures; masked states pass/fail only).
Usage:  uv run --frozen python -m pipeline.economy_conditions build --rows outputs/e134/backtest_2005_2020.json
        uv run --frozen python -m pipeline.economy_conditions runs [--draws N]
        uv run --frozen python -m pipeline.economy_conditions stress-runs --label before|after [--draws N]
        uv run --frozen python -m pipeline.economy_conditions stress-compare
        (E-135, D-173: runs every state without the flag and under each condition, before and after the downturn is
        paired with the E-043 recession stress path, and checks S1-S4; validation/experiments/e135/runs.json, PA and NH
        figures, masked states pass/fail only.)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path
from statistics import median

from pipeline import no_inspection

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "validation/economy_conditions.json"
CHECK = ROOT / "validation/experiments/e134/check.json"
RUNS = ROOT / "validation/experiments/e134/runs.json"
CYCLE = "validation/baseline_cycle_bias.json"
TYPES = ["rural", "suburban", "urban"]
PHASES = {
    "downturn": {"start_years": list(range(2005, 2010)), "window": "bust", "label": "downturn: like the 2005-2009 bust start years (five-year outcomes 2006-2014)"},
    "expansion": {"start_years": list(range(2010, 2020)), "window": "expansion", "label": "expansion: like the 2010-2019 start years (five-year outcomes 2011-2024)"},
}
FRAMING = ("Glassbox compares policies under a chosen economy (typical, expansion or downturn, built from historical periods); "
           "it does not forecast the housing cycle.")
CONDITIONS = ["typical", "expansion", "downturn"]
SCEN = ["adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark"]
# E-135 (D-173): the downturn's ADU, missing-middle and TOD increments carry the E-043 recession stress path.
INCREMENTS = (
    "Parking and fee increments (and lever runs that scale baseline draws) are computed on baseline homes and are"
    " recomputed under each condition. ADU, missing-middle and TOD increments come from eligible lots, pencil "
    "shares and uptake; they do not read the baseline. Under typical and expansion no condition changes their "
    "inputs (rates, credit, demand), so they are the same (there is no expansion stress path). Under downturn "
    "they take the E-043 recession stress path's rates, credit, costs and demand (E-135, D-173): downturn "
    "includes the recession stress path (E-043), a stress assumption, not a fitted relationship."
)
NOT_BASELINE = ["adu_benchmark", "missing_middle_benchmark", "tod_benchmark"]  # increments that do not read the baseline
ON_BASELINE = ["parking_benchmark", "fee_benchmark"]  # increments computed on baseline homes


def le(a: float, m: float) -> float:
    return math.log((a + 1) / (m + 1))


def quant(sorted_x: list[float], u: float) -> float:
    """Linear interpolation at u in [0, 1] over n points (model/src/baseline.ts calibrateDraws)."""
    n = len(sorted_x)
    pos = u * (n - 1)
    lo = math.floor(pos)
    hi = min(n - 1, lo + 1)
    return sorted_x[lo] + (sorted_x[hi] - sorted_x[lo]) * (pos - lo)


def conditioned(errs: list[float]) -> tuple[float, list[float]]:
    """(shift, sorted centred width errors at 4 decimals) of one phase and type."""
    s = median(errs)
    return s, sorted(round(e - s, 4) for e in errs)


def loso(rows: list[dict]) -> dict:
    """G3: leave-one-state-out coverage and median error under the transformation, overall and by type."""
    by_state: dict[str, list[dict]] = {}
    for r in rows:
        by_state.setdefault(r["s"], []).append(r)
    scored: list[tuple[str, float, bool, bool, str, int, float, float]] = []
    for st, held in by_state.items():
        rest = [r for r in rows if r["s"] != st]
        for t in TYPES:
            h = [r for r in held if r["t"] == t]
            if not h:
                continue
            s, w = conditioned([le(r["a"], r["m"]) for r in rest if r["t"] == t])
            q10, q25, q75, q90 = (s + quant(w, u) for u in (0.1, 0.25, 0.75, 0.9))
            for r in h:
                m, a = r["m"], r["a"]
                scored.append((t, le(a, m * math.exp(s)), m * math.exp(q10) <= a <= m * math.exp(q90),
                               m * math.exp(q25) <= a <= m * math.exp(q75), st, r["o"], a, m * math.exp(s)))
    def agg(sel):
        if not sel:
            return {"n_rows": 0}
        return {"n_rows": len(sel), "coverage_80": round(sum(x[2] for x in sel) / len(sel), 3), "coverage_50": round(sum(x[3] for x in sel) / len(sel), 3),
                "median_signed_log_error": round(median(x[1] for x in sel), 3) + 0.0}
    out = {"overall": agg(scored), **{t: agg([x for x in scored if x[0] == t]) for t in TYPES}}
    # Statewide level (reported, not gated): each state-start year's summed actuals vs summed conditioned medians.
    sums: dict[tuple[str, int], list[float]] = {}
    for x in scored:
        v = sums.setdefault((x[4], x[5]), [0.0, 0.0])
        v[0] += x[6]
        v[1] += x[7]
    out["statewide_level_reported"] = {"n_state_start_years": len(sums), "median_signed_log_error": round(median(le(a, m) for a, m in sums.values()), 3),
                                       "note": "sum of held-out county actuals vs sum of conditioned county medians (a level check; statewide range coverage needs the draws and is not checked)"}
    return out


def build(rows_path: Path) -> int:
    raw = rows_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    cyc = json.loads((ROOT / CYCLE).read_text())
    if sha != cyc["rows_file_sha256"]:
        raise SystemExit(f"{rows_path}: SHA-256 {sha} is not the committed E-108b rows ({CYCLE} rows_file_sha256 {cyc['rows_file_sha256']}); rerun its command")
    bt = json.loads(raw)
    sealed = bt["settings"].get("sealed_excluded") or {}
    if not sealed.get("county_years_dropped"):
        raise SystemExit("rows file: sealed county-years not dropped")
    rows = bt["rows"]
    conds: dict[str, dict] = {"typical": {"label": "typical: today's production baseline, unchanged (no shift; production range widths, validation/baseline_range_errors.json)",
                                          "shift_by_type": {t: 0 for t in TYPES}}}
    g2: dict[str, dict] = {}
    g3: dict[str, dict] = {}
    for c, spec in PHASES.items():
        sub = [r for r in rows if r["o"] in spec["start_years"]]
        got = sorted({r["o"] for r in sub})
        if got != spec["start_years"]:
            raise SystemExit(f"{c}: start years {got}")
        by_type = {}
        for t in TYPES:
            s, w = conditioned([le(r["a"], r["m"]) for r in sub if r["t"] == t])
            by_type[t] = {"n": len(w), "shift": round(s, 6), "width_errors": w}
        overall = round(median(le(r["a"], r["m"]) for r in sub), 3)
        want = cyc["windows"][spec["window"]]
        have = {"overall": overall, **{t: round(median(le(r["a"], r["m"]) for r in sub if r["t"] == t), 3) for t in TYPES}}
        exp = {k: want[k]["median_signed_log_error"] for k in ["overall", *TYPES]}
        if have != exp:
            raise SystemExit(f"G2 {c}: phase medians {have} do not reproduce {CYCLE} {spec['window']} {exp}")
        g2[c] = {"reproduced": exp, "n_rows": len(sub), "n_states": len({r['s'] for r in sub})}
        conds[c] = {"label": spec["label"], "start_years": spec["start_years"], "e108b_window": spec["window"],
                    "median_signed_log_error_before": overall, "shift_by_type": {t: by_type[t]["shift"] for t in TYPES},
                    "by_type": by_type}
        g3[c] = loso(sub)
    doc = {
        "description": __doc__.split("\n\n")[0],
        "experiment": "E-134", "decision": "D-169", "framing": FRAMING,
        "error": "e = log((actual + 1) / (model median + 1)) of five-year county totals, held-out back-test; + = model too low",
        "transformation": ("Condition P, county type t (production county-type rule): after the E-105/E-117 anchor and before E-036 range calibration, "
                           "every draw of the county (every year) is multiplied by exp(shift[P][t]); range calibration then maps the draws by rank onto "
                           "the phase's centred width errors of type t instead of validation/baseline_range_errors.json. Each county's five-year draws "
                           "become M x exp(shift + Q(u)), M the production simulated median and Q the empirical quantile of the width errors: today's "
                           "median carried through the phase's own errors. Rate and channel multipliers then apply as in production. typical: unchanged."),
        "increments": INCREMENTS,
        "source_rows": {"command": cyc["command"], "rows_file_sha256": sha, "sealed": sealed, "file_checked_against": CYCLE},
        "conditions": conds,
    }
    DEST.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n")
    CHECK.parent.mkdir(parents=True, exist_ok=True)
    gates = {}
    for c, r in g3.items():
        gates[c] = {"coverage_80_overall": 0.75 <= r["overall"]["coverage_80"] <= 0.85,
                    "coverage_80_by_type": all(0.70 <= r[t]["coverage_80"] <= 0.90 for t in TYPES),
                    "median_error_overall": abs(r["overall"]["median_signed_log_error"]) <= 0.05,
                    "median_error_by_type": all(abs(r[t]["median_signed_log_error"]) <= 0.10 for t in TYPES)}
    check = {"experiment": "E-134", "G2_construction": {"pass": True, "rows_file_sha256": sha, "phases": g2},
             "G3_leave_one_state_out": {"pass": all(all(g.values()) for g in gates.values()), "gates": gates, "results": g3,
                                         "production_in_phase": {c: conds[c]["median_signed_log_error_before"] for c in PHASES}}}
    CHECK.write_text(json.dumps(check, indent=1) + "\n")
    print(json.dumps({"G2": g2, "G3": {c: {k: v for k, v in r.items()} for c, r in g3.items()}, "gates": gates}, indent=1))
    return 0


REUSE = False  # runs --reuse: re-check outputs already written by this command (same code), without rerunning


def _run(st: str, out: Path, econ: str | None, draws: str | None) -> dict:
    if REUSE and (out / f"run_{st}.json").exists():
        return json.loads((out / f"run_{st}.json").read_text())
    args = ["node", "cli/run.ts", "--state", st, "--sensitivity", "skip", "--out-dir", str(out)]
    if econ:
        args += ["--economy", econ]
    if draws:
        args += ["--draws", draws]
    p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):  # 2 = napkin review flag (output still written)
        detail = "" if no_inspection.is_masked(st) else "\n" + p.stderr[-2000:]  # D-157: masked states, exit code only
        raise SystemExit(f"run {st} {econ}: exit {p.returncode}{detail}")
    return json.loads((out / f"run_{st}.json").read_text())


def _rng(r: dict) -> list[int]:
    return [r["p10"], r["p50"], r["p90"]]


def check_state(st: str, draws: str | None) -> tuple[dict, dict]:
    """G4 for one state: (checks, table). The table is for unmasked states only (callers drop it for masked ones)."""
    base = ROOT / "outputs/e134/runs" / st
    prod = _run(st, base / "none", None, draws)
    runs = {c: _run(st, base / c, c, draws) for c in CONDITIONS}
    blk = {c: runs[c]["economy_conditions"] for c in CONDITIONS}
    checks: dict[str, bool] = {}
    checks["no_block_without_flag"] = "economy_conditions" not in prod
    same = lambda b: json.dumps({k: {f: x for f, x in v.items() if f != "chosen"} for k, v in b["conditions"].items()}, sort_keys=True)  # 'chosen' marks the run's own
    checks["blocks_identical_across_runs"] = all(same(blk[c]) == same(blk["typical"]) and blk[c]["conditions"][c]["chosen"] for c in CONDITIONS)
    ent = {c: blk["typical"]["conditions"][c] for c in CONDITIONS}
    inc = lambda run, k: next(x for x in run["scenarios"] if x["scenario"] == k)["increment_vs_baseline"]["five_year_total"]
    checks["headline_equals_entry"] = all(_rng(runs[c]["baseline"]["five_year_total"]) == _rng(ent[c]["baseline_five_year"])
                                          and all(_rng(inc(runs[c], k)) == _rng(ent[c]["increments_five_year"][k]) for k in SCEN) for c in CONDITIONS)
    checks["typical_equals_production"] = (_rng(prod["baseline"]["five_year_total"]) == _rng(ent["typical"]["baseline_five_year"])
                                           and all(_rng(inc(prod, k)) == _rng(ent["typical"]["increments_five_year"][k]) for k in SCEN))
    checks["typical_run_equals_production"] = (prod["baseline"] == runs["typical"]["baseline"] and prod["scenarios"] == runs["typical"]["scenarios"])
    # E-135 (D-173): the same under typical and expansion; the downturn's carry the E-043 recession stress path.
    checks["adu_mm_tod_same_typical_expansion"] = all(_rng(ent["expansion"]["increments_five_year"][k]) == _rng(ent["typical"]["increments_five_year"][k]) for k in NOT_BASELINE)
    on_base = ON_BASELINE + [k for k in ["fee_companion_documented_fees"] if k in ent["typical"]["increments_five_year"]]
    checks["parking_fee_ordered"] = all(ent["downturn"]["increments_five_year"][k]["p50"] < ent["typical"]["increments_five_year"][k]["p50"] < ent["expansion"]["increments_five_year"][k]["p50"] for k in on_base)
    checks["baseline_ordered"] = ent["downturn"]["baseline_five_year"]["p50"] < ent["typical"]["baseline_five_year"]["p50"] < ent["expansion"]["baseline_five_year"]["p50"]
    ranges = [ent[c]["baseline_five_year"] for c in CONDITIONS] + [ent[c]["increments_five_year"][k] for c in CONDITIONS for k in ent[c]["increments_five_year"]]
    checks["p10_le_p50_le_p90"] = all(r["p10"] <= r["p50"] <= r["p90"] for r in ranges)
    table = {c: {"baseline_five_year": ent[c]["baseline_five_year"], **{k: ent[c]["increments_five_year"][k] for k in SCEN}} for c in CONDITIONS}
    return checks, table


def runs(draws: str | None) -> int:
    masked = no_inspection.masked_fips()
    out: dict[str, dict] = {"experiment": "E-134", "draws": int(draws) if draws else "production (assumptions/baseline.yaml draws)", "states": {}}
    ok = True
    for st in ["42", "33", *sorted(masked)]:
        checks, table = check_state(st, draws)
        passed = all(checks.values())
        ok &= passed
        if st in masked:
            out["states"][st] = {"masked_D157": True, "pass": passed}  # pass/fail only
            print(st, "masked (D-157):", "pass" if passed else "FAIL")
        else:
            out["states"][st] = {"pass": passed, "checks": checks, "five_year_by_condition": table}
            print(st, "pass" if passed else "FAIL", {k: v for k, v in checks.items() if not v} or "")
    out["G4_pass"] = ok
    RUNS.parent.mkdir(parents=True, exist_ok=True)
    RUNS.write_text(json.dumps(out, indent=1) + "\n")
    return 0 if ok else 1


# E-135 (D-173): the downturn paired with the E-043 recession stress path for ADU, missing middle and TOD.
STRESS_LABEL = "downturn includes the recession stress path (E-043), a stress assumption, not a fitted relationship"
E135 = ROOT / "outputs/e135"
E135_RUNS = ROOT / "validation/experiments/e135/runs.json"
VOLATILE = {"run_id", "model_code_sha256"}  # differ between code versions by construction (E-134 G1)


def _strip(x):
    if isinstance(x, dict):
        return {k: _strip(v) for k, v in x.items() if k not in VOLATILE}
    if isinstance(x, list):
        return [_strip(v) for v in x]
    return x


def stress_runs(label: str, draws: str | None) -> int:
    """Runs every state (PA, NH, masked) without the flag and under each condition into outputs/e135/<label>/."""
    for st in ["42", "33", *sorted(no_inspection.masked_fips())]:
        base = E135 / label / st
        _run(st, base / "none", None, draws)
        for c in CONDITIONS:
            _run(st, base / c, c, draws)
        print(st, label, "done")
    return 0


def _load(label: str, st: str, c: str) -> dict:
    return json.loads((E135 / label / st / c / f"run_{st}.json").read_text())


def stress_check(st: str) -> tuple[dict, dict]:
    """E-135 S1-S4 for one state: (checks, table). Tables are for unmasked states only (callers drop masked ones)."""
    b = {c: _load("before", st, c) for c in ["none", *CONDITIONS]}
    a = {c: _load("after", st, c) for c in ["none", *CONDITIONS]}
    eb = {c: b["typical"]["economy_conditions"]["conditions"][c] for c in CONDITIONS}
    ea = {c: a["typical"]["economy_conditions"]["conditions"][c] for c in CONDITIONS}
    nochosen = lambda e: {k: v for k, v in e.items() if k != "chosen"}
    on_base = ON_BASELINE + [k for k in ["fee_companion_documented_fees"] if k in ea["typical"]["increments_five_year"]]
    inc = lambda run, k: next(x for x in run["scenarios"] if x["scenario"] == k)["increment_vs_baseline"]["five_year_total"]
    ck: dict[str, bool] = {}
    ck["S1_no_flag_run_unchanged"] = _strip(a["none"]) == _strip(b["none"]) and "economy_conditions" not in a["none"]
    ck["S2_typical_expansion_entries_unchanged"] = all(nochosen(ea[c]) == nochosen(eb[c]) for c in ["typical", "expansion"])
    ck["S2_typical_expansion_runs_unchanged"] = all(a[c]["baseline"] == b[c]["baseline"] and a[c]["scenarios"] == b[c]["scenarios"] for c in ["typical", "expansion"])
    ck["S2_downturn_baseline_parking_fees_unchanged"] = (ea["downturn"]["baseline_five_year"] == eb["downturn"]["baseline_five_year"]
        and all(ea["downturn"]["increments_five_year"][k] == eb["downturn"]["increments_five_year"][k] for k in on_base)
        and a["downturn"]["baseline"] == b["downturn"]["baseline"]
        and all(inc(a["downturn"], k) == inc(b["downturn"], k) for k in on_base))
    p50 = lambda c, k: ea[c]["increments_five_year"][k]["p50"]
    ck["S3_adu_lower"] = p50("downturn", "adu_benchmark") < p50("typical", "adu_benchmark")
    ck["S3_mm_tod_not_higher"] = all(p50("downturn", k) <= p50("typical", k) for k in ["missing_middle_benchmark", "tod_benchmark"])
    blk = {c: a[c]["economy_conditions"] for c in CONDITIONS}
    same = lambda bl: json.dumps({**{k: v for k, v in bl.items() if k not in ("conditions", "chosen")}, "conditions": {k: nochosen(v) for k, v in bl["conditions"].items()}}, sort_keys=True)
    ck["S4_blocks_identical_across_runs"] = all(same(blk[c]) == same(blk["typical"]) and blk[c]["conditions"][c]["chosen"] for c in CONDITIONS)
    ck["S4_headline_equals_entry"] = all(_rng(a[c]["baseline"]["five_year_total"]) == _rng(ea[c]["baseline_five_year"])
                                         and all(_rng(inc(a[c], k)) == _rng(ea[c]["increments_five_year"][k]) for k in SCEN) for c in CONDITIONS)
    ck["S4_adu_mm_tod_same_typical_expansion"] = all(ea["expansion"]["increments_five_year"][k] == ea["typical"]["increments_five_year"][k] for k in NOT_BASELINE)
    ck["S4_parking_fee_ordered"] = all(p50("downturn", k) < p50("typical", k) < p50("expansion", k) for k in on_base)
    ranges = [ea[c]["baseline_five_year"] for c in CONDITIONS] + [ea[c]["increments_five_year"][k] for c in CONDITIONS for k in ea[c]["increments_five_year"]]
    ck["S4_p10_le_p50_le_p90"] = all(r["p10"] <= r["p50"] <= r["p90"] for r in ranges)
    ck["S4_no_stress_path_on_typical_expansion"] = all("stress_path" not in ea[c] for c in ["typical", "expansion"])
    ck["S4_label_verbatim"] = (ea["downturn"].get("stress_path", {}).get("label") == STRESS_LABEL
                               and blk["typical"].get("downturn_stress_path", {}).get("label") == STRESS_LABEL)
    tab = lambda e: {c: {"baseline_five_year": e[c]["baseline_five_year"], **{k: e[c]["increments_five_year"][k] for k in SCEN}} for c in CONDITIONS}
    return ck, {"before": tab(eb), "after": tab(ea)}


def stress_compare() -> int:
    masked = no_inspection.masked_fips()
    out: dict[str, dict] = {"experiment": "E-135", "decision": "D-173", "label": STRESS_LABEL, "states": {}}
    ok = True
    for st in ["42", "33", *sorted(masked)]:
        checks, table = stress_check(st)
        passed = all(checks.values())
        ok &= passed
        if st in masked:
            out["states"][st] = {"masked_D157": True, "pass": passed}  # pass/fail only
            print(st, "masked (D-157):", "pass" if passed else "FAIL")
        else:
            out["states"][st] = {"pass": passed, "checks": checks, "five_year_by_condition": table}
            print(st, "pass" if passed else "FAIL", {k: v for k, v in checks.items() if not v} or "")
    out["pass"] = ok
    E135_RUNS.parent.mkdir(parents=True, exist_ok=True)
    E135_RUNS.write_text(json.dumps(out, indent=1) + "\n")
    return 0 if ok else 1


# E-135 amendment 1 (D-173): opt-in lever increments that do not read the baseline take the stress path under downturn.
E135_LEV = ROOT / "outputs/e135lev"
E135_LEVERS = ROOT / "validation/experiments/e135/levers.json"
LEVER_BLOCKS = ["commercial_by_right_scenario", "lot_size_cap_scenario", "approval_clock_scenario", "single_stair_scenario",
                "manufactured_housing_scenario", "office_conversion_scenario"]
LEVER_SETS = {"L": "--commercial-by-right tx --lot-size-cap tx_sb15 --approval-clock wy_hb2 --single-stair mt_sb213 --manufactured road301 --office-conversion cap_pdcp",
              "B": "the SB 1346 clock (--approval-clock pa_sb1346; PA with its --exclude-places)"}


def _lever_headline(b: dict) -> dict | None:
    if "increment_vs_baseline" in b:
        return b["increment_vs_baseline"]["five_year_total"]
    if b.get("estimated") and "homes_added_by_programme" in b:  # office conversion: the programme's added homes
        return b["homes_added_by_programme"]["increment_vs_baseline"]["five_year_total"]
    return None


EXPECTED_STRESSED = {"42": {"commercial_by_right_scenario", "manufactured_housing_scenario", "office_conversion_scenario"},
                     "33": {"commercial_by_right_scenario", "manufactured_housing_scenario"}}  # office conversion: PA only
MIRRORS = {"manufactured_lever_increment", "homes_from_office_conversion_not_new_construction_permits"}  # value_gap lines of stressed levers
NOT_STRESSED_WHY = {"approval_clock_scenario": "not stressed: the clause on new 1-unit homes reads the baseline",
                    "lot_size_cap_scenario": "not stressed: reads the baseline (subdivision channel)",
                    "single_stair_scenario": "not stressed: reads the baseline"}


def _drop(x, keys):
    if isinstance(x, dict):
        return {k: _drop(v, keys) for k, v in x.items() if k not in keys}
    if isinstance(x, list):
        return [_drop(v, keys) for v in x]
    return x


def lever_check(st: str) -> tuple[dict, dict]:
    """A1-A4 for one unmasked state (PA, NH): checks and the lever table, before and after."""
    ld = lambda lab, ls, c: json.loads((E135_LEV / lab / st / ls / c / f"run_{st}.json").read_text())
    rng = lambda r: None if r is None else {k: r[k] for k in ("p10", "p50", "p90")}
    ck: dict[str, bool] = {}
    table: dict[str, dict] = {}
    for ls in LEVER_SETS:
        b = {c: ld("before", ls, c) for c in ["none", *CONDITIONS]}
        a = {c: ld("after", ls, c) for c in ["none", *CONDITIONS]}
        ck[f"{ls}_A1_no_flag_unchanged"] = _strip(a["none"]) == _strip(b["none"])
        def drop_dsp(r):
            r = _strip(r)
            for f in ("downturn_stress_path", "limits"):  # disclosure text updated by the amendment; no number
                r.get("economy_conditions", {}).pop(f, None)
            return r
        ck[f"{ls}_A2_typical_expansion_unchanged"] = all(drop_dsp(a[c]) == drop_dsp(b[c]) for c in ["typical", "expansion"])
        da, db = a["downturn"], b["downturn"]
        stressed = {k for k in LEVER_BLOCKS if k in da and "stress_path" in da[k]}
        rest = lambda r: _drop(drop_dsp(r), stressed | MIRRORS)
        ck[f"{ls}_A3_downturn_rest_unchanged"] = rest(da) == rest(db)  # the whole run but the stressed blocks and their value_gap lines
        ok4 = stressed == (EXPECTED_STRESSED[st] if ls == "L" else set())
        for k in sorted(stressed):
            ha, hb = _lever_headline(da[k]), _lever_headline(db[k])
            ok4 &= (da[k]["stress_path"]["label"] == STRESS_LABEL and ha is not None and hb is not None
                    and ha["p10"] <= ha["p50"] <= ha["p90"] and ha["p50"] <= hb["p50"])
            others = {}
            for oa, ob in zip(da[k].get("other_variants") or [], db[k].get("other_variants") or []):
                fa, fb = oa.get("five_year_total"), ob.get("five_year_total")
                if isinstance(fa, dict) and isinstance(fb, dict) and "p50" in fa:
                    others[oa["variant"]] = {"before": rng(fb), "after": rng(fa)}
                    if "stress_path" in oa or k == "commercial_by_right_scenario":
                        ok4 &= fa["p50"] <= fb["p50"]
            table[f"{ls}:{k}"] = {"applies_to": da[k]["stress_path"]["applies_to"],
                                  "before": {c: rng(_lever_headline(b[c][k])) for c in CONDITIONS},
                                  "after": {c: rng(_lever_headline(a[c][k])) for c in CONDITIONS},
                                  **({"other_variants_downturn": others} if others else {})}
        ck[f"{ls}_A4_expected_blocks_stressed_down_or_flat_labelled"] = ok4
        for k in LEVER_BLOCKS:
            if k in da and k not in stressed and _lever_headline(da[k]) is not None:
                why = NOT_STRESSED_WHY.get(k, "not stressed")
                if k == "approval_clock_scenario" and da[k].get("variant") == "pa_sb1346":
                    why = "not stressed: registered, not adopted (A4 failed: rose under the stress; first_pass in sb1346_first_pass.json)"
                table[f"{ls}:{k}"] = {"applies_to": why, "downturn": rng(_lever_headline(da[k]))}
    return ck, table


def lever_compare() -> int:
    out: dict = {"experiment": "E-135 amendment 1", "decision": "D-173", "label": STRESS_LABEL, "lever_sets": LEVER_SETS,
                 "masked": "not run for levers (D-157); goldens cover their production runs", "states": {}}
    ok = True
    for st in ["42", "33"]:
        checks, table = lever_check(st)
        ok &= all(checks.values())
        out["states"][st] = {"pass": all(checks.values()), "checks": checks, "levers_five_year": table}
        print(st, "pass" if all(checks.values()) else "FAIL", {k: v for k, v in checks.items() if not v} or "")
    out["pass"] = ok
    E135_LEVERS.write_text(json.dumps(out, indent=1) + "\n")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--rows", default="outputs/e134/backtest_2005_2020.json")
    r = sub.add_parser("runs")
    r.add_argument("--draws")
    r.add_argument("--reuse", action="store_true")
    sr = sub.add_parser("stress-runs")
    sr.add_argument("--label", required=True, choices=["before", "after"])
    sr.add_argument("--draws")
    sub.add_parser("stress-compare")
    sub.add_parser("lever-compare")
    a = ap.parse_args()
    global REUSE
    REUSE = getattr(a, "reuse", False)
    if a.cmd == "stress-runs":
        return stress_runs(a.label, a.draws)
    if a.cmd == "stress-compare":
        return stress_compare()
    if a.cmd == "lever-compare":
        return lever_compare()
    return build(ROOT / a.rows) if a.cmd == "build" else runs(a.draws)


if __name__ == "__main__":
    raise SystemExit(main())
