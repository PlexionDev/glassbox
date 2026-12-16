"""District parts for the public budgets of every state (f7 fiscal lane; D-402 for Pennsylvania, D-545 for the rest).

What:   For each state given, reruns the state's published current-law run with GLASSBOX_DISTRICT_PART_DRAWS set (a
        read-only dump: each district's five-year homes from each county part, per draw, every scenario; cli/run.ts),
        into outputs/fiscal_district_parts/official_current/. The rerun's run file must equal the published full run
        byte for byte: its SHA-256 must be the extract's _extract.full_run_sha256 (docs/generated/runs/<abbr>.json).
        If it is not, the dump is deleted and the state is reported, so no district figure is made from a run that is
        not the published one. A state whose published run splits nothing into districts gets no dump (reported).
        The verified run file is also kept as outputs/hero_baselines/run_<fips>.json (or the brief-run path for New
        Hampshire), the full run pipeline/fiscal_inputs.py reads.
        Pennsylvania's parts come from the four official lever runs (make freeze-regenerate, D-402), not from here.
Why:    Legislators read budgets by House and Senate district in every covered state, not only Pennsylvania.
Run:    uv run --frozen python -m pipeline.fiscal_parts --states KS,IN,OK,NH   (one run at a time; Montana refused)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from pipeline.fiscal import EXTRACTS, ROOT, USPS
from pipeline.fiscal_inputs import RUN_FILES

PARTS = ROOT / "outputs" / "fiscal_district_parts" / "official_current"
FIPS = {v.upper(): k for k, v in USPS.items()}
SEALED = {"30", "MT"}


def remake_command(fips: str, extract: dict) -> list[str]:
    """The command that made the published full run, from the extract's remake line (hero baselines: --sensitivity skip;
    the brief runs, New Hampshire: the plain production run, pipeline/brief_runs.py)."""
    remake = extract["_extract"].get("remake", "")
    if remake.startswith("node cli/run.ts"):
        words = shlex.split(remake.split(" (")[0])
    elif remake == "make briefs-runs":
        words = ["node", "cli/run.ts", "--state", fips]
    else:
        raise ValueError(f"state {fips}: no rerun known for remake line {remake!r}")
    if words[words.index("--state") + 1] != fips:
        raise ValueError(f"state {fips}: remake line is for another state ({remake!r})")
    return words


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def one(fips: str, data_dir: str | None) -> tuple[str, str]:
    if fips in SEALED:
        raise SystemExit("Montana is sealed: no run, no parts")
    usps = USPS[fips]
    ext = json.loads((ROOT / EXTRACTS / f"{usps}.json").read_text())
    cmd = remake_command(fips, ext) + (["--data-dir", data_dir] if data_dir else []) + ["--out-dir", str(PARTS.relative_to(ROOT))]
    PARTS.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "GLASSBOX_DISTRICT_PART_DRAWS": str(PARTS.relative_to(ROOT)), "GLASSBOX_LIVE_CACHE": "off"}
    res = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)
    run_p, idx_p, dat_p = PARTS / f"run_{fips}.json", PARTS / f"district_parts_{fips}.json", PARTS / f"district_parts_{fips}.f32"
    if res.returncode != 0:
        return "failed", f"run failed: {' '.join(cmd)}: {res.stderr[-600:]}"
    got, want = sha256(run_p), ext["_extract"]["full_run_sha256"]
    if got != want:
        for p in (idx_p, dat_p):
            p.unlink(missing_ok=True)
        return "not_published", f"rerun SHA-256 {got} is not the published {want}; dump deleted"
    key, rel = RUN_FILES.get(fips, (usps, f"hero_baselines/run_{fips}.json"))
    full = ROOT / "outputs" / rel
    if not full.is_file() or sha256(full) != want:
        full.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(run_p, full)
    if not idx_p.is_file() or not json.loads(idx_p.read_text())["parts"]:
        for p in (idx_p, dat_p):
            p.unlink(missing_ok=True)
        return "no_districts", "the published run splits no homes into districts"
    idx = json.loads(idx_p.read_text())
    return "ok", f"run {idx['run_id']}, {len(idx['parts'])} parts, {idx['draws']} draws, SHA-256 equals the published full run"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--states", required=True, help="comma-separated postal codes (PA comes from the official lever runs)")
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--force", action="store_true", help="rerun even where a verified dump is already there")
    a = ap.parse_args()
    bad = 0
    for st in [s.strip().upper() for s in a.states.split(",") if s.strip()]:
        if st in SEALED:
            print(f"{st}: sealed, skipped")
            continue
        if st == "DC":  # coordinator: no state legislature, so no district parts (the run's council-ward split is not used)
            print("DC: no legislature, no district parts; skipped")
            continue
        if st == "PA":
            print("PA: parts come from the official lever runs (make freeze-regenerate), skipped")
            continue
        fips = FIPS[st]
        idx_p = PARTS / f"district_parts_{fips}.json"
        run_p = PARTS / f"run_{fips}.json"
        if not a.force and idx_p.is_file() and run_p.is_file():
            ext = json.loads((ROOT / EXTRACTS / f"{USPS[fips]}.json").read_text())
            if sha256(run_p) == ext["_extract"]["full_run_sha256"]:
                print(f"{st}: verified dump already there")
                continue
        status, msg = one(fips, a.data_dir)
        print(f"{st}: {status}: {msg}", flush=True)
        bad += status in ("failed", "not_published")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
