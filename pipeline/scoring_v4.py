"""D-324 (scoring v4): the origin-safe rolling-origin back-test over origins 2005-2020, on both horizons.

What:   Runs the production baseline back-test (cli/baseline-backtest.ts, production settings, sealed county-years dropped
        at load, D-087; county successors mapped as in production and every drop recorded, D-324) in two steps per horizon:
          1. calibration inputs: every origin 2005-2020 whose outcome window is complete, per-county rows, written as two
             files per horizon (each under the 5 MB limit, RULES-GATE R4):
               years 1-5 (as scored before D-324)  origins 2005-2012 and 2013-2020;
               years 2-6 (the published horizon: production reports 2027-2031 from data through 2025, one bridge
                          year, cli/run.ts D-019)  origins 2005-2012 and 2013-2019 (--bridge-years 1; 2020 would need 2026).
          2. the scored table: each origin's range widths come only from rows whose outcome windows ended by that origin
             (--loo-rolling; o + 5 <= origin for years 1-5, o + 6 <= origin for years 2-6), so origins 2010-2020 (years
             1-5) and 2011-2019 (years 2-6) are scored; with the humming cells (state and per-origin clusters).
        Origins before 2005 are not run: 1995-2004 is the held-out confirmation set registered under E-188 (the
        back-test refuses them).
Why:    An internal accuracy review (2026-11-07): the gating rows rested on three origins (one independent period),
        the published horizon (years 2-6) was never scored, and the back-test dropped counties silently. Paul,
        2026-11-07 (D-323): "Do whatever you need to but I want that accuracy."
Inputs: data/processed (current tables), data/asof/ca_adu_2017/permits_county_annual.parquet (1990s county files),
        assumptions/baseline.yaml, validation/county_successors.json.
Output: validation/scoring_v4/cal_h{1_5,2_6}_{a,b}.json, benchmarks_h{1_5,2_6}.json, humming_rows_h{1_5,2_6}.json,
        manifest.json (commands and SHA-256). `make humming` reads them (D-324 section of criteria 1-3; reported).
        Reporting only: production widths (validation/baseline_range_errors.json) and every freeze-3 file are unchanged.
Usage:  uv run --frozen python -m pipeline.scoring_v4 [--step cal|score|all]   (`make scoring-v4`; about 10 minutes)
        The scored step records whether each calibration input is committed unchanged, so commit the calibration
        files (--step cal) before --step score.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = "validation/scoring_v4"
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
FIRST_ORIGIN = 2005  # 1995-2004: held-out confirmation set (E-188); never run here
BT = ["node", "cli/baseline-backtest.ts", "--early-permits", EP, "--exclude-sealed"]
HORIZONS = {
    "h1_5": {"bridge": 0, "label": "horizon years 1-5 (as scored before D-324)",
             "cal": {"a": list(range(2005, 2013)), "b": list(range(2013, 2021))}, "scored": list(range(2010, 2021))},
    "h2_6": {"bridge": 1, "label": "horizon years 2-6 (the published horizon)",
             "cal": {"a": list(range(2005, 2013)), "b": list(range(2013, 2020))}, "scored": list(range(2011, 2020))},
}


def cal_files(h: str) -> list[str]:
    return [f"{DIR}/cal_{h}_{k}.json" for k in HORIZONS[h]["cal"]]


def commands(h: str) -> list[list[str]]:
    spec = HORIZONS[h]
    br = ["--bridge-years", str(spec["bridge"])] if spec["bridge"] else []
    out = [[*BT, "--origins", ",".join(map(str, o)), *br, "--rows", "yes", "--out", f"{DIR}/cal_{h}_{k}.json"] for k, o in spec["cal"].items()]
    out.append([*BT, "--origins", ",".join(map(str, spec["scored"])), *br, "--calibrate-from", ",".join(cal_files(h)), "--loo-rolling",
                "--rows", "no", "--out", f"{DIR}/benchmarks_{h}.json", "--humming-rows", f"{DIR}/humming_rows_{h}.json"])
    return out


def sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", choices=["cal", "score", "all"], default="all")
    step = ap.parse_args().step
    for h in HORIZONS:
        assert min(min(o) for o in HORIZONS[h]["cal"].values()) >= FIRST_ORIGIN and min(HORIZONS[h]["scored"]) >= FIRST_ORIGIN
    (ROOT / DIR).mkdir(parents=True, exist_ok=True)
    man = {"decision": "D-324", "description": __doc__.split("\n\n")[0], "horizons": {}}
    for h, spec in HORIZONS.items():
        cmds = commands(h)
        for cmd in cmds[:-1] if step == "cal" else cmds[-1:] if step == "score" else cmds:
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
            if p.returncode:
                raise SystemExit(f"{' '.join(cmd)}\nfailed:\n{p.stderr[-3000:]}")
            print(f"{h}: wrote {cmd[cmd.index('--out') + 1]}")
        if step == "cal":
            continue
        files = [*cal_files(h), f"{DIR}/benchmarks_{h}.json", f"{DIR}/humming_rows_{h}.json"]
        for f in files:
            if (ROOT / f).stat().st_size > 5_000_000:
                raise SystemExit(f"{f}: over 5 MB (RULES-GATE R4); split the origins further")
        man["horizons"][h] = {"label": spec["label"], "bridge_years": spec["bridge"], "calibration_origins": [o for v in spec["cal"].values() for o in v],
                              "scored_origins": spec["scored"], "commands": [" ".join(c) for c in commands(h)], "files": {f: sha(f) for f in files}}
    if step == "cal":
        return 0
    (ROOT / DIR / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
