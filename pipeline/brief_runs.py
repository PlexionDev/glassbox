"""Brief runs (D-170): the model runs behind the generated briefs, and the lever sensitivity panel.

What:   Runs `node cli/run.ts` for every run the briefs cite (Pennsylvania and New Hampshire defaults, the three
        Pennsylvania bill overlays read from bills/definitions/*.json, and one Pennsylvania run with the six P1 lever
        flags), writing full run JSONs to outputs/briefs/runs/<key>/run_<fips>.json (not committed: about 8 MB each).
        Then the lever sensitivity panel: each P1 lever's parameters pinned one at a time at their 10th and 90th
        percentiles (others varying, 1,000 draws, the same method as the run's own tornado for the benchmark
        scenarios), written to outputs/briefs/runs/lever_pins_<fips>.json. The briefs' decisive-assumption panel for a
        lever reads it, because lever blocks carry no tornado of their own.
Why:    Every number in a brief comes from a committed run file (pipeline/briefs.py extracts the cited fields); this
        module is how those runs are made, so anyone can remake them.
Inputs: data/processed (via cli/run.ts), assumptions/levers/*.yaml (distributions for the pins),
        bills/definitions/<bill>.json (overlay.command).
Output: outputs/briefs/runs/** (full runs and the pin panel); nothing under data/ is written.
No-inspection states (D-157) are refused: no run is started for Washington, North Carolina, Michigan or Montana.
Usage:  uv run python -m pipeline.brief_runs [--only pa,nh] [--skip-pins] [--jobs 5]
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from pipeline.override_settings import refuse as refuse_override
from pipeline.no_inspection import is_masked

ROOT = Path(__file__).resolve().parent.parent
FULL_DIR = ROOT / "outputs/briefs/runs"
PIN_DRAWS = 1000

# Lever flags for the Pennsylvania lever run: one variant per P1 lever (each a what-if outside its own state, except the
# federal chassis rule). The pa_sb1346 clock runs inside the SB 1346 bill run (it needs that bill's exclusions).
LEVER_FLAGS = {
    # D-444: the Texas variants are withdrawn (their texts came from pages the access gate refuses); Florida's Live Local
    # and Kansas SB 418 stand in until the briefs are regenerated
    "commercial_by_right_scenario": ("--commercial-by-right", "fl", "assumptions/levers/commercial_by_right.yaml"),
    "lot_size_cap_scenario": ("--lot-size-cap", "ks_sb418", "assumptions/levers/lot_size_caps.yaml"),
    "approval_clock_scenario": ("--approval-clock", "wy_hb2", "assumptions/levers/approval_clocks.yaml"),
    "single_stair_scenario": ("--single-stair", "mt_sb213", "assumptions/levers/single_stair.yaml"),
    "manufactured_housing_scenario": ("--manufactured", "road301", "assumptions/levers/manufactured_housing.yaml"),
    "office_conversion_scenario": ("--office-conversion", "cap_pdcp", "assumptions/levers/office_conversion.yaml"),
}
# Where each lever's headline sits in its block, and which statistic the pins compare (office conversion's median is
# zero, so its pins compare the high end of the range).
LEVER_HEADLINE = {
    "office_conversion_scenario": ("/office_conversion_scenario/homes_added_by_programme/increment_vs_baseline/five_year_total", "p90"),
}


def lever_headline(block: str) -> tuple[str, str]:
    return LEVER_HEADLINE.get(block, (f"/{block}/increment_vs_baseline/five_year_total", "p50"))


def bill_flags(bill: str) -> tuple[str, list[str]]:
    """State and flags from a bill definition's overlay command (the bill file is the single source)."""
    d = json.loads((ROOT / f"bills/definitions/{bill}.json").read_text())
    words = shlex.split(d["overlay"]["command"])
    if words[:2] != ["node", "cli/run.ts"]:
        raise SystemExit(f"{bill}: overlay.command must start with 'node cli/run.ts'")
    args = words[2:]
    state = args[args.index("--state") + 1]
    flags = [a for i, a in enumerate(args) if not (a == "--state" or (i > 0 and args[i - 1] == "--state"))]
    return state, flags


