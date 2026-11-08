"""E-191 (D-346): the missing-middle uptake refit: development readings on the three tuning cases (not registered).

What:   Estimates one number, the mature middle-housing rate mm_portland_rate_per_1000 (production: triangular 1 / 2 / 4,
        mode 2), on the three scored missing-middle TUNING cases only (Minneapolis 2040, Portland RIP, Austin HOME),
        and reports leave-one-case-out readings as development data (docs/E191-DESIGN.md section 4). The rule below,
        the development gate included, was written in this file before any run; it was not committed before the run.
          Arm freeze3  = production as it is (no flag).
          Arm uptake   = production with the rate at mode r (cli/run.ts --e191-mm-rate r: triangular r/2, r, 2r); every
                         other setting, the anchor share, the ramp and the start level (start_level_years 3) unchanged.
        Each case is run as of its date on production settings only (D-252, D-253: no overlay; the refit folder holds
        only the case's committed range-error files), with the case's own command (pipeline/retrocast.py
        run_command), and scored on the actual already in its score.json (no outcome is loaded again).
        The scored measure is the case's registered one: Census BPS units in 2-4 unit buildings in the city over its
        window (with_reform_2_4), the outcome measure of every scored missing-middle case and of production (BPS
        units authorized, CLAUDE.md section 4.1).
        Loss: the weighted interval score on log(units + 1) from the median and the nine central ranges p05-p95 to
        p45-p55 (protocol v2's scale), equal case weights.
        Estimate: r* = the grid rate with the lowest mean loss over the three cases (ties: nearest production's 2 in log
        distance). Leave-one-case-out: each case scored at the rate chosen on the other two. Identified: r* and every
        fold's choice lie strictly inside the grid (not 0.05, not 4). Development gate: "proceed" (to a registration
        that would spend the sealed Spokane case) only if identified AND the leave-one-case-out mean loss is below
        freeze-3's on the same three cases; otherwise "stop". Result (2026-11-08): STOP (validation/accuracy/e191/).
Why:    E-074 passed a leave-one-case-out rule but was held (D-113): every fold sat at its grid floor 0.5, the start
        level carried about a quarter of the gain, and the scored measure was not stated as the target. E-191 extends
        the grid to 0.05, keeps the start level and the anchor at production, states the measure, and confirms once on
        a sealed case (Spokane, only after Paul's written approval) instead of adopting on development data. E-191 is
        not registered because its development gate returned STOP; nothing is scored, no seal is opened.
Inputs: validation/retrocasts/cases/<case>.json, validation/retrocasts/<case>/{score.json, baseline_range_errors.json,
        place_2_4_range_errors.json}, data/asof/<case>/ (git-ignored as-of builds of the three tuning cases).
Output: validation/accuracy/e191/dev_readings.json, validation/accuracy/e191/posthoc.json (from the stored loss
        table only, labelled post hoc); run folders under outputs/e191/ (git-ignored).
Usage:  uv run --frozen python -m pipeline.e191_uptake dev [--workers 3]      # 1 + 18 x 3 as-of runs, then the readings
        uv run --frozen python -m pipeline.e191_uptake posthoc                    # post hoc readings, no run
        uv run --frozen python -m pipeline.e191_uptake prospective --arm freeze3|uptake   # PA and NH, frozen in the ledger
                                                         (only for a registered E-191; not run while the gate says STOP)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e191"
DEV = "validation/accuracy/e191/dev_readings.json"
LEDGER = "validation/forecast_ledger.jsonl"
# The three scored missing-middle tuning cases: a whitelist. Raleigh, Grand Rapids, Spokane and the Montana reserve are
# never fitted, run or read here.
CASES = ("mpls_2040_2019", "portland_rip_2020", "austin_home_2023")
NEVER = ("raleigh_missing_middle_2021", "grand_rapids_housing_now_2018", "spokane_boca_2022", "montana_sb528_adu_2023",
         "montana_sb323_duplexes_2023")
R_GRID = (0.05, 0.075, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)
PRODUCTION_R = 2.0
QK = ("p05", "p10", "p15", "p20", "p25", "p30", "p35", "p40", "p45", "p50", "p55", "p60", "p65", "p70", "p75", "p80", "p85", "p90", "p95")
CANDIDATE_LABEL = "E-191 candidate arm, not production"
PROSPECTIVE_STATES = ("42", "33")
PROSPECTIVE_SCENARIOS = ("missing_middle_benchmark",)


def wis_log(y: float, q: dict) -> float:
    """Weighted interval score on log(x + 1): the median and the nine central ranges p05-p95 ... p45-p55 (alpha 0.1 to
    0.9), divided by 9.5 (Bracher et al. 2021; the E-189 form)."""
    ly, lq = math.log1p(y), [math.log1p(q[k]) for k in QK]
    tot = 0.5 * abs(ly - lq[9])
    for k in range(9):
        a = 0.1 * (k + 1)
        lo, hi = lq[k], lq[18 - k]
        tot += (a / 2) * ((hi - lo) + (2 / a) * max(lo - ly, 0) + (2 / a) * max(ly - hi, 0))
    return tot / 9.5


def interval_score_80(y: float, q: dict) -> float:
    lo, hi = q["p10"], q["p90"]
    return (hi - lo) + 20 * max(0.0, lo - y) + 20 * max(0.0, y - hi)


def readings(y: float, q: dict) -> dict:
    return {"wis_log": round(wis_log(y, q), 4), "log_error": round(math.log((y + 1) / (q["p50"] + 1)), 4),
            "inside_80": q["p10"] <= y <= q["p90"], "interval_score_80": round(interval_score_80(y, q), 1),
            "p10_p50_p90": [q["p10"], q["p50"], q["p90"]]}


def nearest_production(r: float) -> float:
    return abs(math.log(r / PRODUCTION_R))


def choose(loss: dict[float, dict[str, float]], cases: tuple[str, ...] | list[str]) -> float:
    """The grid rate with the lowest mean loss over `cases` (rounded to 1e-9), ties to the rate nearest production."""
    return min(R_GRID, key=lambda r: (round(sum(loss[r][c] for c in cases) / len(cases), 9), nearest_production(r)))


def identified(r: float) -> bool:
    return R_GRID[0] < r < R_GRID[-1]


def evaluate(loss: dict[float, dict[str, float]], c0: dict[str, float]) -> dict:
    """The estimate, the folds and the development comparison from a loss table (rate -> case -> WIS on log scale) and
    freeze-3's loss per case. Pure: tests/python/test_e191.py checks it on synthetic tables."""
    full = choose(loss, CASES)
    folds = {}
    for held in CASES:
        train = [c for c in CASES if c != held]
        r = choose(loss, train)
        folds[held] = {"fit_on": train, "chosen": r, "held_out_wis_log": round(loss[r][held], 4), "freeze3_wis_log": round(c0[held], 4)}
    loco = sum(f["held_out_wis_log"] for f in folds.values()) / len(CASES)
    base = sum(c0[c] for c in CASES) / len(CASES)
    ident = identified(full) and all(identified(f["chosen"]) for f in folds.values())
    return {"estimate": full, "identified": ident, "folds": folds,
            "loco_mean_wis_log": round(loco, 4), "freeze3_mean_wis_log": round(base, 4),
            "loco_beats_freeze3": loco < base,
            "development_gate": "proceed" if ident and loco < base else "stop",
            "full_fit_mean_wis_log": round(sum(loss[full][c] for c in CASES) / len(CASES), 4)}


