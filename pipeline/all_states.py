"""All-states health check (docs/TUNING-PROGRAM.md §2): every scenario × every state runs, no impossible values.

What:   Runs `node cli/run.ts --state <fips> --live --sensitivity skip` for the 50 states and DC (4 at a time) and
        checks each output: the run finishes; every number is finite; no five-year total or range end is negative;
        p10 ≤ p50 ≤ p90 for every range; the napkin check passes. Live draws (1,000) — a health check, not the
        published ranges.
Output: validation/all_states_health.json (one line per state: ok / problems, seconds).
        No-inspection states (D-157, validation/no_inspection.json): pass/fail only; their problems (which can quote
        values) are replaced by one masked line, in the file and on the terminal.
Usage:  uv run python -m pipeline.all_states   (`make all-states`)
"""

from __future__ import annotations

import json
import math
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline.no_inspection import mask_problems

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/all_states"
STATES = ["01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21", "22", "23",
          "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40", "41", "42", "44",
          "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56"]


def problems(run: dict) -> list[str]:
    out: list[str] = []

    def walk(x, path: str) -> None:
        if isinstance(x, float) and not math.isfinite(x):
            out.append(f"non-finite {path}")
        elif isinstance(x, dict):
            if {"p10", "p50", "p90"} <= set(x) and all(isinstance(x[k], (int, float)) for k in ("p10", "p50", "p90")):
                if not x["p10"] <= x["p50"] <= x["p90"] + 1e-9:
                    out.append(f"range out of order {path}")
            for k, v in x.items():
                walk(v, f"{path}/{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")

    walk(run, "")
    tot = [("baseline", run["baseline"]["five_year_total"])] + [(s["scenario"], s["increment_vs_baseline"]["five_year_total"]) for s in run["scenarios"]]
    out += [f"negative {n} p10 {r['p10']}" for n, r in tot if r["p10"] < 0]
    if not run["napkin_check"]["ok"]:
        out.append(f"napkin check failed (ratio {run['napkin_check'].get('ratio_to_recent_pace')})")
    return out[:10]


def public(st: str, r: dict) -> dict:
    """The row as stored and printed: masked states keep ok and seconds; their problems become pass/fail (D-157)."""
    return {**r, "problems": mask_problems(st, r["problems"])}


def one(st: str) -> tuple[str, dict]:
    t0 = time.monotonic()
    p = subprocess.run(["node", "cli/run.ts", "--state", st, "--live", "--sensitivity", "skip", "--out-dir", str(OUT)],
                       cwd=ROOT, capture_output=True, text=True)
    secs = round(time.monotonic() - t0, 1)
    if p.returncode != 0:
        return st, {"ok": False, "seconds": secs, "problems": [f"run failed: {(p.stderr or p.stdout).strip().splitlines()[-1][:200]}"]}
    pr = problems(json.loads((OUT / f"run_{st}.json").read_text()))
    return st, {"ok": not pr, "seconds": secs, "problems": pr}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        res = {st: public(st, r) for st, r in pool.map(one, STATES)}
    ok = sum(r["ok"] for r in res.values())
    (ROOT / "validation/all_states_health.json").write_text(json.dumps({"passed": ok, "total": len(STATES), "states": res}, indent=1) + "\n")
    print(f"{ok}/{len(STATES)} states healthy")
    for st, r in res.items():
        if not r["ok"]:
            print(st, r["problems"][:3])
    return 0 if ok == len(STATES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
