"""Repeat the three published Pennsylvania website bill commands offline, serially.

From the prepared project root, run
    python3 -m tools.replay_proposals --processed PATH_TO_TABLES --out NEW_DIRECTORY
All 29 tables must match the pinned archive record. The app records supply the
identities and the comparison targets. Only the three literal commands below run.
No published file is written, and no raw data is downloaded.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import subprocess
import sys
import tempfile
import time

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path.cwd()))

from tools import replay_national as national, repro_quantiles as quant, verify_published as web

require = national.require
ROOT = quant.ROOT
RECORD = "validation/app_run_records.json"
PINS = {
    "tools/verify_published.py": "1ff662fd08fa764ea7cb8218adbe2ce4f8c7fe421c6b834935cdb68cab7a24d2",
    "data/frozen/manifest.json": "e6756bc66a98c84741f841cc00bddfbc29fd53959ab4944987bb98f1e9a9eeaa",
    "data/frozen/census_cousub_reach/block_cousub_pa.parquet": "41987b3e07ba74d886d1e640accbc6a76fbaf9115ff4ba42cbb6cec4749e2977",
    "data/frozen/census_cousub_reach/cousub_reach_pa.csv": "7238589d6170128e1c0b76ef223dcb45ea04375f9365d9540d5df8426ea2a1e0",
    "data/frozen/census_cousub_reach/cousub_reach_county_pa.csv": "ba41962ee5146d5f5745bddadc22031bd2e7f53a51b35b5991837b59a84f85ad",
    RECORD: "e01953e3da6b448a9718ff9da3f0134b85eca5642381f62bead7a7071f9bc128",
    "validation/district_allocation_e181/42.json": "683d02c4f6fc5451e80387e4e7f21dd03c47117838d8b08b26dc8fcd53831b06",
    "docs/generated/runs/pa_hb2185.json": "55f889fbade7df6158fba44555f00d83133527f9ec5ea2af20d2bbc214eb5d37",
    "docs/generated/runs/pa_hb2186.json": "431eab8c2ab12c9364367c9050e7f071868db99064be6a12723bad36c04eb86c",
    "docs/generated/runs/pa_sb1346.json": "4b9e7f2e20ca52ebfa190127e84fb8411e086277a6677799c15113131bd8af2d",
    "validation/repro/quantiles/app-pa-hb2185.json": "5e96e0a0e199c4e11f35bc58ab7b737c48ecd8902b1437c50376d773709cf423",
    "validation/repro/quantiles/app-pa-hb2186.json": "aafed57602c3b0b4080408e9066d3fa4dc0dda395067ff59f4a914778179c59e",
    "validation/repro/quantiles/app-pa-sb1346.json": "31b152f6dc43cd9ddd86fb6c3aded1fa5e50bd9810de045ecc44dc9b5b3b3ecf",
}
BILLS = {
    "hb2185": ("24e73bebca91", 6859, "--set middle_max_units=4 --middle-parking market --reach-population hb2185"),
    "hb2186": ("71dffcf468e1", 7914, "--adu-headline all_types"),
    "sb1346": ("7b56d58fc3e1", 8911, "--exclude-places 4260000:42101,4261000:42003 "
               "--approval-clock pa_sb1346 --adu-headline all_types"),
}


def plan(bill, record, reference, doc):
    rid, count, flags = BILLS[bill]
    cmd = "node cli/run.ts --state 42 --economy typical " + flags
    run = reference["run"]
    app = record["reproduce"]
    path = f"outputs/app-runs/pa-{bill}/run_42.json"
    require(record["path"] == path and run["label"] == f"app-pa-{bill}"
            and run["record"] == f"{RECORD} ({path})"
            and run["run_id"] == record["run_id"] == rid
            and run["full_run_sha256"] == record["sha256"]
            and run["full_run_bytes"] == record["bytes"]
            and run["command"] == app["command"] == quant.LIVE_PREFIX + cmd
            and run["model_code_sha256"] == app["model_code_sha256"] == national.MODEL[:16]
            and run["data_mode"] == app["data_mode"] == "mixed", f"{bill} app reference differs")
    # The app's reproduce extract omits panel flags, settings, optional tables and
    # district geography. Cross-check them against the matching document command,
    # whose sole difference is that the default economy is implicit.
    rep = doc["reproduce"]
    require(rep["command"] == quant.LIVE_PREFIX + cmd.replace(" --economy typical", "")
            and doc["state_fips"] == "42" and doc["forecast_years"] == list(range(2027, 2032))
            and all(rep[k] == val for k, val in app.items() if k != "command"),
            f"{bill} document and website inputs differ")
    require(sum(map(len, quant.ungroup(reference["figures"]).values())) == count,
            f"{bill} published quantile count differs")
    return (dict(abbr="PA", fips="42", run_id=rid, model_command=cmd), reference, rep | app)


def preflight():
    national.check_source(ROOT)
    for name, pin in PINS.items():
        require(national.digest(national.regular(ROOT / name)) == pin, f"Changed reference {name}")
    records = national.read(ROOT / RECORD)["runs"]
    plans = {}
    for bill in BILLS:
        record, = (r for r in records if r["path"] == f"outputs/app-runs/pa-{bill}/run_42.json")
        ref = national.read(ROOT / f"validation/repro/quantiles/app-pa-{bill}.json")
        plans[bill] = plan(bill, record, ref, national.read(ROOT / f"docs/generated/runs/pa_{bill}.json"))
    return national.read(ROOT / "replication/archive_manifest.json"), plans


def selected(bill, groups):
    """Map each of the 979 published bill cells to its source pointer."""
    require(bill in BILLS, "Unknown bill")
    scenario = "missing_middle_benchmark" if bill == "hb2185" else "adu_all_types"
    reader = web.Figures(groups)
    areas = reader.rows("/baseline/counties/*/five_year_total")
    rows = {
        "state": {"42": reader.state(scenario)},
        "county": {g: reader.county(g, scenario) for g in areas},
        "house": reader.district("house", scenario),
        "senate": reader.district("senate", scenario),
    }
    require({key: len(group) for key, group in rows.items()} ==
            {"state": 1, "county": 67, "house": 203, "senate": 50}, "Incomplete PA geography")
    return {(level, area, field): (ptr, value) for level, group in rows.items()
            for area, (ptr, q) in group.items() for field, value in q.items()}


def compare_bill(bill, ref, doc):
    expected = selected(bill, ref["figures"])
    actual = selected(bill, quant.grouped(doc))
    require(len(expected) == 979 and expected.keys() == actual.keys(), "Proposal coverage changed")
    matches = Counter(k[0] for k, item in expected.items() if actual[k] == item)
    q = {k[2]: value for k, (_, value) in actual.items() if k[0] == "state"}
    return dict(bill=bill, run_id=doc["run_id"], state_quantiles=q, matches_by_level=dict(matches),
                identical=matches.total(), different=len(expected) - matches.total())


def execute(bill, spec, work, out):
    state, ref, _ = spec
    folder = out / bill
    row = dict(bill=bill, state="PA", published_run_id=state["run_id"],
               published_command=state["model_command"], published_file_sha256=ref["run"]["full_run_sha256"],
               reference_sha256=PINS[f"validation/repro/quantiles/app-pa-{bill}.json"])
    print(f"{bill} starting", flush=True)
    started = time.monotonic()
    try:
        # The CLI's default relative paths are isolated within the temporary working directory.
        scratch = work / "outputs"
        scratch.mkdir()
        with (scratch / "run.log").open("xb") as log:
            result = subprocess.run(state["model_command"].split(), env=national.environment(),
                                    cwd=work, stdout=log, stderr=subprocess.STDOUT)
        scratch.rename(folder)
        require(result.returncode == 0, f"Model exit {result.returncode}. See {bill}/run.log")
        file = national.regular(folder / "run_42.json")
        doc = national.read(file)
        row.update(national.verify_output(folder, spec, quant))
        row["published_bill"] = compare_bill(bill, ref, doc)
        require(row["published_bill"]["different"] == 0, "Published bill figure differs")
    except national.ERRORS as exc:
        if not folder.exists() and scratch.is_dir():
            scratch.rename(folder)
        folder.mkdir(exist_ok=True)
        row.update(status="failed", error=str(exc))
    row["seconds"] = round(time.monotonic() - started, 2)
    national.write(folder / "receipt.json", row)
    print(f"{bill} {row['status']} {row.get('quantiles', row.get('error'))}", flush=True)
    return {k: v for k, v in row.items() if k != "differences"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    source, out = args.processed.resolve(), args.out.resolve()
    if source.is_relative_to(out) or out.is_relative_to(source):
        parser.error("Keep inputs and results separate")
    try:
        out.mkdir(parents=True, exist_ok=False)
    except OSError:
        parser.error("Use a fresh writable output directory")
    report = dict(status="blocked", proposals=[], model_sha256=national.MODEL, cli_sha256=national.CLI,
                  assumptions_sha256=national.ASSUMPTIONS, references=PINS,
                  archive_record_sha256=national.PINNED["replication/archive_manifest.json"])
    started = time.monotonic()
    try:
        rec, plans = preflight()
        with tempfile.TemporaryDirectory(dir=out, prefix="working-") as directory:
            work = Path(directory)
            report["node"] = national.runtime(ROOT, work)
            tables = work / "data/processed"
            national.check_tables(source, tables, rec, report)
            report["status"] = "running"
            national.write(out / "summary.json", report)
            counts = Counter()
            for bill, spec in plans.items():
                row = execute(bill, spec, work, out)
                report["proposals"].append(row)
                counts.update(row.get("quantiles", {}))
                report["quantiles"] = dict(counts)
                national.write(out / "summary.json", report)
            preflight()
            national.check_tables(tables, tables, rec, report)
            report["published_bill_matches"] = sum(row.get("published_bill", {}).get("identical", 0)
                                                    for row in report["proposals"])
            passed = all(r["status"] == "passed" for r in report["proposals"])
            report["status"] = "passed" if passed and counts["identical"] == 23684 else "failed"
    except national.ERRORS as exc:
        report.update(status="failed" if report["proposals"] else "blocked", error=str(exc))
    report["seconds"] = round(time.monotonic() - started, 2)
    national.write(out / "summary.json", report)
    print(report["status"], report.get("error", ""), out / "summary.json", flush=True)
    return {"passed": 0, "failed": 1, "blocked": 2}[report["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
