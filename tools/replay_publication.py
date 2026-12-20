"""Compare every exported cell with fresh model runs or check the saved receipt.

The 50 original state commands and the 50 website commands have different
identities. Check the full sets of five-year figures before joining them.
The three Pennsylvania proposals use their own website commands directly.
"""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import re

from tools import replay_proposals as bills
from tools import rebuild_publication as pub, replay_national as runner, repro_quantiles as quant

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "tools/evidence/national_replay.json"
BILLS = ("hb2185", "hb2186", "sb1346")
require = runner.require


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def resolve(doc, pointer):
    """Follow the saved pointer in the fresh full run without the model's figure extractor."""
    item = doc
    for part in pointer.split("/")[1:]:
        key = part.replace("~1", "/").replace("~0", "~")
        item = item[int(key)] if isinstance(item, list) else item[key]
    return item


def check_cell(item, row, fields):
    for key in fields:
        n = item.get("quantiles", item)[key]
        require(type(n) is int and str(n) == row[key], f"Mismatch at {row['full_run_pointer']} {key}")
        if key in ("p10", "p50", "p90"):
            require(type(item[key]) is int and item[key] == n, f"Headline and quantile differ at {key}")


def rows_by_run(folder):
    groups = defaultdict(list)
    for table, fields in pub.TABLES.items():
        with (folder / (table + ".csv")).open(newline="", encoding="utf8") as stream:
            for row in csv.DictReader(stream):
                key = row["scenario"] if row["scenario"] in BILLS else row["state"].lower()
                groups[key].append((table, fields, row))
    return groups


def check_ranges(groups):
    """For this release, each local draw is a nonnegative part of a statewide draw.

    That implies a bound at each percentile. Summing medians would impose a
    different, invalid restriction. The two PA all-type columns leave approval
    timing separate. Only counties containing the two excluded cities may change.
    """
    statewide = {}
    differences = {}
    counts = Counter()
    for rows in groups.values():
        for table, fields, r in rows:
            values = [int(r[k]) for k in fields]
            require(values[0] >= 0 and values == sorted(values), "Unordered or negative permit estimate")
            counts["ordered_rows"] += 1
            if table == "state":
                statewide[r["state"], r["scenario"]] = r
            if table == "county" and r["scenario"] in ("hb2186", "sb1346"):
                differences.setdefault(r["area_id"], {})[r["scenario"]] = values
    for rows in groups.values():
        for table, fields, r in rows:
            if table != "state":
                state = statewide[r["state"], r["scenario"]]
                require(all(int(r[k]) <= int(state[k]) for k in fields), "Local percentile exceeds state")
                counts["local_values_bounded"] += len(fields)
    require(len(differences) == 67 and all(set(d) == {"hb2186", "sb1346"} for d in differences.values()),
            "Incomplete county comparison")
    affected = sorted(k for k, v in differences.items() if v["hb2186"] != v["sb1346"])
    require(affected == ["42003", "42101"] and differences["42101"]["sb1346"] == [0, 0, 0]
            and all(a >= b for k in affected for a, b in
                    zip(differences[k]["hb2186"], differences[k]["sb1346"], strict=True)),
            "Unexpected change outside the two-city comparison")
    return dict(counts, counties_changed=affected, counties_unchanged=len(differences)-len(affected))


def check_controls(groups):
    """Vary proposal settings and verify quantities that should remain fixed."""
    folder = ROOT / "validation/repro/quantiles"
    def values(key):
        return quant.ungroup(runner.read(folder / (key + ".json"))["figures"])
    common = values("app-pa-current")
    checks = Counter()
    for bill in BILLS:
        proposal = values("app-pa-" + bill)
        for _, fields, r in groups["pa"]:
            # Senate city exclusions also affect other scenarios in that run.
            if r["scenario"] == "baseline":
                control = "unchanged_current_law"
            elif bill == "hb2186" or (bill == "hb2185" and r["scenario"] != "middle"):
                control = "unchanged_other_benchmarks"
            else:
                continue
            ptr = r["full_run_pointer"]
            require(common[ptr] == proposal[ptr], f"{bill} changed an unrelated figure at {ptr}")
            checks[control] += len(fields)
    return dict(checks)