def run_specs() -> dict[str, dict]:
    lever = [x for flag, variant, _ in LEVER_FLAGS.values() for x in (flag, variant)]
    specs = {
        "pa": {"state": "42", "flags": []},
        "nh": {"state": "33", "flags": []},
        "pa_levers": {"state": "42", "flags": lever},
    }
    for bill in ("hb2186", "sb1346", "hb2185"):
        state, flags = bill_flags(bill)
        specs[f"pa_{bill}"] = {"state": state, "flags": flags, "bill": bill}
    return specs


def refuse_masked(state: str) -> None:
    if is_masked(state):
        raise SystemExit(f"state {state} is under the no-inspection rule (D-157): no brief run until masking is lifted")


def node_run(state: str, flags: list[str], out_dir: Path, extra: list[str] | None = None) -> dict:
    refuse_masked(state)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["node", "cli/run.ts", "--state", state, *flags, *(extra or []), "--out-dir", str(out_dir.relative_to(ROOT))]
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"run failed: {' '.join(cmd)}\n{res.stderr[-2000:]}")
    run = json.loads((out_dir / f"run_{state}.json").read_text())
    refuse_override(run, "published")  # D-252: published runs use production settings only
    return run


def quantile(dist: dict, u: float) -> float:
    """Inverse CDF of a fixed / uniform / triangular / normal / lognormal / two-piece uniform assumption distribution."""
    t = dist["type"]
    if t == "uniform":
        return dist["min"] + u * (dist["max"] - dist["min"])
    if t == "triangular":
        a, c, b = dist["min"], dist["mode"], dist["max"]
        f = (c - a) / (b - a) if b > a else 0.5
        return a + ((b - a) * (c - a) * u) ** 0.5 if u < f else b - ((b - a) * (b - c) * (1 - u)) ** 0.5
    if t == "normal":
        from statistics import NormalDist
        return NormalDist(dist["mean"], dist["sd"]).inv_cdf(u)
    if t == "lognormal":  # D-224
        import math
        from statistics import NormalDist
        return dist["median"] * math.exp(dist["sdlog"] * NormalDist().inv_cdf(u))
    if t == "two_piece_uniform":  # D-384: as model/src/rng.ts
        lo, m, hi = dist["min"], dist["median"], dist["max"]
        return lo + (m - lo) * 2 * u if u < 0.5 else m + (hi - m) * (2 * u - 1)
    raise ValueError(f"no quantile for distribution {t}")


def get(d, pointer: str):
    for tok in pointer.strip("/").split("/"):
        d = d[int(tok)] if isinstance(d, list) else d[tok]
    return d


