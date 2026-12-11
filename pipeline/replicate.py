"""Outside replication of the E-058 baseline benchmark table (docs/REPLICATION.md; D-110).

What:   Two helpers for `make replicate`:
          early    BPS county files 1990-1999 -> outputs/replication/early_permits_1990s.parquet, the same rows the
                   E-058 runs read from the California 2017 as-of folder (pipeline/retrocast.py early_permits, county
                   codes present in the permit table up to 2016), so origins 2010-2013 get full 15-year fit windows.
          compare  headline numbers of the regenerated table, outputs/replication/baseline_benchmarks.json, against
                   the committed validation/baseline_benchmarks.json (git HEAD), with tolerances; input-table SHA-256 against the reference values; writes
                   outputs/replication/e058_compare.json for the report template (validation/replications/).
        `make replicate` writes only git-ignored paths: outputs/replication/, validation/replication_run/ (the
        calibration input, which the back-test requires under validation/) and data/; the data step runs with the
        release archive off, so no tracked file changes (replication review,
        finding 9).
Why:    An independent person should be able to rerun one published result from public data on a laptop and see
        at a glance what matched (W7).
Usage:  uv run --frozen python -m pipeline.replicate {early|compare}
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

from pipeline.sealed import PERMITS, read_county_permits

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "outputs/replication"
EARLY = OUT_DIR / "early_permits_1990s.parquet"
TARGET = "validation/baseline_benchmarks.json"
REPLICATED = "baseline_benchmarks.json"  # make replicate's step 4 writes OUT_DIR/REPLICATED (never over TARGET)

# Inputs of the reference run (2026-10-17, pipeline/sources.yaml vintages: BPS county 2000-2025, ACS 2020-2024
# 5-year, 2024 Gazetteer). Different hashes mean different data, not necessarily a failed replication.
REFERENCE_SHA256 = {
    str(PERMITS.relative_to(ROOT)): "94ed0d88d2034f8b03e625432ce63dc7a48e2c6e0e80206a10c48f87d98439ce",
    "data/processed/acs5_housing.parquet": "c0cff9663fb5d48040566ccc7261c5c97ef58c1e0a7befe481030c0c52d00321",
    "data/processed/county_land_area.parquet": "49fc08164d647bc4fd8d791e220fb05626f417852f11edb7f2111e67937b0fd9",
    "outputs/replication/early_permits_1990s.parquet": "51f40dc50b0665d7c292de2012fbeab175943ea3255ffb964c49c24b7079c19b",
}

# The published file itself is pinned: `compare` reads the reference with `git show HEAD:`, so after a checkout or a
# commit HEAD could hold the regenerated file and the comparison would test the file against itself. It fails instead
# if HEAD's copy is not this one (SHA-256 of the file content; git blob f6ff34643f620b3df38c3508c09eafdea394f505,
# regenerated under E-117, D-150; before it: b27e3371668c23a0234ace96a0a186d6bd69d045 at commit fe9aaed).
PUBLISHED_SHA256 = "0bdf22abc66e048234d256b462295f24dc87f358c335432da8ee898750c77411"

# Absolute tolerances when the input hashes differ (with identical hashes every number should match exactly).
# Paired differences are on the scale of their metric: log error (0.003) or interval score (0.03, as for the level).
# The +-SEs shown in the report are not tolerance-checked. The county and state counts are checked exactly: on identical
# inputs they must match; under revised vintages a count difference is expected and is reported, not a failed replication.
TOL = {"mean_abs_log_error": 0.005, "coverage_80": 0.01, "interval_score_80": 0.03,
       "benchmark_minus_model.mean_abs_log_error": 0.003, "benchmark_minus_model.interval_score_80": 0.03}
BENCHMARKS = ("avg5", "last3", "last1", "drift", "trend10")
METRICS = ("mean_abs_log_error", "interval_score_80")


def headline(d: dict) -> dict[str, float | str]:
    """The numbers docs/REPLICATION.md names, flattened to name -> value."""
    a = d["all"]
    out: dict[str, float | str] = {"counties": a["counties"], "states": a["states"]}
    for f in ("model", *BENCHMARKS):
        out[f"{f}.mean_abs_log_error"] = a["forecasters"][f]["mean_abs_log_error"]
    for k in ("coverage_80", "interval_score_80"):
        out[f"model.{k}"] = a["forecasters"]["model"][k]
    for b in BENCHMARKS:
        for m in METRICS:
            v = a["vs_model"][b][m]
            out[f"{b}_minus_model.{m}"] = v["benchmark_minus_model"]
            out[f"{b}_minus_model.{m}.verdict"] = v["verdict"]
    out["statewide.coverage_80"] = d["statewide"]["coverage_80"]
    return out


def tolerance(name: str) -> float:
    if "_minus_model." in name:
        metric = name.split("_minus_model.", 1)[1]
        return TOL.get(f"benchmark_minus_model.{metric}", 0.0)
    return next((t for k, t in TOL.items() if name.endswith(k)), 0.0)


def compare(published: dict, replicated: dict) -> list[dict]:
    """One row per headline number: published, replicated, difference, within tolerance."""
    p = headline(published)
    try:
        r = headline(replicated)
    except (KeyError, TypeError):  # a replicated file missing a headline key fails every row, not the run
        r = {}
    rows = []
    for k, pv in p.items():
        rv = r.get(k)
        if isinstance(pv, str) or isinstance(rv, str):
            rows.append({"name": k, "published": pv, "replicated": rv, "diff": None, "within_tolerance": pv == rv})
        else:
            diff = None if rv is None else round(rv - pv, 6)
            rows.append({"name": k, "published": pv, "replicated": rv, "diff": diff,
                         "within_tolerance": diff is not None and abs(diff) <= tolerance(k) + 1e-9})
    return rows


def sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def cmd_early() -> None:
    # Sealing: the 1990s files are safe without the D-087 filter only because every seal year is later (earliest 2018).
    import polars as pl

    from pipeline.retrocast import early_permits
    current = read_county_permits(columns=["geoid", "year"]).filter(pl.col("year") <= 2016)  # sealed rows dropped at load
    df, _, dropped = early_permits(set(current["geoid"].unique()))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.write_parquet(EARLY, compression="snappy")  # the TypeScript parquet reader has no ZSTD codec
    print(f"{EARLY.relative_to(ROOT)}: {df.height:,} county-years 1990-1999; {len(dropped)} old county codes left out")


def pinned_reference(raw: bytes) -> bool:
    return hashlib.sha256(raw).hexdigest() == PUBLISHED_SHA256


def cmd_compare() -> int:
    raw = subprocess.check_output(["git", "show", f"HEAD:{TARGET}"], cwd=ROOT)
    if not pinned_reference(raw):
        (OUT_DIR / "e058_compare.json").unlink(missing_ok=True)  # never leave an earlier run's output to be attached
        print(f"FAIL: {TARGET} at HEAD is not the published E-058 file (SHA-256 {hashlib.sha256(raw).hexdigest()}, "
              f"expected {PUBLISHED_SHA256}). Check out the commit named in your invitation and run `git checkout validation/`.")
        return 2
    published = json.loads(raw)
    mine = OUT_DIR / REPLICATED
    if not mine.exists():
        print(f"FAIL: outputs/replication/{REPLICATED} not found; run `make replicate` (its back-test steps write it)")
        return 2
    replicated = json.loads(mine.read_text())
    rows = compare(published, replicated)
    inputs = {f: {"sha256": sha256(ROOT / f), "reference": ref, "same": sha256(ROOT / f) == ref} for f, ref in REFERENCE_SHA256.items()}
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    node = subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip()
    result = {"target": "E-058 baseline benchmark table", "file": TARGET, "commit": commit, "published_sha256": PUBLISHED_SHA256,
              "environment": {"os": platform.platform(), "machine": platform.machine(), "python": platform.python_version(), "node": node},
              "inputs": inputs, "all_inputs_match_reference": all(v["same"] for v in inputs.values()),
              "rows": rows, "all_within_tolerance": all(r["within_tolerance"] for r in rows)}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "e058_compare.json").write_text(json.dumps(result, indent=1) + "\n")
    w = max(len(r["name"]) for r in rows)
    for r in rows:
        print(f"{r['name']:<{w}}  published {r['published']!s:>8}  replicated {r['replicated']!s:>8}  {'ok' if r['within_tolerance'] else 'DIFFERS'}")
    print(f"inputs identical to the reference run: {result['all_inputs_match_reference']}")
    print(f"all headline numbers within tolerance: {result['all_within_tolerance']}  -> outputs/replication/e058_compare.json")
    return 0 if result["all_within_tolerance"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["early", "compare"])
    args = ap.parse_args()
    if args.command == "early":
        cmd_early()
        return 0
    return cmd_compare()


if __name__ == "__main__":
    sys.exit(main())