def compare(key, fips, rows, path=None):
    label = "app-pa-" + key if key in BILLS else key
    name = label if key in BILLS else f"app-{key}-current"
    q = ROOT / "validation/repro/quantiles"
    command, website = runner.read(q / (label + ".json")), runner.read(q / (name + ".json"))
    stamps = command["run"]
    require(command["figures"] == website["figures"], f"{key} published command and app differ")
    groups = command["figures"]
    full = None
    if path is not None:
        full = runner.read(path / ("run_" + fips + ".json"))
        profile = runner.read(path / ("profile_" + fips + ".json"))
        meta = full["reproduce"]
        require(full["run_id"] == profile["run_id"] == stamps["run_id"] and profile["draws"] == 5000
                and full["state_fips"] == profile["state_fips"] == fips
                and meta["command"] == stamps["command"] and meta["data_mode"] == "mixed"
                and meta["model_code_sha256"] == stamps["model_code_sha256"] == runner.MODEL[:16]
                and full["forecast_years"] == [2027, 2028, 2029, 2030, 2031], f"{key} identity differs")
        groups = quant.grouped(full)
        require(groups == command["figures"], f"{key} full distribution or geography differs")
    seen = set()
    totals = Counter()
    for table, fields, row in rows:
        pointer = row["full_run_pointer"]
        require(row["run_id"] == website["run"]["run_id"] and row["state_fips"] == fips
                and pointer not in seen, f"{key} duplicate or mismatched website figure")
        seen.add(pointer)
        if full is not None:
            check_cell(resolve(full, pointer), row, fields)
        totals[table] += len(fields)
    figures = quant.ungroup(groups)
    return dict(command_id=stamps["run_id"], app_id=website["run"]["run_id"],
                figures_sha256=digest(figures), figures=len(figures),
                matched_quantiles=sum(len(d) for d in figures.values()),
                exported_rows=len(seen), exported_quantiles=dict(totals))


def check_receipts(folder, plans, rows, selector):
    """Re-open every output and verify its content and identity before joining by pointer."""
    folder = folder.resolve()
    index = {r[selector].lower(): r for r in rows}
    require(len(rows) == len(index) and index.keys() == plans.keys(), "Missing or duplicate commands")
    measurements = {}
    for key, plan in plans.items():
        path = folder / key
        receipt = runner.read(runner.regular(path / "receipt.json"))
        require({k: v for k, v in receipt.items() if k != "differences"} == index[key],
                f"{key} command receipt differs from summary")
        verified = runner.verify_output(path, plan, quant)
        require(verified["status"] == "passed" and all(receipt[k] == v for k, v in verified.items())
                and receipt["published_run_id"] == plan[0]["run_id"], f"{key} replay changed")
        if selector == "bill":
            result = bills.compare_bill(key, plan[1], runner.read(path / "run_42.json"))
            require(result == receipt["published_bill"] and result["identical"] == 979, f"{key} bill differs")
        measurements[key] = {k: verified[k] for k in ("replay_file_sha256", "profile_sha256")}
    return measurements