def lever_pins(state: str, jobs: int) -> dict:
    """Pin each lever parameter at its 10th and 90th percentiles, one at a time (others varying)."""
    tasks = []
    for block, (flag, variant, params_file) in LEVER_FLAGS.items():
        params = yaml.safe_load((ROOT / params_file).read_text())["parameters"]
        tasks.append((block, None, None, None))
        # D-380: the lot-size cap's shares of lots at or above 6,000, 10,000 and 20,000 sq ft are drawn together from one
        # quantile per draw so they stay nested; pinning one alone breaks the nesting (cli/run.ts refuses it), so each
        # density class's three shares are pinned together at the same percentile (freeze-5, D-405)
        nested = {}
        for p in params:
            m = re.fullmatch(r"lsc_share_ge_(\d+)_(rural|suburban|urban)", p["id"])
            if m:
                nested.setdefault(m.group(2), []).append(p)
        for cls, ps in sorted(nested.items()):
            grp = {"id": f"lsc_share_ge_all_{cls}", "label": f"Share of lots of at least 6,000 sq ft, {cls} counties (with the 10,000 and 20,000 sq ft shares at the same percentile, so they stay nested)",
                   "evidence": ps[0]["evidence"], "pins": ps}
            for side, u in (("low", 0.1), ("high", 0.9)):
                tasks.append((block, grp, side, {q["id"]: quantile(q["distribution"], u) for q in ps}))
        for p in params:
            if p["distribution"]["type"] == "fixed" or re.fullmatch(r"lsc_share_ge_\d+_(rural|suburban|urban)", p["id"]):
                continue
            lo, hi = quantile(p["distribution"], 0.1), quantile(p["distribution"], 0.9)
            tasks += [(block, p, "low", lo), (block, p, "high", hi)]

    def one(task):
        block, p, side, value = task
        flag, variant, _ = LEVER_FLAGS[block]
        key = "reference" if p is None else f"{p['id']}_{side}"
        out = FULL_DIR / "pins" / block / key
        extra = ["--draws", str(PIN_DRAWS), "--sensitivity", "skip"]
        if p is not None:
            for k, v in (value.items() if isinstance(value, dict) else [(p["id"], value)]):
                extra += ["--set", f"{k}={v:.6g}"]
        run = node_run(state, [flag, variant], out, extra)
        pointer, stat = lever_headline(block)
        result = {"run_id": run["run_id"], "command": run["reproduce"]["command"], "value": get(run, pointer)[stat]}
        shutil.rmtree(out)  # keep only the number, run ID and command (full pin runs are about 8 MB each)
        return task, result

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        done = list(pool.map(one, tasks))

    levers: dict[str, dict] = {}
    for (block, p, side, value), result in done:
        flag, variant, params_file = LEVER_FLAGS[block]
        pointer, stat = lever_headline(block)
        lv = levers.setdefault(block, {"flag": flag, "variant": variant, "parameters_file": params_file,
                                       "headline_pointer": pointer, "statistic": stat, "pins": {}})
        if p is None:
            lv["reference"] = result
            continue
        row = lv["pins"].setdefault(p["id"], {"id": p["id"], "label": p["label"], "evidence": p["evidence"]})
        if isinstance(value, dict):  # the nested lot shares: the 6,000 sq ft share stands for the group; all three recorded
            row[f"{side}_value"] = float(f"{next(v for k, v in value.items() if '_6000_' in k):.6g}")
            row[f"{side}_values"] = {k: float(f"{v:.6g}") for k, v in value.items()}
        else:
            row[f"{side}_value"] = float(f"{value:.6g}")
        row[f"result_at_{side}"] = result["value"]
        row[f"run_id_{side}"] = result["run_id"]
    for lv in levers.values():
        rows = list(lv["pins"].values())
        for r in rows:
            r["swing"] = abs(r["result_at_high"] - r["result_at_low"])
        rows.sort(key=lambda r: (-r["swing"], r["id"]))
        lv["pins"] = rows
    return {
        "about": "Lever sensitivity panel (D-170): each P1 lever parameter pinned at its 10th and 90th percentile, one at "
                 "a time, others varying; same seed; reported statistic of the lever's five-year headline. Made by "
                 "pipeline/brief_runs.py; read by pipeline/briefs.py for the decisive-assumption panel.",
        "state_fips": state,
        "draws": PIN_DRAWS,
        "levers": levers,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", help="comma-separated run keys (default: all)")
    ap.add_argument("--skip-pins", action="store_true")
    ap.add_argument("--jobs", type=int, default=5)
    args = ap.parse_args()
    specs = run_specs()
    keys = args.only.split(",") if args.only else list(specs)
    for k in keys:
        refuse_masked(specs[k]["state"])

    def one(k):
        s = specs[k]
        node_run(s["state"], s["flags"], FULL_DIR / k)
        return k

    with ThreadPoolExecutor(max_workers=min(args.jobs, 3)) as pool:
        for k in pool.map(one, keys):
            print(f"run {k}: {FULL_DIR / k}")
    if not args.skip_pins:
        pins = lever_pins("42", args.jobs)
        path = FULL_DIR / "lever_pins_42.json"
        path.write_text(json.dumps(pins, indent=1) + "\n")
        print(f"lever pins: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
