"""Judge sweep (D-236): every state × every benchmark scenario, bill and lever; flag blank, not-estimated, limited and
implausible outputs. Diagnosis only: nothing here changes the model, its assumptions or goldens.

What:   `run`   drives the documented CLI (`node cli/run.ts --state <fips> --live --sensitivity skip ...`) for the 50
                states and DC: per state, up to six runs that between them carry every variant of the six P1 lever flags
                at full depth (run c0 also carries the five benchmarks, the fee companion and the all-types ADU headline),
                plus the four encoded Pennsylvania bills from their overlay commands (bills/definitions/*.json). Runs go
                to outputs/sweep/runs/<key>/run_<fips>.json (git-ignored); outputs/sweep/manifest.json records each
                run's command, exit status and seconds, and the wall time.
        `judge` reads those runs and the rules fixed before any result was read (validation/sweep/judge_rules.json,
                committed first) and writes validation/sweep/judge_sweep.json and docs/JUDGE-SWEEP.md (every number in
                the Markdown is an R14 anchor into the JSON).
Why:    Paul (2026-10-20): "run a 'judge sweep' ... list every output that is blank, 'not estimated,' 'limited,' or
        implausible".
Inputs: outputs/sweep/runs/**; data/processed/permits_county_annual.parquet (2000-2025) and the 1990-1999 rows of
        data/asof/ca_adu_2017/permits_county_annual.parquet (Census BPS by structure size; sealed county-years dropped,
        pipeline/sealed.py); levers/*.yaml (evidence grades, status); bills/definitions/*.json.
No-inspection states (D-157): their runs are made and checked, but only pass/fail per check is stored or printed; no
        value, ratio or reason text from their runs leaves this module. Cross-state rules list only unmasked values.
Usage:  uv run python tools/judge_sweep.py run [--jobs 3] [--only 42,33]
        uv run python tools/judge_sweep.py judge
"""

from __future__ import annotations

import argparse
import json
import math
import shlex
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.no_inspection import is_masked  # noqa: E402

RUNS = ROOT / "outputs/sweep/runs"
MANIFEST = ROOT / "outputs/sweep/manifest.json"
RULES = ROOT / "validation/sweep/judge_rules.json"
OUT_JSON = ROOT / "validation/sweep/judge_sweep.json"
OUT_MD = ROOT / "docs/JUDGE-SWEEP.md"

STATES = ["01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21", "22", "23",
          "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41", "42", "44",
          "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56"]
ABBR = {"01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "11": "DC", "12": "FL",
        "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME",
        "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
        "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
        "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI",
        "56": "WY"}

# The six P1 lever flags of cli/run.ts and their variants (model/src: COMMERCIAL_VARIANTS, LOT_SIZE_CAP_VARIANTS,
# APPROVAL_CLOCK_VARIANTS, SINGLE_STAIR_VARIANTS, MANUFACTURED_VARIANTS, OFFICE_CONVERSION_VARIANTS); first = primary.
LEVERS = {
    "commercial_by_right_scenario": ("--commercial-by-right", ["tx", "fl", "sb6"]),
    "lot_size_cap_scenario": ("--lot-size-cap", ["tx_sb15", "me_ld1829", "ks_sb418", "id_s1352"]),
    "approval_clock_scenario": ("--approval-clock", ["wy_hb2", "az_sb1353", "ks_sb418", "ga_sb447", "pa_sb1346"]),
    "single_stair_scenario": ("--single-stair", ["mt_sb213", "nh_sb282", "co_hb1273", "tn_sb2834", "tx_sb2835", "id_h706"]),
    "manufactured_housing_scenario": ("--manufactured", ["road301", "va_hb655", "id_h800", "ut_sb168"]),
    "office_conversion_scenario": ("--office-conversion", ["market", "cap_pdcp", "budget_pdcp", "full_gap"]),
}
CYCLES = max(len(v) for _, v in LEVERS.values())
BILLS = ["hb2155", "hb2185", "hb2186", "sb1346"]


def lever_variants(block: str, st: str) -> list[str]:
    flag, variants = LEVERS[block]
    if block == "approval_clock_scenario" and st == "42":
        return [v for v in variants if v != "pa_sb1346"]  # Pennsylvania's SB 1346 clause runs inside the sb1346 bill run
    if block == "office_conversion_scenario" and st != "42":
        return ["cap_pdcp"]  # Pennsylvania only; elsewhere one run to record the "not estimated" block
    return variants


def run_specs(states: list[str]) -> list[dict]:
    specs = []
    for st in states:
        for i in range(CYCLES):
            flags: list[str] = []
            for block, (flag, _) in LEVERS.items():
                vs = lever_variants(block, st)
                if i < len(vs):
                    flags += [flag, vs[i]]
            if i == 0:
                flags += ["--adu-headline", "all_types"]
            if flags:
                specs.append({"key": f"{st}_c{i}", "state": st, "flags": flags, "kind": "cycle", "cycle": i})
    if "42" in states:
        for b in BILLS:
            words = shlex.split(json.loads((ROOT / f"bills/definitions/{b}.json").read_text())["overlay"]["command"])
            args = words[2:]
            st = args[args.index("--state") + 1]
            flags = [a for j, a in enumerate(args) if not (a == "--state" or (j > 0 and args[j - 1] == "--state"))]
            specs.append({"key": f"bill_{b}", "state": st, "flags": flags, "kind": "bill", "bill": b})
    return specs


def run_one(spec: dict) -> dict:
    out = RUNS / spec["key"]
    out.mkdir(parents=True, exist_ok=True)
    cmd = ["node", "cli/run.ts", "--state", spec["state"], "--live", "--sensitivity", "skip", *spec["flags"],
           "--out-dir", str(out.relative_to(ROOT))]
    t0 = time.monotonic()
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    row = {**spec, "command": " ".join(cmd), "ok": p.returncode == 0, "seconds": round(time.monotonic() - t0, 1)}
    if p.returncode != 0:
        # A masked state's error text could quote a value: keep only that it failed.
        row["error"] = "run failed (masked state: no text kept)" if is_masked(spec["state"]) else \
            ((p.stderr or p.stdout).strip().splitlines() or ["no output"])[-1][:300]
    return row


def cmd_run(args) -> int:
    states = args.only.split(",") if args.only else STATES
    specs = run_specs(states)
    t0 = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(run_one, specs))
    wall = round(time.monotonic() - t0, 1)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps({"jobs": args.jobs, "wall_seconds": wall, "runs": len(rows),
                                    "failed": sum(not r["ok"] for r in rows), "rows": rows}, indent=1) + "\n")
    print(f"{len(rows)} runs, {sum(not r['ok'] for r in rows)} failed, wall {wall} s -> {MANIFEST.relative_to(ROOT)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--jobs", type=int, default=3)
    r.add_argument("--only")
    sub.add_parser("judge")
    args = ap.parse_args()
    if args.cmd == "run":
        return cmd_run(args)
    return cmd_judge(args)


if __name__ == "__main__":
    sys.exit(main())
