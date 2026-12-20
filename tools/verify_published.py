"""Check the published typical-economy app figures against the saved five-year quantiles.

Inputs are the named files from the publication configuration, run records and bundles.
Join by scenario, county GEOID or chamber and district ID before checking the full-run
pointer and values. This checks the transcription of results without running the model.
Output is a summary or a JSON receipt. All reads are local and selected by name.
"""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PINS = Path(__file__).with_name("published_checksums.json")
CONFIG = "app/bundles.config.json"
RECORDS = "validation/app_run_records.json"
HEADLINE = ["p10", "p50", "p90"]
FULL = [f"p{i:02d}" for i in range(5, 100, 5)]
BASE = "/baseline/five_year_total"
SCENARIOS = "/scenarios/*/increment_vs_baseline/five_year_total"
ALL_TYPES = "/adu_all_types_scenario"
COMPONENTS = {
    "adu_detached": "detached",
    "adu_garage_conversion": "garage_conversion",
    "adu_interior_conversion": "interior_conversion_or_junior_adu",
    "adu_attached_addition": "attached_addition",
}
CHAMBERS = {"house": "lower", "senate": "upper"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def equal(actual, expected, where):
    if type(actual) is not type(expected) or actual != expected:
        if isinstance(actual, set) and isinstance(expected, set):
            raise ValueError(f"{where} missing {sorted(expected-actual)[:4]}, extra {sorted(actual-expected)[:4]}")
        raise ValueError(f"{where} expected {str(expected)[:160]}, got {str(actual)[:160]}")


def unique(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, f"duplicate key {key}")
        out[key] = value
    return out


def by_id(rows, field="id"):
    return unique((row[field], row) for row in rows)


def read_inputs(root, hashes):
    pins = json.loads(PINS.read_bytes(), object_pairs_hook=unique)

    def read(path, *, pinned=False):
        # A file name supplied by a bundle is never followed, even for a local read.
        file = root / path
        require(file.resolve() == file, f"unexpected link at {path}")
        data = file.read_bytes()
        hashes[path] = sha256(data).hexdigest()
        if pinned:
            equal(hashes[path], pins[path], f"{path} SHA-256")
        try:
            return json.loads(data, object_pairs_hook=unique)
        except ValueError as exc:
            raise ValueError(f"{path} invalid JSON ({exc})") from exc

    return read


def triplet(q):
    return [q[key] for key in HEADLINE]


def numbers(values, expected, where):
    require(isinstance(values, list) and all(type(v) is int for v in values),
            f"{where} missing or non-integer quantile")
    equal(values, expected, where)


def summary(obj, q, where, *, full=False):
    numbers(triplet(obj), triplet(q), where)
    if full:
        equal(set(obj["quantiles"]), set(FULL), f"{where} quantile keys")
        numbers([obj["quantiles"][k] for k in FULL], list(q.values()), f"{where} P05–P95")


def receipt(row, run, source, where):
    pointer, q = source
    equal(row["run"], run, f"{where} run")
    equal(row["ptr"], pointer, f"{where} pointer")
    numbers(row["q"], triplet(q), where)


class Figures:
    """Read the quantile file by name. Its 'index' gives the original pointer, not a row rank."""

    def __init__(self, groups):
        self.groups = groups
        self.cache = {}

    def rows(self, pattern):
        if pattern in self.cache:
            return self.cache[pattern]
        group = self.groups[pattern]
        keys = group["quantiles"]
        expected = HEADLINE if "/counties/" in pattern or pattern.startswith("/district_increments/") else FULL
        equal(keys, expected, pattern)
        if "*" in pattern:
            rows = zip(group["name"], group["index"], group["values"], strict=True)
        else:
            rows = [(None, "", group["values"])]
        out = {}
        seen = set()
        for name, index, vals in rows:
            require(index not in seen and name not in out, f"duplicate row {pattern} {name}")
            seen.add(index)
            ptr = pattern
            for part in index.split("/") if index else []:
                require(part.isdigit(), f"bad index {index}")
                ptr = ptr.replace("*", part, 1)
            require("*" not in ptr, f"incomplete pointer {ptr}")
            numbers(vals, sorted(vals), ptr)
            out[name] = (ptr, dict(zip(keys, vals, strict=True)))
        self.cache[pattern] = out
        return out

    def state(self, scenario):
        if scenario == "adu_all_types":
            return self.rows(ALL_TYPES + "/increment_vs_baseline/five_year_total")[None]
        return self.rows(SCENARIOS).get(scenario)

    def county(self, geoid, scenario=None):
        if not scenario:
            return self.rows("/baseline/counties/*/five_year_total")[geoid]
        if scenario == "adu_all_types":
            return self.rows(ALL_TYPES + "/counties/*/five_year_total")[geoid]
        return self.rows("/scenarios/*/counties/*/five_year_total")[f"{scenario}/{geoid}"]

    def district(self, chamber, scenario=None):
        pattern = f"/district_increments/{CHAMBERS[chamber]}/*/"
        if scenario:
            return self.rows(pattern + f"homes_added_five_year/{scenario}/homes_added_five_year")
        return self.rows(pattern + "baseline_homes_permitted_five_year")


def load_runs(s, answers, panel, panel_name, read, records):
    code = s["abbr"].lower()
    equal(set(answers["runs"]), set(s["runs"]), "answer runs")
    equal(set(panel["runs"]), set(s["runs"]), "panel runs")
    runs = {}
    for name in s["runs"]:
        label = f"app-{code}-{name}"
        path = f"outputs/app-runs/{code}-{name}/run_{s['fips']}.json"
        record = records[path]
        doc = read(f"validation/repro/quantiles/{label}.json", pinned=True)
        meta = doc["run"]
        equal(meta["label"], label, "run label")
        equal(meta["record"], f"{RECORDS} ({path})", label)
        equal(meta["full_run_sha256"], record["sha256"], label)
        equal(meta["full_run_bytes"], record["bytes"], label)
        equal(meta["run_id"], record["run_id"], label)
        for key in ("command", "model_code_sha256", "data_mode"):
            equal(meta[key], record["reproduce"][key], f"{label} {key}")
        for filename, ref, field in [("answers.json", answers["runs"][name], "run_json_sha256"),
                                     (panel_name, panel["runs"][name], "sha256")]:
            require(f"bundles/{code}/{filename}#/runs/{name}" in record["named_by"], f"{label} {filename} link")
            equal(ref["run_id"], record["run_id"], f"{filename} {name} run ID")
            equal(ref[field], record["sha256"], f"{filename} {name} full run SHA-256")
            equal(ref["command"], meta["command"], f"{filename} {name} command")
        panel_ref = panel["runs"][name]
        equal(panel_ref["path"], path.removeprefix("outputs/") if panel_name == "workspace.json" else path,
              f"{panel_name} {name} path")
        equal(panel_ref.get("model_code_sha256", panel.get("model_code_sha256")), meta["model_code_sha256"],
              f"{panel_name} {name} model")
        for key, value in record["reproduce"].items():
            equal(answers["runs"][name][key], value, f"answers {name} {key}")
        runs[name] = Figures(doc["figures"])
    return runs


def statewide(s, defaults, answers, runs, counts, gaps):
    choices = by_id(s.get("choices", defaults))
    actual = by_id(answers["choices"])
    equal(set(actual), set(choices), "choices")
    summary(answers["context"]["baseline_five_year"], runs["current"].rows(BASE)[None][1],
            "state baseline", full=True)
    counts["baselines"] += 1
    available = {}
    for key, spec in choices.items():
        a = actual[key]
        for field in ("run", "scenario", "kind", "label"):
            equal(a[field], spec[field], f"choice {key} {field}")
        run = runs[spec["run"]]
        source = run.state(spec["scenario"])
        if source is None:
            require(a.get("not_available") and not a["conditions"] and not a["top_counties"],
                    f"{key} must be explicitly unavailable")
            gaps.append(f"{s['abbr']}/{key}")
            continue
        require(not a.get("not_available"), f"{key} unexpectedly unavailable")
        t = a["conditions"]["typical"]
        summary(t["baseline_five_year"], run.rows(BASE)[None][1], f"{key} baseline", full=True)
        summary(t["five_year"], source[1], f"{key} {source[0]}", full=True)
        counts["state_choices"] += 1
        available[key] = spec
        lines = by_id(a["separate_lines"])
        equal(set(lines), set(spec.get("separate_lines", [])), f"{key} parts")
        for part, line in lines.items():
            ptr = ("/approval_clock_scenario/increment_vs_baseline/five_year_total" if part == "approval_clock"
                   else f"{ALL_TYPES}/parts_on_shared_lots/{COMPONENTS[part]}/five_year_total")
            summary(line["five_year"], run.rows(ptr)[None][1], f"{key} {part}", full=True)
            counts["separate_lines"] += 1
    return available


def counties(panel, workspace, answers, runs, choices, counts):
    current = runs["current"]
    if workspace:
        rows = panel["counties"]
        state = panel["state"]
        prefix = "/economy_conditions/conditions/typical"
        source = (prefix + "/baseline_five_year", current.rows(BASE)[None][1])
        receipt(state["current"]["five_year"]["typical"], "current", source, "workspace current law")
        equal(set(state["policy"]), set(choices), "workspace state choices")
        for key, spec in choices.items():
            scenario = spec["scenario"]
            source = (prefix + "/increments_five_year/" + scenario, runs[spec["run"]].state(scenario)[1])
            receipt(state["policy"][key]["added_five_year"]["typical"], spec["run"], source, key)
    else:
        equal(panel["fips"], answers["state_fips"], "state panel FIPS")
        equal(panel["abbr"], answers["state_abbr"], "state panel abbreviation")
        base = panel["baseline"]
        equal(base["years"], answers["forecast_years"], "state panel period")
        rows = by_id(base["counties"], "geoid")
        receipt(base["state"]["five_year"], "current", current.rows(BASE)[None], "panel state baseline")
    equal(set(rows), set(current.rows("/baseline/counties/*/five_year_total")), "counties")
    names = unique((row["name"], geo) for geo, row in rows.items())
    for geo, row in rows.items():
        baseline = row["current"] if workspace else row
        receipt(baseline["five_year"], "current", current.county(geo), f"county {geo}")
        counts["county_baselines"] += 1
        if workspace:
            equal(set(row["policy"]), set(choices), f"county {geo} policies")
            for key, spec in choices.items():
                source = runs[spec["run"]].county(geo, spec["scenario"])
                receipt(row["policy"][key]["added_five_year"]["typical"], spec["run"], source, f"{geo} {key}")
                counts["workspace_county_rows"] += 1
    for a in answers["choices"]:
        if a["id"] not in choices:
            continue
        # The app sorts by median, retaining the full run's county order on ties.
        run = runs[a["run"]]
        medians = {geo: run.county(geo, a["scenario"])[1]["p50"]
                   for geo in current.rows("/baseline/counties/*/five_year_total")}
        ranked = sorted(medians, key=medians.get, reverse=True)[:5]
        equal([names[x["name"]] for x in a["top_counties"]], ranked, f"{a['id']} top counties")
        for name, row in by_id(a["top_counties"], "name").items():
            _, q = runs[a["run"]].county(names[name], a["scenario"])
            summary(row["five_year"], q, f"{a['id']} {name}")
            counts["top_county_rows"] += 1


def districts(s, answers, runs, choices, workspace, folder, read, counts):
    config = s["districts"]
    manifest = read(folder + "/manifest.json")
    draws = read(folder + "/draws.json")
    districts_list = read(folder + "/districts.json")
    base = answers["runs"][config["run"]]
    equal(manifest["run_id"], base["run_id"], "manifest run ID")
    equal(manifest["model_version"], base["model_code_sha256"], "manifest model")
    equal(manifest["state_fips"], s["fips"], "manifest state")
    equal(manifest["fixture"], False, "manifest fixture")
    for name in ("draws", "districts"):
        equal(manifest["files"][name], name + ".json", "manifest file")
    equal(draws["mode"], "summaries", "district format")
    scenarios = by_id(manifest["scenarios"])
    ids = [v["choice"] for v in config["scenarios"] if v["choice"] in choices]
    equal(set(scenarios), set(ids), "manifest choices")
    equal(set(draws["state_total"]), set(ids), "draws state totals")
    run_ids = []
    for key in ids:
        spec = choices[key]
        run = answers["runs"][spec["run"]]
        if run["run_id"] not in run_ids:
            run_ids.append(run["run_id"])
        equal(scenarios[key]["label"], spec["label"], f"manifest {key} label")
        for field in ("run_id", "command"):
            equal(scenarios[key][field], run[field], f"manifest {key} {field}")
        q = runs[spec["run"]].state(spec["scenario"])[1]
        summary(draws["state_total"][key], q, f"draws state {key}")
        counts["district_state_totals"] += 1
    # The bundle stores the result of a check. Raw draws are not present here.
    equal(draws["per_draw_check"]["passed"], True, "recorded per-draw check")
    equal(draws["per_draw_check"], {"run_id": ", ".join(run_ids), "passed": True,
                                    "source": "/district_increments/checks/districts_sum_to_state_per_draw"},
          "recorded per-draw check")
    chambers = {ch for ch, level in CHAMBERS.items()
                if f"/district_increments/{level}/*/baseline_homes_permitted_five_year" in runs["current"].groups}
    require(chambers, "no published chamber")
    equal(manifest.get("unicameral", False), len(chambers) == 1, "unicameral")
    equal(set(draws["districts"]), chambers, "chambers")
    equal(set(draws["detail"]), chambers, "detail chambers")
    roster = unique(((row["chamber"], row["district"]), row) for row in districts_list)
    expected = {(ch, ident) for ch in chambers for ident in runs["current"].district(ch)}
    equal(set(roster), expected, "district roster")
    counts["legislatures"] += 1
    counts["districts"] += len(expected)
    if workspace:
        equal(set(workspace["districts"]), chambers, "workspace chambers")
    for ch in sorted(chambers):
        baseline = runs["current"].district(ch)
        values, details = draws["districts"][ch], draws["detail"][ch]
        equal(set(values), set(baseline), f"{ch} districts")
        equal(set(details), set(baseline), f"{ch} detail")
        if workspace:
            equal(set(workspace["districts"][ch]), set(baseline), f"{ch} workspace roster")
        for ident in baseline:
            where = f"{ch} {ident}"
            equal(set(values[ident]), set(ids), f"{where} results")
            equal(set(details[ident]), set(ids), f"{where} sources")
            for key in ids:
                spec = choices[key]
                run = runs[spec["run"]]
                ptr, q = run.district(ch, spec["scenario"])[ident]
                detail = details[ident][key]
                equal(detail["source"], ptr.removesuffix("/homes_added_five_year"), f"{where} {key} pointer")
                summary(values[ident][key], q, f"{where} {key} {ptr}")
                counts["district_rows"] += 1
                require(type(detail["reached"]) is bool, f"{where} {key} reach")
                if not detail["reached"]:
                    equal(triplet(q), [0, 0, 0], f"{where} {key} not reached")
                    counts["district_rows_not_reached"] += 1
                if spec["scenario"] == "adu_all_types":
                    if detail["detached"] is None:
                        require(not detail["reached"], f"{where} {key} missing detached detail")
                        counts["detached_unavailable"] += 1
                    else:
                        summary(detail["detached"], run.district(ch, "adu_benchmark")[ident][1],
                                f"{where} {key} detached")
                        counts["detached_rows"] += 1
            if workspace:
                row = workspace["districts"][ch][ident]
                receipt(row["current"]["five_year"], "current", baseline[ident], where)
                equal(set(row["policy"]), set(choices), f"{where} policies")
                for key, spec in choices.items():
                    item = row["policy"][key]
                    source = runs[spec["run"]].district(ch, spec["scenario"])[ident]
                    receipt(item["added_five_year"]["typical"], spec["run"], source, f"workspace {where} {key}")
                    if key in ids:
                        equal(item["reached"], details[ident][key]["reached"], f"{where} {key} reach")
                    counts["workspace_district_rows"] += 1


def verify(root=ROOT, state=None):
    hashes, counts, gaps, run_ids = {}, Counter(), [], {}
    read = read_inputs(Path(root).resolve(), hashes)
    config = read(CONFIG, pinned=True)
    held = {s["abbr"] for s in config["held_back"]}
    states = by_id([s for s in config["states"] if s["abbr"] not in held], "abbr")
    requested = sorted(states) if state is None else [state.upper()]
    require(all(code in states for code in requested), "state is outside the published set")
    records = by_id(read(RECORDS, pinned=True)["runs"], "path")
    for code in requested:
        s = states[code]
        folder = f"app/public/bundles/{code.lower()}"
        try:
            answers = read(folder + "/answers.json")
            equal(answers["fixture"], False, "fixture")
            equal(answers["state_abbr"], code, "abbreviation")
            equal(answers["state_fips"], s["fips"], "state FIPS")
            equal(answers["forecast_years"], list(range(2027, 2032)), "period")
            # The run records identify which panel supplies the county current-law rows.
            path = f"outputs/app-runs/{code.lower()}-current/run_{s['fips']}.json"
            workspace = f"bundles/{code.lower()}/workspace.json#/runs/current" in records[path]["named_by"]
            panel_name = "workspace.json" if workspace else "state_panel.json"
            panel = read(f"{folder}/{panel_name}")
            runs = load_runs(s, answers, panel, panel_name, read, records)
            run_ids[code] = {name: data["run_id"] for name, data in answers["runs"].items()}
            counts["runs"] += len(runs)
            choices = statewide(s, config["default_choices"], answers, runs, counts, gaps)
            counties(panel, workspace, answers, runs, choices, counts)
            equal(answers.get("districts"), "districts" if "districts" in s else None, "district link")
            if "districts" in s:
                districts(s, answers, runs, choices, panel if workspace else None,
                          folder + "/districts", read, counts)
            counts["jurisdictions"] += 1
        except (KeyError, ValueError, TypeError, IndexError, AttributeError, OSError) as exc:
            raise ValueError(f"{code} {exc}") from exc
    counts["unavailable_choices"] = len(gaps)
    fingerprint = sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"status": "PASS", "scope": "published five-year figures under a typical economy, no model rerun",
            "counts": dict(counts), "unavailable": gaps, "run_ids": run_ids,
            "inputs_sha256": fingerprint, "file_sha256": hashes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", help="published two-letter abbreviation, e.g. WY (default all)")
    parser.add_argument("--root", default=ROOT, type=Path, help="repository root")
    parser.add_argument("--json", action="store_true", help="include run IDs and per-file SHA-256")
    args = parser.parse_args()
    try:
        result = verify(args.root, args.state)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if args.json:
            print(json.dumps({"status": "FAIL", "error": str(exc)}))
        else:
            print(f"FAIL  {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print("PASS ", result["scope"])
        for key, value in sorted(result["counts"].items()):
            print(f"  {key:30} {value}")
        if result["unavailable"]:
            print("  Unavailable   ", ", ".join(result["unavailable"]))
        print("  Input list SHA-256  ", result["inputs_sha256"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
