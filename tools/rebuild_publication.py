"""Rebuild 2027–31 permit tables offline from the named, pinned summaries of the app runs.

Use the project's Figures reader for the source joins. Independently decode each
published row back to the stored array and compare every numeric cell after writing.
Only published runs are selected. No app output, historical case, or raw input is read.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import verify_published as v
else:
    import verify_published as v

ROOT = Path(__file__).resolve().parents[1]
PIN_SHA = "213df131bc36ea0f2199e8558ff2d2f65886e919c9da7cfd76cd50016953c4e1"
BASE_COUNTY = "/baseline/counties/*/five_year_total"
TABLES = {"state": v.FULL, "county": v.HEADLINE, "district": v.HEADLINE}
COLUMNS = ["state", "state_fips", "chamber", "area_id", "scenario", "pa_bill", "measure",
           "unit", "start_year", "end_year", "economy", "run_id", "full_run_pointer"]
COVERAGE = ["state", "state_fips", "name", "counties", "lower", "upper", "benchmark_count",
            "missing_benchmark", "additional_scenarios"]
GAPS = {"CO": "tod", "OH": "tod"}
SCENARIOS = ["adu", "middle", "parking", "tod", "fees"]
FILES = [f"{t}.csv" for t in TABLES] + ["coverage.csv", "runs.json", "summary.json"]


def serialize(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def inputs(root):
    v.equal(sha256(v.PINS.read_bytes()).hexdigest(), PIN_SHA, "published checksum list")
    hashes = {}
    read = v.read_inputs(root.resolve(), hashes)
    config = read(v.CONFIG, pinned=True)
    held = {s["abbr"] for s in config["held_back"]} | {"MT"}
    states = v.by_id([s for s in config["states"] if s["abbr"] not in held], "abbr")
    v.equal(len(states), 50, "jurisdictions")
    records = v.by_id(read(v.RECORDS, pinned=True)["runs"], "path")
    defaults = v.by_id(config["default_choices"])
    v.equal(set(defaults), set(SCENARIOS), "benchmark IDs")
    runs, docs = {}, {}
    for ab, s in sorted(states.items()):
        v.require(s["fips"] != "30", "excluded jurisdiction")
        for name in s["runs"]:
            stem = f"{ab.lower()}-{name}"
            label = f"app-{stem}"
            name_in_repo = f"validation/repro/quantiles/{label}.json"
            doc = read(name_in_repo, pinned=True)
            meta = doc["run"]
            path = f"outputs/app-runs/{stem}/run_{s['fips']}.json"
            rec = records[path]
            v.equal(meta["label"], label, path)
            v.equal(meta["record"], f"{v.RECORDS} ({path})", label)
            for key in ("run_id", "bytes", "sha256"):
                v.equal(meta[key if key == "run_id" else "full_run_" + key], rec[key], label)
            for key in ("command", "data_mode", "model_code_sha256"):
                v.equal(meta[key], rec["reproduce"][key], label)
            rid = meta["run_id"]
            v.require(rid not in runs, f"duplicate run {rid}")
            runs[rid] = {"state": ab, "source": name_in_repo, "summary_sha256": hashes[name_in_repo],
                         "full_run_sha256": rec["sha256"], "reproduce": rec["reproduce"]}
            docs[ab, name] = rid, doc["figures"]
    v.equal(len(runs), 53, "run count")
    return states, defaults, runs, docs, hashes


def plans(s, defaults):
    """One result per distinct policy calculation, with aliases for the PA proposals."""
    yield "baseline", "current", None, ""
    for key in SCENARIOS:
        if key != GAPS.get(s["abbr"]):
            yield key, "current", defaults[key]["scenario"], (
                "hb2155" if s["abbr"] == "PA" and key == "parking" else "")
    if s["abbr"] in ("PA", "TX"):
        yield "fees_documented", "current", "fee_companion_documented_fees", ""
    for item in s.get("choices", []):
        if item["run"] != "current":
            yield item["id"], item["run"], item["scenario"], item["bill"]


def translate(states, defaults, docs):
    tables = {k: [] for k in TABLES}
    coverage = []
    for ab, s in sorted(states.items()):
        data = {n: v.Figures(docs[ab, n][1]) for n in s["runs"]}
        current = data["current"]
        places = current.rows(BASE_COUNTY)
        chambers = {} if ab == "DC" else {
            level: ch for ch, level in v.CHAMBERS.items() if ab != "NE" or level == "upper"}
        districts = {level: current.district(ch) for level, ch in chambers.items()}
        missing = [k for k in SCENARIOS if current.state(defaults[k]["scenario"]) is None]
        v.equal(missing, [GAPS[ab]] if ab in GAPS else [], f"{ab} unavailable")
        policies = list(plans(s, defaults))
        coverage.append([ab, s["fips"], s["name"], len(places),
                         len(districts.get("lower", {})), len(districts.get("upper", {})),
                         5 - len(missing), "|".join(missing),
                         "|".join(k for k, *_ in policies if k not in ["baseline", *SCENARIOS])])
        for key, name, scenario, bill in policies:
            source = data[name]
            rid = docs[ab, name][0]
            v.equal(source.rows(v.BASE), current.rows(v.BASE), f"{ab} baseline")
            v.equal(source.rows(BASE_COUNTY), places, f"{ab} county baselines")
            def add(table, area, chamber, item):
                pointer, q = item
                row = [ab, s["fips"], chamber, area, key, bill,
                       "increment_vs_baseline" if scenario else "current_law_total",
                       "housing_units_authorized", 2027, 2031, "typical", rid, pointer]
                tables[table].append(row + [q[k] for k in TABLES[table]])
            add("state", s["fips"], "", source.state(scenario) if scenario else source.rows(v.BASE)[None])
            for geo in places:
                v.require(geo.startswith(s["fips"]) and len(geo) == 5 and geo.isdigit(), f"bad GEOID {geo}")
                add("county", geo, "", source.county(geo, scenario))
            for level, ch in chambers.items():
                v.equal(source.district(ch), districts[level], f"{ab} district baselines")
                rows = source.district(ch, scenario)
                v.equal(set(rows), set(districts[level]), f"{ab} {ch} {key} coverage")
                for area, item in rows.items():
                    add("district", area, level, item)
    return tables, coverage


def audit(folder, states, defaults, docs, sizes):
    """Second pass uses original index strings and names directly, independent of Figures."""
    positions = {}
    cells = Counter()
    for table, fields in TABLES.items():
        seen = set()
        with (folder / f"{table}.csv").open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                ab, key, area, level = (row[k] for k in ("state", "scenario", "area_id", "chamber"))
                ident = (ab, key, level, area)
                v.require(ident not in seen, f"duplicate {ident}")
                seen.add(ident)
                _, run, scenario, alias = next(p for p in plans(states[ab], defaults) if p[0] == key)
                rid, groups = docs[ab, run]
                v.equal((row["run_id"], row["pa_bill"], row["state_fips"]),
                        (rid, alias, states[ab]["fips"]), str(ident))
                pointer = row["full_run_pointer"]
                pattern = re.sub(r"/[0-9]+(?=/)", "/*", pointer)
                g = groups[pattern]
                v.equal(g["quantiles"], fields, pointer)
                if table == "state":
                    v.equal((area, level), (states[ab]["fips"], ""), pointer)
                    expected = (v.BASE if not scenario else
                                v.ALL_TYPES + "/increment_vs_baseline/five_year_total"
                                if scenario == "adu_all_types" else v.SCENARIOS)
                    label = scenario
                elif table == "county":
                    expected = (BASE_COUNTY if not scenario else
                                v.ALL_TYPES + "/counties/*/five_year_total"
                                if scenario == "adu_all_types" else "/scenarios/*/counties/*/five_year_total")
                    label = f"{scenario}/{area}" if expected.startswith("/scenarios") else area
                else:
                    expected = f"/district_increments/{level}/*/" + (
                        f"homes_added_five_year/{scenario}/homes_added_five_year" if scenario
                        else "baseline_homes_permitted_five_year")
                    label = area
                v.equal(pattern, expected, str(ident))
                values = g["values"]
                if "*" in pattern:
                    if (rid, pattern) not in positions:
                        positions[rid, pattern] = v.unique((x, i) for i, x in enumerate(g["index"]))
                    idx = "/".join(re.findall(r"/([0-9]+)(?=/)", pointer))
                    pos = positions[rid, pattern][idx]
                    v.equal(g["name"][pos], label, str(ident))
                    values = values[pos]
                v.equal([row[k] for k in fields], list(map(str, values)), str(ident))
                cells[table] += len(values)
        v.equal(len(seen), sizes[table], table)
    return dict(cells)


def write_csv(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def rebuild(root, folder):
    states, defaults, runs, docs, hashes = inputs(root)
    tables, coverage = translate(states, defaults, docs)
    folder.mkdir(parents=True, exist_ok=False)
    sizes = {k: len(rows) for k, rows in tables.items()}
    for k, rows in tables.items():
        write_csv(folder / f"{k}.csv", COLUMNS + TABLES[k], rows)
    write_csv(folder / "coverage.csv", COVERAGE, coverage)
    (folder / "runs.json").write_bytes(serialize(runs))
    cells = audit(folder, states, defaults, docs, sizes)
    result = {"scope": "Published typical economy quantiles, 2027–2031. No model rerun.",
              "jurisdictions": len(states), "runs": len(runs), "counties": sum(r[3] for r in coverage),
              "legislative_districts": sum(r[4]+r[5] for r in coverage),
              "available_benchmarks": sum(r[6] for r in coverage), "unavailable_benchmarks": GAPS,
              "rows": sizes, "matched_quantiles": cells, "differences": 0,
              "input_sha256": hashes, "output_sha256": {
                  name: sha256((folder / name).read_bytes()).hexdigest() for name in FILES[:-1]}}
    (folder / "summary.json").write_bytes(serialize(result))
    return result


def check(root, folder):
    with TemporaryDirectory() as tmp:
        replay = Path(tmp) / "rebuilt"
        summary = rebuild(root, replay)
        for name in FILES:
            v.require((folder / name).read_bytes() == (replay / name).read_bytes(), f"difference in {name}")
        return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="create a new directory")
    mode.add_argument("--check", type=Path, help="rebuild in temporary storage and compare every file")
    args = parser.parse_args()
    try:
        result = check(args.root, args.check) if args.check else rebuild(args.root, args.out)
    except (ValueError, TypeError, KeyError, IndexError, OSError, StopIteration) as error:
        print(f"FAIL  {error}", file=sys.stderr)
        return 1
    print("PASS ", json.dumps({k: v for k, v in result.items() if not k.endswith("sha256")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