# ----------------------------------------------------------------------------------------------------- the as-of runs

def _case(case_id: str) -> dict:
    if case_id not in CASES or case_id in NEVER:
        raise SystemExit(f"e191: {case_id} is not one of the three tuning cases {CASES}")
    from pipeline.retrocast import load_case
    return load_case(case_id)


def actual(case_id: str) -> float:
    _case(case_id)
    return float(json.loads((ROOT / f"validation/retrocasts/{case_id}/score.json").read_text())["actual"])


def arm_name(r: float | None) -> str:
    return "freeze3" if r is None else f"r{r:g}"


def run_case(case_id: str, r: float | None, fresh: bool = False) -> dict:
    """One as-of run of a tuning case on production settings, with the candidate rate r (None: freeze-3 as it is)."""
    from pipeline.retrocast import extract, run_command
    case = _case(case_id)
    refit = OUT / arm_name(r) / case_id
    res_path = refit / "forecast.json"
    if res_path.exists() and not fresh:
        return json.loads(res_path.read_text())
    if refit.exists():
        shutil.rmtree(refit)
    refit.mkdir(parents=True)
    src = ROOT / f"validation/retrocasts/{case_id}"
    for f in ("baseline_range_errors.json", "place_2_4_range_errors.json"):  # range errors only: no overlay (D-252)
        shutil.copy(src / f, refit / f)
    data = ROOT / f"data/asof/{case_id}"
    if not (data / "asof_manifest.json").is_file():
        raise SystemExit(f"e191: {data.relative_to(ROOT)} is missing (the case's as-of build; uv run python -m pipeline.retrocast build {case_id})")
    run_dir = refit / "run"
    cmd = run_command(case, data, run_dir, refit) + ([] if r is None else ["--e191-mm-rate", f"{r:g}"])
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if p.returncode not in (0, 2):
        raise SystemExit(f"e191: {case_id} {arm_name(r)}: run failed\n{(p.stderr or p.stdout)[-3000:]}")
    run = json.loads((run_dir / f"run_{case['state']}.json").read_text())
    s = run["reproduce"]["settings"]
    if r is None and s.get("status") != "production":
        raise SystemExit(f"e191: {case_id} freeze3: the run is not on production settings ({s})")
    if r is not None and (s.get("status") != CANDIDATE_LABEL or s["mm_portland_rate_per_1000"]["mode"] != r):
        raise SystemExit(f"e191: {case_id} {arm_name(r)}: the run is not the E-191 candidate at rate {r} ({s})")
    q = extract(run, case["forecast"])
    if "quantiles" not in q:
        raise SystemExit(f"e191: {case_id}: the run saved no quantiles (E-108)")
    res = {"case": case_id, "arm": arm_name(r), "rate": r, "q": {**{k: q[k] for k in ("p10", "p50", "p90")}, **q["quantiles"]},
           "run_id": run["run_id"], "settings": s["status"], "command": " ".join(cmd[1:])}
    res_path.write_text(json.dumps(res, indent=1))
    return res