def audit(states=None, proposals=None):
    require((states is None) == (proposals is None), "Supply both output folders or neither")
    runner.check_source(ROOT)
    manifest = runner.read(ROOT / "replication/archive_manifest.json")
    for state in manifest["states"]:
        file = ROOT / "validation/repro/quantiles" / (state["abbr"].lower() + ".json")
        require(runner.digest(file) == state["quantile_file_sha256"], "State reference changed")
    roster = {s["abbr"].lower(): s["fips"] for s in manifest["states"]}
    expected = {**roster, **dict.fromkeys(BILLS, "42")}
    require(len(roster) == 50 and "30" not in roster.values(), "Unexpected release")
    if states is not None:
        rec = runner.read(states / "summary.json")
        require(rec["status"] == "passed" and rec["mode"] == "replay" and len(rec["states"]) == 50
                and rec["table_counts"] == {"verified": 29}
                and rec["release"]["reference_sha256"] == runner.PINNED["replication/archive_manifest.json"]
                and rec["district_inputs"] == runner.district_inputs(ROOT, manifest)
                and rec["quantiles"] == dict(identical=180977, different=0, missing=0, extra=0),
                "Require a successful national input and model check")
        pa = runner.read(proposals / "summary.json")
        require(pa["status"] == "passed" and pa["table_counts"] == {"verified": 29}
                and pa["tables"] == rec["tables"] and pa["model_sha256"] == runner.MODEL
                and pa["published_bill_matches"] == 2937 and pa["references"] == bills.PINS
                and pa["quantiles"] == dict(identical=23684, different=0, missing=0, extra=0),
                "Require a successful proposal check")
    _, bill_plans = bills.preflight()
    if states is not None:
        _, _, _, plans = runner.references(ROOT, {})
        measured = check_receipts(states, {p[0]["abbr"].lower(): p for p in plans}, rec["states"], "state")
        measured.update(check_receipts(proposals, bill_plans, pa["proposals"], "bill"))
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / "tables"
        tables = pub.rebuild(ROOT, folder)
        grouped = rows_by_run(folder)
    require(grouped.keys() == expected.keys(), "Publication roster mismatch")
    runs = {}
    totals = Counter()
    for key, fips in sorted(expected.items()):
        root = proposals if key in BILLS else states
        row = compare(key, fips, grouped[key], None if root is None else root / key)
        runs[key] = row
        totals.update(row["exported_quantiles"])
    require(dict(totals) == tables["matched_quantiles"], "Incomplete comparison")
    checks = check_ranges(grouped) | check_controls(grouped)
    expected_result = dict(consistency=checks, model_sha256=runner.MODEL, manifest_sha256=runner.PINNED["replication/archive_manifest.json"],
                draws_per_command=5000, jurisdictions=len(roster), additional_proposals=len(BILLS),
                full_quantiles=sum(r["matched_quantiles"] for r in runs.values()),
                table_quantiles=dict(totals), table_sha256=tables["output_sha256"], runs=runs)


    if states is None:
        return expected_result
    return dict(comparison=expected_result, measured_files=measured,
                district_inputs=rec["district_inputs"], verified_tables=rec["table_counts"]["verified"])


def recorded():
    """Check saved evidence. Re-running the simulation is required to regenerate measured hashes."""
    saved = runner.read(RECEIPT)
    expected = audit()
    require(expected == saved["comparison"], "Saved replay evidence differs from the published records")
    require(saved["verified_tables"] == 29 and saved["district_inputs"] ==
            dict(files=52, inputs_sha256=runner.DISTRICT_HASH, pa_block_sha256=runner.PA_BLOCK_HASH),
            "Recorded inputs differ")
    require(saved["measured_files"].keys() == expected["runs"].keys()
            and all(set(r) == {"replay_file_sha256", "profile_sha256"}
                    and all(re.fullmatch("[a-f0-9]{64}", h) for h in r.values())
                    for r in saved["measured_files"].values()), "Missing measured files")
    return expected


def verify():
    recorded()
    print("Verified the saved comparison against release summaries. No model was run.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--states", type=Path)
    parser.add_argument("--proposals", type=Path)
    parser.add_argument("--out", type=Path, help="New file. Never overwrites a previous record.")
    args = parser.parse_args()
    if not any(vars(args).values()):
        verify()
    elif all(vars(args).values()):
        result = audit(args.states, args.proposals)
        with args.out.open("x", encoding="utf8") as stream:
            json.dump(result, stream, indent=2, sort_keys=True)
            stream.write("\n")
        print("Checked every table cell and every five-year quantile against new full runs.")
    else:
        parser.error("Use --states, --proposals and --out together")
