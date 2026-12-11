"""E-074's held production what-if, rerun unchanged at the current model code (D-431).

What:   E-074 (D-113) held a re-tuned missing-middle rate. Its production what-if (validation/experiments/e074/posthoc.json,
        PA_a1 and NH_a1) was made on an earlier model version by `node cli/run.ts --state 42|33 --sensitivity skip` with
        mm_portland_rate_per_1000 set to triangular 0.25 / 0.5 / 1 (value 0.5) in assumptions/scenarios.yaml, the file
        restored afterwards, and the run files left uncommitted. This makes the same two runs at this checkout's model code:
        the same flags, with the one change given by `--e191-mm-rate 0.5`, which replaces that parameter by exactly
        triangular 0.25 / 0.5 / 1 with value 0.5 and changes nothing else (cli/e191-candidate.ts), so the run's own reproduce
        command carries the change. Nothing is chosen here: the rate is E-074's, and no validation result is read.
        Writes, for each state, the run fields the documents read (validation/experiments/e074/rerun/run_<fips>.json, the
        same JSON Pointers as the full run, which is git-ignored and over the size limit) and the run record
        (validation/experiments/e074/rerun/record.json: each run's command, run ID, model code hash and the SHA-256 of
        the full run file), so the Rules Gate's number check (R14) anchors the shown figures to the run files.
        It then writes the two alternative-estimate lines of app/display_rules.json from these files (D-452).
Usage:  uv run --frozen python -m pipeline.e074_rerun [--reuse]   # --reuse: record the runs already in outputs/e074_rerun
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from pipeline.briefs import prune

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e074_rerun"
DIR = ROOT / "validation/experiments/e074/rerun"
RECORD = DIR / "record.json"
STATES = {"42": "PA_a1", "33": "NH_a1"}  # the posthoc keys these runs redo
RATE = {"type": "triangular", "min": 0.25, "mode": 0.5, "max": 1}
MM = 1  # scenarios/1 is the missing-middle benchmark in every state run
PTR = f"/scenarios/{MM}/increment_vs_baseline/five_year_total"
KEEP = {"/run_id", "/state_fips", "/reproduce", "/assumptions_versions", f"/scenarios/{MM}/scenario", PTR}


def model_hash() -> str:
    """The 16-hex model code hash cli/run.ts records: SHA-256 over model/src/*.ts in name order."""
    h = hashlib.sha256()
    for f in sorted((ROOT / "model/src").glob("*.ts"), key=lambda p: p.name):
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


def command(fips: str) -> list[str]:
    return ["node", "cli/run.ts", "--state", fips, "--sensitivity", "skip", "--e191-mm-rate", "0.5",
            "--out-dir", str((OUT / fips).relative_to(ROOT))]


def write_display_rules() -> None:
    """D-452: the app's alternative-estimate lines (app/display_rules.json) are written from the rerun files just recorded
    (briefs.mm_alternative_plain), never typed by hand; only those two strings change, the file's layout is kept."""
    from pipeline.briefs import DISPLAY_RULES, mm_alternative_plain
    path = ROOT / DISPLAY_RULES
    text = path.read_text()
    alt = json.loads(text)["confidence"]["validation"]["mechanisms"]["missing_middle"]["alternative_estimate"]
    for fips in STATES:
        new = mm_alternative_plain(json.loads((DIR / f"run_{fips}.json").read_text()), fips)
        old = json.dumps(alt[fips], ensure_ascii=False)
        if text.count(old) != 1:
            raise SystemExit(f"{DISPLAY_RULES}: the alternative estimate for {fips} is not written exactly once")
        text = text.replace(old, json.dumps(new, ensure_ascii=False))
    path.write_text(text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reuse", action="store_true", help="record the runs already in outputs/e074_rerun")
    args = ap.parse_args()
    code = model_hash()
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    DIR.mkdir(parents=True, exist_ok=True)
    runs, readings = [], {}
    for fips, key in STATES.items():
        full = OUT / fips / f"run_{fips}.json"
        if not args.reuse:
            p = subprocess.run(command(fips), cwd=ROOT, capture_output=True, text=True)
            if p.returncode != 0:
                raise SystemExit(f"run failed: {' '.join(command(fips))}\n{p.stderr[-2000:]}")
        raw = full.read_bytes()
        run = json.loads(raw)
        rep = run["reproduce"]
        if rep["model_code_sha256"] != code:
            raise SystemExit(f"{full}: model code {rep['model_code_sha256']} is not this checkout's {code}")
        if rep["settings"].get("mm_portland_rate_per_1000") != RATE:
            raise SystemExit(f"{full}: not E-074's rate (triangular 0.25 / 0.5 / 1)")
        if run["scenarios"][MM]["scenario"] != "missing_middle_benchmark":
            raise SystemExit(f"{full}: scenarios/{MM} is not the missing-middle benchmark")
        ext = prune(run, KEEP)
        ext["_extract"] = {"what": "fields of the full run that the documents read (pipeline/e074_rerun.py); same JSON Pointers as the full run",
                           "full_run_bytes": len(raw), "full_run_sha256": hashlib.sha256(raw).hexdigest(),
                           "remake": "uv run --frozen python -m pipeline.e074_rerun"}
        rel = f"validation/experiments/e074/rerun/run_{fips}.json"
        (ROOT / rel).write_text(json.dumps(ext, indent=1, ensure_ascii=False) + "\n")
        t = run["scenarios"][MM]["increment_vs_baseline"]["five_year_total"]
        readings[key] = {"run_file": rel, "pointer": PTR, "p10_p50_p90": [round(t[k]) for k in ("p10", "p50", "p90")]}
        runs.append({"state_fips": fips, "run_id": run["run_id"], "command": " ".join(command(fips)),
                     "reproduce": rep["command"], "model_code_sha256": rep["model_code_sha256"],
                     "full_run_bytes": len(raw), "full_run_sha256": hashlib.sha256(raw).hexdigest(), "extract": rel})
    earlier = json.loads((ROOT / "validation/experiments/e074/posthoc.json").read_text())["production_what_if_missing_middle_p10_p50_p90"]
    rec = {"what": "E-074's held production what-if (missing-middle rate triangular 0.25 / 0.5 / 1, everything else production; "
                   "--sensitivity skip) rerun unchanged at the current model code; the missing-middle benchmark's five-year added homes",
           "experiment": "E-074 (held, not adopted; D-113, D-228)", "decision": "D-431",
           "model_code_sha256": code, "commit": commit, "data_dir": "data/processed",
           "same_as_earlier_recipe": "the earlier what-if set the parameter by editing assumptions/scenarios.yaml; --e191-mm-rate 0.5 "
                                     "makes the same change (checked: the two forms give the same scenarios and baseline, all draws)",
           "runs": runs, "readings": readings,
           "earlier_model_version": {"source": "validation/experiments/e074/posthoc.json#/production_what_if_missing_middle_p10_p50_p90",
                                     **{k: earlier[k] for k in STATES.values()}},
           "shown_as": "the P50 to two significant figures (D-228), on the current model version"}
    RECORD.write_text(json.dumps(rec, indent=1) + "\n")
    write_display_rules()
    print(json.dumps(readings, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
