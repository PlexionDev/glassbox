"""E-166 (D-224): run set and report for the lognormal sigma (K1 follow-up).

What:   `run <label>` runs Pennsylvania and New Hampshire with the current assumptions (label before / after) for the
        default scenarios, the PA bills (HB 2186, SB 1346, HB 2185) and the levers whose pencil test uses sigma
        (commercial land, lot-size cap, approval clock, single stair, manufactured housing; NH SB 282 single stair),
        into outputs/k1/<label>/<key>/. `report` writes validation/experiments/e166/headlines.json: every scenario's
        five-year central value and 80% range, before and after, and the change.
Usage:  uv run --frozen python -m pipeline.k1_e166 run before   (before the assumption change)
        uv run --frozen python -m pipeline.k1_e166 run after    (after it)
        uv run --frozen python -m pipeline.k1_e166 report
"""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/k1"
DEST = ROOT / "validation/experiments/e166/headlines.json"
RUNS = {
    "pa": ["--state", "42"],
    "nh": ["--state", "33"],
    "pa_hb2186": ["--state", "42", "--adu-headline", "all_types"],
    "pa_sb1346": ["--state", "42", "--exclude-places", "4260000:42101,4261000:42003", "--approval-clock", "pa_sb1346", "--adu-headline", "all_types"],
    "pa_hb2185": ["--state", "42", "--set", "middle_max_units=4", "--middle-parking", "market"],
    "pa_levers": ["--state", "42", "--commercial-by-right", "tx", "--lot-size-cap", "tx_sb15", "--single-stair", "mt_sb213", "--manufactured", "road301"],
    "pa_clock": ["--state", "42", "--approval-clock", "wy_hb2"],
    "nh_sb282": ["--state", "33", "--single-stair", "nh_sb282"],
}


def run(label: str) -> None:
    def one(key: str) -> None:
        d = OUT / label / key
        d.mkdir(parents=True, exist_ok=True)
        cmd = ["node", "cli/run.ts", *RUNS[key], "--sensitivity", "skip", "--out-dir", str(d.relative_to(ROOT))]
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(f"{key}: run failed\n{p.stderr[-2000:]}")
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, RUNS))


def retro(label: str) -> None:
    """The six tuning retrocasts as of their dates (their overlays set sigma themselves)."""
    from pipeline import e121_price_cost as E
    from pipeline.retrocast import extract, interval_score, load_case, run_command

    def one(case_id: str) -> dict:
        case = load_case(case_id)
        rd = OUT / label / "retro" / case_id
        rd.mkdir(parents=True, exist_ok=True)
        cmd = run_command(case, ROOT / f"data/asof/{case_id}", rd, ROOT / f"validation/retrocasts/{case_id}")
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if p.returncode not in (0, 2):
            raise SystemExit(f"{case_id}: run failed\n{(p.stderr or p.stdout)[-2000:]}")
        q = extract(json.loads((rd / f"run_{case['state']}.json").read_text()), case["forecast"])
        y = E.actual(case_id)
        return {"case": case_id, "q": q, "is_over_actual": round(interval_score(q, y) / y, 4), "inside_80": q["p10"] <= y <= q["p90"]}
    with ThreadPoolExecutor(3) as ex:
        res = list(ex.map(one, E.CASES))
    (OUT / label / "retro.json").write_text(json.dumps(res, indent=1))


def blocks(run: dict) -> dict[str, dict]:
    out = {"baseline": run["baseline"]["five_year_total"]}
    for s in run.get("scenarios", []):
        t = s.get("increment_vs_baseline", {}).get("five_year_total")
        if t:
            out[s["scenario"]] = t
    for k, v in run.items():
        if k.endswith("_scenario") and isinstance(v, dict) and v.get("increment_vs_baseline", {}).get("five_year_total"):
            out[k] = v["increment_vs_baseline"]["five_year_total"]
    return out


def report() -> None:
    rows = []
    for key, args in RUNS.items():
        st = args[args.index("--state") + 1]
        b = blocks(json.loads((OUT / "before" / key / f"run_{st}.json").read_text()))
        a = blocks(json.loads((OUT / "after" / key / f"run_{st}.json").read_text()))
        for name in sorted(set(b) | set(a)):
            own = {"pa_hb2185": "missing_middle_benchmark"}.get(key)  # HB 2185 runs as the missing-middle block with its own settings
            if key not in ("pa", "nh") and name != own and name in ("baseline", "adu_benchmark", "missing_middle_benchmark", "parking_benchmark",
                                                                   "tod_benchmark", "fee_benchmark", "fee_companion_documented_fees"):
                continue  # each default scenario is reported once, from the default run
            x, y = b.get(name), a.get(name)
            r = lambda q: {k: round(q[k]) for k in ("p10", "p50", "p90")} if q else None
            rows.append({"run": key, "state": st, "scenario": name, "before": r(x), "after": r(y),
                         "p50_change_pct": round(100 * (y["p50"] / x["p50"] - 1), 1) if x and y and x["p50"] else None})
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps({"experiment": "E-166", "decision": "D-224",
                                "description": "Five-year totals (baseline) and increments over current law (scenarios), central value and 80% range, before (sigma triangular 0.29 / 0.57 / 2.0) and after (lognormal, median 0.57, log-sd 0.55); runs with --sensitivity skip, default draws.",
                                "rows": rows}, indent=1) + "\n")
    for r in rows:
        print(r["run"], r["scenario"], r["before"], "->", r["after"], r["p50_change_pct"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"]:
        run(sys.argv[2])
    elif sys.argv[1:2] == ["retro"]:
        retro(sys.argv[2])
    elif sys.argv[1:2] == ["report"]:
        report()
    else:
        raise SystemExit(__doc__)
