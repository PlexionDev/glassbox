"""Rebuild PA and NH and check their measured fixture results, plus a partial RI comparison.

After make setup, run python3 -m tools.rehearse_offline [--all] [--jobs 2].
Uses the fixture step of make data with a fresh data directory. The market panel is
not a model input. Each invocation keeps its logs, runs and summary under outputs/.
The comparison is limited to the five-year figures in tools.repro_quantiles.
Rhode Island has no published offline route. Its separate check has no districts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from tools import offline_record as offline
from tools import repro_quantiles as quant

ROOT = Path(__file__).resolve().parents[1]
# Only these commands can run. Neither data nor a saved result supplies shell arguments.
COMMANDS = {
    "pa": "node cli/run.ts --state 42",
    "nh": "node cli/run.ts --state 33",
    "ri": "node cli/run.ts --state 44 --sensitivity skip",
    "pa_hb2185": "node cli/run.ts --state 42 --set middle_max_units=4 --middle-parking market --reach-population hb2185",
    "pa_hb2186": "node cli/run.ts --state 42 --adu-headline all_types",
    "pa_levers": ("node cli/run.ts --state 42 --commercial-by-right fl --lot-size-cap ks_sb418 --approval-clock wy_hb2"
                  " --single-stair mt_sb213 --manufactured road301 --office-conversion cap_pdcp"),
    "app-pa-current": "node cli/run.ts --state 42 --economy typical",
    "app-nh-current": "node cli/run.ts --state 33 --economy typical",
    "app-pa-hb2185": "node cli/run.ts --state 42 --economy typical --set middle_max_units=4 --middle-parking market --reach-population hb2185",
    "app-pa-hb2186": "node cli/run.ts --state 42 --economy typical --adu-headline all_types",
    "app-funnel-hb2186": ("GLASSBOX_GRID_KEY=official_hb2186 node cli/run.ts --state 42 --economy typical"
                          " --draws 5000 --adu-headline all_types --live"),
}
# Measured independently at model f8f9e6babeabb1b4, 5,000 paired draws, Rhode Island only.
# Canonical five-year figures, not full output files or any additional model inputs.
RI_SAMPLE = "46a16cf5ab68a40b9029b5386070a7644ef4e7388e977cfeaa88a24fc426c6f0"
RI_PUBLISHED = "f4d3292fb9d1e4c8f8df7a2fa09ffd65f8645deba6897cd428d40f43dafc21e8"
BASE = "/baseline/five_year_total"
QUANTILES = {f"p{i:02}" for i in range(5, 100, 5)}
SCENARIOS = ("Detached ADUs", "Missing middle", "Parking", "Transit", "Fees")


def require(ok: bool, explanation: str) -> None:
    if not ok:
        raise ValueError(explanation)


def references(all_runs: bool) -> dict:
    saved = json.loads(offline.RECORD.read_text())["runs"]
    records = {r["label"]: r for r in saved}
    require(len(records) == len(saved) and set(records) == set(COMMANDS) - {"ri"},
            "Offline labels changed or duplicated. Review validation/repro/offline_record.json.")
    plan = {}
    for label, command in COMMANDS.items():
        if not all_runs and label not in ("pa", "nh", "ri"):
            continue
        ref = quant.load(label)
        run = ref["run"]
        require(run["label"] == label and run["offline_command"] == quant.OFFLINE_PREFIX + command,
                f"{label} command or label changed")
        if label != "ri":
            r = records[label]
            require(r["published_run_id"] == run["run_id"] and r["offline_command"] == run["offline_command"]
                    and r["offline_model_code_sha256"] == run["model_code_sha256"], f"{label} reference mismatch")
        plan[label] = (ref, records.get(label))
    return plan


def compare(label: str, path: Path, ref: dict, record: dict | None) -> dict:
    doc = json.loads(path.read_text())
    meta = doc["reproduce"]
    require(meta["data_mode"] == "fixtures", f"{label} did not use fixtures")
    require(doc["state_fips"] == offline._state(COMMANDS[label]), f"{label} wrong state")
    require(meta["model_code_sha256"] == ref["run"]["model_code_sha256"], f"{label} model changed")
    published = quant.ungroup(ref["figures"])
    measured = quant.figures(doc)
    digest = quant.figures_sha256(doc)
    require(set(published[BASE]) == QUANTILES and measured.get(BASE) == published[BASE],
            f"{label} statewide baseline differs or the reference lacks quantiles")
    absent = set(published) - set(measured)
    require(not set(measured) - set(published), f"{label} has unexpected figures")
    rows = []
    for i, name in enumerate(SCENARIOS):
        key = f"/scenarios/{i}/increment_vs_baseline/five_year_total"
        left, right = published[key]["p50"], measured[key]["p50"]
        rows.append({"scenario": name, "published": left, "sample": right, "difference": right - left})
    if label == "ri":
        original = json.dumps(published, sort_keys=True, separators=(",", ":")).encode()
        require(hashlib.sha256(original).hexdigest() == RI_PUBLISHED, "RI published figures changed")
        require(absent and absent == {k for k in published if k.startswith("/district_increments/")},
                "RI coverage changed. Review the missing districts.")
        require(digest == RI_SAMPLE, "RI sample changed from its separate measurement")
        status = "partial RI comparison only, no district results"
    else:
        require(record is not None, f"{label} missing offline reference")
        require(not absent, f"{label} missing {len(absent)} figures")
        require(quant.check(path, label, 0.0, offline=True) == 0, f"{label} failed the repository comparison")
        require(digest == record["offline_figures_sha256"], f"{label} changed from the measured offline figures")
        status = "matches the measured offline result"
    counts = offline.compare(published, measured)
    same = sum(v["quantiles_identical"] for v in counts.values())
    seen = sum(len(measured[k]) for k in measured)
    return {"label": label, "status": status, "run_id": doc["run_id"], "published_run_id": ref["run"]["run_id"],
            "figures_sha256": digest, "baseline_quantiles_equal": len(QUANTILES), "statewide_baseline": measured[BASE],
            "statewide_medians": rows, "identical_quantiles": same, "different_quantiles": seen - same,
            "missing_figures": len(absent), "levels": counts}


def execute(args: list[str], env: dict, log: Path) -> None:
    with log.open("w") as stream:
        result = subprocess.run(args, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        raise ValueError(f"{args[0]} exited {result.returncode}. See {log.relative_to(ROOT)}")


def rehearse(all_runs: bool, jobs: int, *, work: Path | None = None) -> int:
    plan = references(all_runs)
    output = ROOT / "outputs"
    output.mkdir(exist_ok=True)
    if work is None:
        work = Path(tempfile.mkdtemp(prefix="rehearsal-", dir=output))
    else:
        work.mkdir(exist_ok=False)
    print(f"Fresh run folder {work.relative_to(ROOT)}", flush=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GLASSBOX_")}
    env.update(GLASSBOX_OFFLINE="1", UV_OFFLINE="1")
    execute(["uv", "run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", str(work / "data")],
            env, work / "data.log")
    data = work / "data" / "processed"
    provenance = json.loads((data / "provenance.json").read_text())
    require(provenance["mode"] == "fixtures" and provenance["sources"], "Expected fresh fixture tables")
    print(f"Built {len(provenance['sources'])} sources from committed samples.", flush=True)

    def one(label: str) -> dict:
        dest = work / label
        dest.mkdir()
        extra, args = offline._argv(COMMANDS[label])
        state = offline._state(COMMANDS[label])
        print(f"Running {label}", flush=True)
        try:
            execute([*args, "--data-dir", str(data), "--out-dir", str(dest)], env | extra, dest / "run.log")
            return compare(label, dest / f"run_{state}.json", *plan[label])
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            return {"label": label, "error": str(exc)}

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = list(pool.map(one, plan))
    summary = work / "summary.json"
    summary.write_text(json.dumps(results, indent=2) + "\n")
    for row in results:
        if "error" in row:
            print(f"FAILED {row['label']} — {row['error']}", file=sys.stderr)
            continue
        print(f"{row['label']} — {row['status']}. All 19 statewide current-law quantiles match. "
              f"Against the published run, {row['identical_quantiles']} quantiles match, "
              f"{row['different_quantiles']} differ and {row['missing_figures']} figures are absent.")
        if row["label"] == "ri":
            for item in row["statewide_medians"]:
                print(f"  {item['scenario']} median, published {item['published']}, sample {item['sample']}")
    print("Use make replay-senate for SB 1346 state and county results. Districts require separate block assignments.")
    print(f"Results saved in {summary.relative_to(ROOT)}")
    return int(any("error" in row for row in results))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="Include every measured PA and NH offline run")
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3), default=2, help="Concurrent runs, default 2")
    args = parser.parse_args()
    try:
        return rehearse(args.all, args.jobs)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        print(f"Rehearsal stopped — {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
