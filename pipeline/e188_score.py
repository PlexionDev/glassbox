"""E-188 scoring (docs/FREEZE-4-REGISTRATION.md section 6; D-326): the one confirmation run, and the development runs.

What:   confirmation (`make e188-score`): REFUSES unless validation/accuracy/e188_scoring_unlock.json is valid
        (pipeline/e188_unlock.py) and validation/accuracy/e188_result.json does not exist yet (scored once). Then, once:
          1. checks the copied E-137 raw files against validation/accuracy/e188_inputs.json (SHA-256);
          2. pipeline/e188_pools.py build --mode confirmation (both windows);
          3. per window, the freeze-3 calibration rows at origins 1994 .. 2004 - h (cli/baseline-backtest.ts
             --e188-fit-window --rows yes), then the scored run at origins 1995-2004 with the rolling pool and --e188;
          4. pipeline/e188_gate.py on both windows -> validation/accuracy/e188_result.json (verdict, every check, the
             readings beside, ablations, unseen subset, humming criteria 1-4), with every command and file SHA-256.
        The calibration rows and back-test summaries go to validation/accuracy/e188/; the gate rows (over the 5 MB limit,
        RULES-GATE R4) to outputs/e188/confirmation/ (git-ignored), named by SHA-256 in the result, as data/eval is.
        development (`make e188-development`): the same chain on origins 2005-2020 (years 2 to 6: 2005-2019), already
        seen; county pools, fits and freeze-3 pools from origins 2005 on (the D-324 calibration rows,
        validation/scoring_v4/cal_*), no origin in 1995-2004 computed; -> validation/accuracy/e188_development.json,
        labelled development (seen). It shows the code works; it never sets a value or the verdict.
        Amendment 2 (DRAFT, D-327 pending): --development --amend2 NAME runs the same development chain for one point-rule
        alternative (pipeline/e188_pools.py ALTS) into outputs/e188/development_amend2/NAME/ and writes
        validation/accuracy/e188_amendment_2/development_NAME.json, never e188_development.json. Development only.
Usage:  uv run --frozen python -m pipeline.e188_score            (confirmation; refused until the scoring commit)
        uv run --frozen python -m pipeline.e188_score --development [--amend2 NAME]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from pipeline import e188_gate
from pipeline.e188_unlock import CONFIRMATION, unlock_problem

ROOT = Path(__file__).resolve().parent.parent
EP = "data/asof/ca_adu_2017/permits_county_annual.parquet"
RESULT = "validation/accuracy/e188_result.json"
DEV_RESULT = "validation/accuracy/e188_development.json"
WIN = {"h1_5": {"bridge": 0, "h": 5, "gate": "y1_5"}, "h2_6": {"bridge": 1, "h": 6, "gate": "y2_6"}}
BT = ["node", "cli/baseline-backtest.ts", "--early-permits", EP, "--exclude-sealed"]
MAX_COMMIT_BYTES = 5_000_000  # RULES-GATE R4


def sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def run(cmd: list[str], log: list[dict]) -> None:
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    log.append({"command": " ".join(cmd), "returncode": p.returncode})
    if p.returncode:
        raise SystemExit(f"{' '.join(cmd)}\nfailed:\n{p.stderr[-3000:]}")


def plan(mode: str, alt: str = "registered") -> dict:
    """Every command of a mode, in order, and the files they write (alt: an amendment 2 alternative, development only)."""
    py = ["uv", "run", "--frozen", "python", "-m"]
    if alt != "registered" and mode != "development":
        raise SystemExit("--amend2: development only (the confirmation set is scored once, under the rule in force at the scoring commit)")
    out: dict = {"pools": [*py, "pipeline.e188_pools", "build", "--mode", mode, *(["--alt", alt] if alt != "registered" else [])], "windows": {}}
    for w, spec in WIN.items():
        br = ["--bridge-years", str(spec["bridge"])] if spec["bridge"] else []
        odir = f"outputs/e188/{mode}" if alt == "registered" else f"outputs/e188/{mode}_amend2/{alt}"
        pools = f"{odir}/pools_{w}.json.gz"
        if mode == "confirmation":
            d = "validation/accuracy/e188"
            cal_os = list(range(1994, max(CONFIRMATION) - spec["h"] + 1))
            cal = f"{d}/cal_{w}.json"
            scored = list(CONFIRMATION)
            cmds = [[*BT, "--origins", ",".join(map(str, cal_os)), *br, "--e188-fit-window", "--rows", "yes", "--out", cal]]
            calib = [cal]
            rows = f"outputs/e188/confirmation/rows_{w}.jsonl.gz"  # over the 5 MB limit (R4): git-ignored, SHA-256 in the result, as data/eval
            main = f"{d}/backtest_{w}.json"
        else:
            d = odir
            scored = list(range(2005, 2021 if w == "h1_5" else 2020))
            calib = [f"validation/scoring_v4/cal_{w}_a.json", f"validation/scoring_v4/cal_{w}_b.json"]
            cmds = []
            rows = f"{d}/rows_{w}.jsonl.gz"
            main = f"{d}/backtest_{w}.json"
        cmds.append([*BT, "--origins", ",".join(map(str, scored)), *br, "--calibrate-from", ",".join(calib), "--loo-rolling", "--rows", "no",
                     "--out", main, "--e188", pools, "--e188-rows", rows])
        out["windows"][w] = {"commands": cmds, "calibration": calib, "rows": rows, "main": main, "pools": pools, "scored_origins": scored}
    return out


def pools_summary(path: Path) -> dict:
    """Per origin: beta and its fit rows for each variant, the share of rows with |k g| above log 2 (registration C4),
    the C2 fallbacks below the 200-row floor and the pool sizes (no outcome value)."""
    import gzip
    d = json.loads(gzip.decompress(path.read_bytes()))
    out = {"k": d["k"], "pool_first_origin": d["pool_first_origin"], "fit_first_origin": d["fit_first_origin"], "excluded_origins": d["excluded_origins"], "by_origin": {}}
    for o, e in d["origins"].items():
        p = e.get("pools")
        out["by_origin"][o] = {"rows": len(e["rows"]), "beta": {v: {"value": b["value"], "fit_rows": b["fit_rows"]} for v, b in e["beta"].items()},
                               "kg_over_log2_share": e["kg_over_log2_share"],
                               **({"pool_origins": [p["pool_origins"][0], p["pool_origins"][-1]], "county_pool_rows": {k: n for k, n in p["county"]["champion"]["n"].items()},
                                   "fallbacks_below_200": p["county"]["champion"]["fallbacks"], "state_pool_rows": p["state_rows"],
                                   "state_pool_origins": [p["state_pool_origins"][0], p["state_pool_origins"][-1]]} if p else {"pools": "none (no origin-safe pool yet): point forecasts only"})}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--development", action="store_true", help="origins 2005-2020, already seen (development reading)")
    ap.add_argument("--gate-only", action="store_true", help="development only: re-evaluate the existing development rows (no back-test run)")
    ap.add_argument("--amend2", default="registered", help="development only: amendment 2 point-rule alternative (pipeline/e188_pools.py ALTS)")
    a = ap.parse_args()
    if a.gate_only and not a.development:
        raise SystemExit("--gate-only is for --development only (the confirmation set is scored once)")
    mode = "development" if a.development else "confirmation"
    if mode == "confirmation":
        why = unlock_problem(ROOT)
        if why:
            raise SystemExit(f"e188-score: refused: the confirmation set (origins 1995-2004) is scored only at the scoring commit ({why}); "
                             "docs/FREEZE-4-REGISTRATION.md section 6")
        if (ROOT / RESULT).exists():
            raise SystemExit(f"e188-score: refused: {RESULT} exists; the confirmation set is scored once")
        (ROOT / "validation/accuracy/e188").mkdir(parents=True, exist_ok=True)
    p = plan(mode, a.amend2)
    log: list[dict] = []
    started = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    if not a.gate_only:
        run(p["pools"], log)  # checks the E-137 raw files' SHA-256 before use
        for w in WIN:
            for cmd in p["windows"][w]["commands"]:
                run(cmd, log)
    files = {e188_gate_w: ROOT / p["windows"][w]["rows"] for w, e188_gate_w in ((w, WIN[w]["gate"]) for w in WIN)}
    res = e188_gate.evaluate(files, mode=mode)
    res["pools"] = {w: pools_summary(ROOT / p["windows"][w]["pools"]) for w in WIN}
    res["run"] = {"started_utc": started, "gate_only": a.gate_only, "commands": log, "plan": {"pools": " ".join(p["pools"]), **{w: {**{k: v for k, v in s.items() if k != "commands"}, "commands": [" ".join(c) for c in s["commands"]]} for w, s in p["windows"].items()}},
                  "files": {f: sha(f) for w in WIN for f in [*p["windows"][w]["calibration"], p["windows"][w]["rows"], p["windows"][w]["main"], p["windows"][w]["pools"]]},
                  "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()}
    if mode == "confirmation":
        big = [f for f in res["run"]["files"] if f.startswith("validation/") and (ROOT / f).stat().st_size > MAX_COMMIT_BYTES]
        res["run"]["over_5mb_not_for_commit"] = big
    out = RESULT if mode == "confirmation" else DEV_RESULT if a.amend2 == "registered" else f"validation/accuracy/e188_amendment_2/development_{a.amend2}.json"
    if a.amend2 != "registered":
        res["amendment_2"] = {"status": "DRAFT, D-327 (pending)", "alternative": a.amend2, "label": "development (seen); an alternative examined after the development readings"}
        (ROOT / out).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / out).write_text(json.dumps(e188_gate.clean(res), indent=1) + "\n")
    print(f"wrote {out}: {res.get('verdict', res.get('development_reading'))}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
