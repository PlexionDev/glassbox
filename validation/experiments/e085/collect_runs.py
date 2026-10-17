"""E-085 and E-084: run every permit-clock variant for PA and NH and collect the five-year results.

Each configuration runs `node cli/run.ts` (live data, default draws and seed) with one variant as the main variant, so
its plausibility checks are reported:
  42_<variant>        --state 42 --approval-clock <variant>     (wy_hb2, az_sb1353, ks_sb418, ga_sb447)
  42_pa_sb1346_excl   --state 42 --exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346
                      (a PA run of pa_sb1346 without SB 1346's exclusions is refused, E-083)
  33_<variant>        --state 33 --approval-clock <variant>     (all five; pa_sb1346 a what-if applied statewide)
Extra `--set id=value` pins can be passed through (--set, repeatable).

Run: uv run --frozen python validation/experiments/e085/collect_runs.py --label <label> --out <file.json>
     [--only 42_ks_sb418,33_ks_sb418] [--set id=value ...] [--jobs 3]
Writes {label, commit, set, runs: {key: {...}}}. Run outputs go to a temporary directory, never to data/.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PA_EXCL = "4260000:42101,4261000:42003"
NEW_HOME = ["wy_hb2", "az_sb1353", "ks_sb418", "ga_sb447"]
CONFIGS = {
    **{f"42_{v}": ["--state", "42", "--approval-clock", v] for v in NEW_HOME},
    "42_pa_sb1346_excl": ["--state", "42", "--exclude-places", PA_EXCL, "--approval-clock", "pa_sb1346"],
    **{f"33_{v}": ["--state", "33", "--approval-clock", v] for v in NEW_HOME + ["pa_sb1346"]},
}


def p50(r):
    return r["p50"] if isinstance(r, dict) else None


def run_one(key, sets, tmp):
    out = Path(tmp) / key
    out.mkdir(parents=True, exist_ok=True)
    args = ["node", "cli/run.ts", *CONFIGS[key], "--out-dir", str(out)]
    for s in sets:
        args += ["--set", s]
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{key}: {proc.stderr[-2000:]}")
    state = CONFIGS[key][1]
    d = json.loads((out / f"run_{state}.json").read_text())
    a = d["approval_clock_scenario"]
    e = a["effect"]
    rec = {
        "five_year_total": a["increment_vs_baseline"]["five_year_total"],
        "months_saved_p50": p50(e["months_saved"]),
        "expected_months_beyond_clock_p50": p50(e["expected_months_beyond_clock"]),
        "premium_cut_pp_p50": p50(e["premium_cut_pp"]),
        "checks": a["plausibility_checks_by_draw"],
        "baseline_p50": d["baseline"]["five_year_total"]["p50"],
        "other_variants": {o["variant"]: o["five_year_total"] for o in a["other_variants"]},
        "reproduce": d["reproduce"],
    }
    for k in ("adu_benchmark_five_year", "adu_covered_five_year", "adu_increment_split", "clauses"):
        if k in a:
            rec[k] = a[k]
    return key, rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    keys = [k for k in CONFIGS if not a.only or k in a.only.split(",")]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(a.jobs) as ex:
        runs = dict(ex.map(lambda k: run_one(k, a.set, tmp), keys))
    res = {"label": a.label, "commit": commit + ("+uncommitted" if dirty else ""), "set": a.set, "runs": {k: runs[k] for k in keys}}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    for k in keys:
        r = runs[k]["five_year_total"]
        print(f"{k}: {r['p50']} ({r['p10']}-{r['p90']}) checks {all(runs[k]['checks'].values())}", file=sys.stderr)


if __name__ == "__main__":
    main()