def cmd_dev(workers: int, fresh: bool) -> dict:
    jobs = [(c, None) for c in CASES] + [(c, r) for r in R_GRID for c in CASES]
    with ThreadPoolExecutor(workers) as ex:
        runs = list(ex.map(lambda j: run_case(*j, fresh=fresh), jobs))
    by = {(x["case"], x["rate"]): x for x in runs}
    y = {c: actual(c) for c in CASES}
    loss = {r: {c: wis_log(y[c], by[(c, r)]["q"]) for c in CASES} for r in R_GRID}
    c0 = {c: wis_log(y[c], by[(c, None)]["q"]) for c in CASES}
    ev = evaluate(loss, c0)
    # Check: the candidate flag at production's own rate reproduces freeze-3 exactly (the arm changes one thing only).
    same = {c: by[(c, PRODUCTION_R)]["q"] == by[(c, None)]["q"] for c in CASES}
    if not all(same.values()):
        raise SystemExit(f"e191: --e191-mm-rate 2 does not reproduce freeze-3 ({same}); the candidate path changes more than the rate")
    r_star = ev["estimate"]
    full_rows = {c: {"freeze3": readings(y[c], by[(c, None)]["q"]), "uptake_at_estimate": readings(y[c], by[(c, r_star)]["q"])} for c in CASES}
    for held, f in ev["folds"].items():
        f["held_out"] = readings(y[held], by[(held, f["chosen"])]["q"])
        f["freeze3"] = readings(y[held], by[(held, None)]["q"])
    # Sensitivity (guard G-D), reported only: the estimate under two other losses, and the loss curve near the estimate.
    is80 = {r: {c: interval_score_80(y[c], by[(c, r)]["q"]) for c in CASES} for r in R_GRID}
    abs_err = {r: {c: abs(math.log((y[c] + 1) / (by[(c, r)]["q"]["p50"] + 1))) for c in CASES} for r in R_GRID}
    i = R_GRID.index(r_star)
    out = {
        "experiment": "E-191", "decision": "D-346", "what": "development readings on the three tuning cases (docs/E191-DESIGN.md section 4); rule written before any run",
        "label": "development data: the three tuning cases were scored and seen before (E-074, D-113, D-286); these readings are disclosed in advance and decide nothing on their own",
        "cases": list(CASES), "never_read": list(NEVER),
        "actuals_from": {c: f"validation/retrocasts/{c}/score.json" for c in CASES}, "actuals": y,
        "measure": "Census BPS units in 2-4 unit buildings in the city over the case's registered window (with_reform_2_4)",
        "settings": "production (D-252, D-253: no overlay); the candidate differs only in mm_portland_rate_per_1000 (cli/run.ts --e191-mm-rate)",
        "grid": list(R_GRID), "production_rate": PRODUCTION_R,
        "loss": "WIS on log(units + 1), median and nine central ranges, equal case weights",
        "loss_table": {f"{r:g}": {c: round(v, 4) for c, v in loss[r].items()} for r in R_GRID},
        "freeze3_loss": {c: round(v, 4) for c, v in c0.items()},
        **ev,
        "per_case_at_estimate": full_rows,
        "flag_reproduces_freeze3_at_rate_2": same,
        "sensitivity": {
            "estimate_under_interval_score_80": choose(is80, CASES),
            "estimate_under_mean_abs_log_error": choose(abs_err, CASES),
            "loss_at_neighbours": {f"{R_GRID[j]:g}": round(sum(loss[R_GRID[j]].values()) / len(CASES), 4) for j in range(max(0, i - 2), min(len(R_GRID), i + 3))},
            "fold_choices": sorted({f["chosen"] for f in ev["folds"].values()}),
        },
        "runs": {f"{c}|{arm_name(r)}": {"run_id": by[(c, r)]["run_id"], "settings": by[(c, r)]["settings"]} for (c, r) in sorted(by, key=lambda k: (k[0], -1 if k[1] is None else k[1]))},
        "computed_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    (ROOT / DEV).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / DEV).write_text(json.dumps(out, indent=1) + "\n")
    return out


# --------------------------------------------------------------------------------- prospective ledger (non-gating)

def prospective_path(arm: str) -> str:
    return f"validation/accuracy/e191/prospective_{arm}.json"


def prospective_run_id(arm: str) -> str:
    return f"e191-{arm}-prospective-pa-nh-2027-2031"


def build_prospective(arm: str, rate: float | None) -> dict:
    """Both arms' current production five-year missing-middle benchmark for PA and NH (2027-2031), frozen for a later
    look; non-gating (the registration's prospective_ledger)."""
    states = {}
    meta = None
    for st in PROSPECTIVE_STATES:
        out_dir = OUT / f"prospective_{arm}"
        cmd = ["node", "cli/run.ts", "--state", st, "--sensitivity", "skip", "--out-dir", str(out_dir.relative_to(ROOT))]
        if rate is not None:
            cmd += ["--e191-mm-rate", f"{rate:g}"]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(f"e191 prospective: state {st} failed\n{(p.stderr or p.stdout)[-2000:]}")
        run = json.loads((out_dir / f"run_{st}.json").read_text())
        sc = {s["scenario"]: s["increment_vs_baseline"]["five_year_total"] for s in run["scenarios"] if s["scenario"] in PROSPECTIVE_SCENARIOS}
        states[st] = {"run_id": run["run_id"], "settings": run["reproduce"]["settings"]["status"],
                      "baseline_five_year_total": run["baseline"]["five_year_total"], "increments_five_year": sc}
        meta = {"model_code_sha256": run["reproduce"]["model_code_sha256"], "command": run["reproduce"]["command"]}
    return {"experiment": "E-191", "arm": arm, "rate_mode": rate if rate is not None else PRODUCTION_R,
            "what": "prospective, non-gating: each arm's production missing-middle benchmark increment for PA and NH, 2027-2031, as computed now",
            "model_code_sha256": meta["model_code_sha256"], "built_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "states": states}


def append_ledger(rel: str, run_id: str, root: Path = ROOT) -> dict:
    body = (root / rel).read_bytes()
    doc = json.loads(body)
    row = {"run_id": run_id, "file": rel, "date": dt.datetime.now(dt.UTC).date().isoformat(),
           "sha256": hashlib.sha256(body).hexdigest(), "model_code_sha256": doc["model_code_sha256"][:16]}
    led = root / LEDGER
    text = led.read_text() if led.exists() else ""
    for ln in text.splitlines():
        if ln.strip() and json.loads(ln).get("sha256") == row["sha256"]:
            return json.loads(ln)
    if text and not text.endswith("\n"):
        raise SystemExit(f"{LEDGER} does not end in a newline")
    with led.open("a") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")
    return row


POSTHOC = "validation/accuracy/e191/posthoc.json"


def posthoc(dev: dict) -> dict:
    """Post hoc readings from the stored loss table (no run, no new data): decided after the development result, so
    they can inform a ruling but never stand as a registered rule."""
    loss = {float(r): v for r, v in dev["loss_table"].items()}
    c0 = dev["freeze3_loss"]
    two = ("mpls_2040_2019", "austin_home_2023")
    full = min(R_GRID, key=lambda r: (round(sum(loss[r][c] for c in two) / 2, 9), nearest_production(r)))
    folds = {}
    for held in two:
        other = [c for c in two if c != held]
        r = choose(loss, other)
        folds[held] = {"fit_on": other, "chosen": r, "held_out_wis_log": round(loss[r][held], 4), "freeze3_wis_log": c0[held]}
    loco = sum(f["held_out_wis_log"] for f in folds.values()) / 2
    curve = {f"{r:g}": round(sum(loss[r][c] for c in two) / 2, 4) for r in R_GRID}
    return {"experiment": "E-191", "label": "POST HOC: decided after the development gate returned STOP; not a registered rule, decides nothing",
            "from": DEV, "reading_1_without_portland": {
                "why_asked": "Portland's no-reform baseline alone runs above its actual (E-074: median 707 vs 315; D-286 frozen 702), so no uptake rate can bring it in; the question is what the two other cases say",
                "estimate": full, "identified_in_grid": identified(full), "folds": folds,
                "loco_mean_wis_log": round(loco, 4), "freeze3_mean_wis_log": round(sum(c0[c] for c in two) / 2, 4),
                "loss_curve_two_cases": curve,
                "caveat": "two cases: each fold is fitted on one case; Minneapolis's own fold is slightly worse than freeze-3"}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dev")
    d.add_argument("--workers", type=int, default=3)
    d.add_argument("--fresh", action="store_true")
    sub.add_parser("posthoc")
    p = sub.add_parser("prospective")
    p.add_argument("--arm", choices=("freeze3", "uptake"), required=True)
    a = ap.parse_args()
    if a.cmd == "dev":
        out = cmd_dev(a.workers, a.fresh)
        print(json.dumps({k: out[k] for k in ("estimate", "identified", "development_gate", "loco_mean_wis_log", "freeze3_mean_wis_log", "folds", "sensitivity")}, indent=1))
        return 0
    if a.cmd == "posthoc":
        out = posthoc(json.loads((ROOT / DEV).read_text()))
        (ROOT / POSTHOC).write_text(json.dumps(out, indent=1) + "\n")
        print(json.dumps(out, indent=1))
        return 0
    rel = prospective_path(a.arm)
    if (ROOT / rel).exists():
        raise SystemExit(f"e191 prospective: {rel} exists; a frozen forecast is never rebuilt in place")
    rate = None
    if a.arm == "uptake":
        dev = json.loads((ROOT / DEV).read_text())
        rate = dev["estimate"]
    doc = build_prospective(a.arm, rate)
    (ROOT / rel).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    row = append_ledger(rel, prospective_run_id(a.arm))
    print(f"wrote {rel}; ledger row {row['run_id']} {row['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
