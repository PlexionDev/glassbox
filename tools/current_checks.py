"""Bind the national app release, original state commands and dated forecast log.

Read the released prefix of the append-only log. No future outcome or new policy
case is used here. make validate-current separately regenerates historical runs.
"""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tools import replay_publication
from tools import policy_diagnostics as policy, rebuild_publication as publication, replay_national as replay

ROOT = Path(__file__).resolve().parents[1]
LOG = "validation/forecast_scores.jsonl"
LOG_SHA = "2242bf82f992f704466f15c21cfbcf00e7cc1da85c9478951a4d556259b6ba7b"
HISTORY = "tools/baseline_replay/evidence.json"
POINTER = "/baseline/five_year_total"
YEARS = list(range(2027, 2032))
BUNDLE = ROOT / "app/public/bundles"
require = replay.require


def forecast(ledger, abbr, run, q):
    rows = [r for r in ledger if r["state"] == abbr and r["run_id"] == run and r["year"] is None]
    require(len(rows) == 1, f"{abbr} missing or duplicate dated forecast")
    row = rows[0]
    require(row["pointer"] == POINTER and row["years"] == YEARS and row["due"] == "2032-06"
            and row["fixed"] in ("2026-12-12", "2026-12-13")
            and row["actual"] is None and row["status"] == "waiting"
            and row["forecast_q"] == q, f"{abbr} forecast identity, timing or quantiles differ")
    return row["fixed"]


def compare(original, app, state, data):
    abbr = state["abbr"]
    require(original["run"]["run_id"] == state["run_id"]
            and original["run"]["model_code_sha256"] == app["run"]["model_code_sha256"] == policy.MODEL
            and app["run"]["run_id"] == data["run_id"], f"{abbr} run mismatch")
    require(original["figures"] == app["figures"], f"{abbr} state and website results differ")
    series = original["figures"][POINTER]
    require(series["quantiles"] == [f"p{i:02d}" for i in range(5, 100, 5)]
            and [series["values"][i] for i in (1, 9, 17)] == data["q"]["baseline"],
            f"{abbr} current-law total differs")


def national(root, dest):
    summary = publication.rebuild(root, dest)
    release = "replication/archive_manifest.json"
    manifest = (root / release).read_bytes()
    require(sha256(manifest).hexdigest() == replay.PINNED[release], "Release manifest changed")
    roster = json.loads(manifest)["states"]
    with (root / LOG).open("rb") as stream:
        prefix = b"".join(stream.readline() for _ in range(364))
    require(sha256(prefix).hexdigest() == LOG_SHA, "Released forecast log changed")
    ledger = [json.loads(s) for s in prefix.splitlines()]
    with (dest / "coverage.csv").open(newline="", encoding="utf8") as stream:
        regions = {r["state"]: r for r in csv.DictReader(stream)}
    require(len(regions) == len(roster) == 50 and {s["abbr"] for s in roster} == set(regions)
            and "MT" not in regions, "Wrong publication geography")
    table = {}
    proposals = []
    with (dest / "state.csv").open(newline="", encoding="utf8") as stream:
        for row in csv.DictReader(stream):
            code, key = row["state"], row["scenario"]
            if key in ["baseline", *publication.SCENARIOS, "fees_documented"]:
                entry = table.setdefault(code, {"run_id": row["run_id"], "q": {}})
                require(row["run_id"] == entry["run_id"] and key not in entry["q"], "Mixed or duplicate command")
                entry["q"][key] = [int(row[k]) for k in policy.LEVELS]
            else:
                require(code == "PA" and key == row["pa_bill"] and key in {"hb2185", "hb2186", "sb1346"},
                        "Unknown extra proposal")
                proposals.append(dict(bill=key, run=row["run_id"], q=[int(row[k]) for k in policy.LEVELS]))
    require(len(proposals) == 3, "Missing Pennsylvania proposals")
    for state in roster:
        abbr = state["abbr"]
        code = abbr.lower()
        region = regions[abbr]
        data = table[abbr]
        missing = set(publication.SCENARIOS) - data["q"].keys()
        require(missing == ({"tod"} if abbr in ("CO", "OH") else set()), f"{abbr} benchmark gap")
        original = (root / f"validation/repro/quantiles/{code}.json").read_bytes()
        require(sha256(original).hexdigest() == state["quantile_file_sha256"], f"{abbr} original file changed")
        app = replay.read(root / f"validation/repro/quantiles/app-{code}-current.json")
        compare(json.loads(original), app, state, data)
        fixed = forecast(ledger, abbr, state["run_id"], data["q"]["baseline"])
        answers = replay.read(root / f"app/public/bundles/{code}/answers.json")
        require(answers["state_abbr"] == abbr and answers["forecast_years"] == YEARS
                and answers["data_tier"] in {"T1", "T2", "T3", "T4"}, f"{abbr} context differs")
        data.update(name=region["name"], abbr=abbr, tier=answers["data_tier"],
                    counties=int(region["counties"]), districts=int(region["lower"])+int(region["upper"]),
                    official=state["run_id"], fixed=fixed)
    return dict(proposals=proposals, states=sorted(table.values(), key=lambda r: r["name"]), years=YEARS, due="2032-06",
                matches=summary["matched_quantiles"], benchmarks=summary["available_benchmarks"],
                county_ids=summary["counties"], districts=summary["legislative_districts"],
                hashes=summary["output_sha256"], manifest_sha256=replay.PINNED[release], log_sha256=LOG_SHA)


def historical(root, fresh=None):
    history = replay.read(root / HISTORY)
    require(history["modelSha256"] == replay.MODEL and history["draws"] == 5000, "Historical version differs")
    for path, pin in history["sha256"].items():
        if path in ("assumptions/baseline.yaml", "assumptions/scenarios.yaml", "cli/run.ts",
                    "validation/baseline_range_errors.json"):
            require(replay.digest(root / path) == pin, f"Trend input changed: {path}")
    require({(r["state"], r["cutoff"]) for r in history["rows"]}
            == {(s, y) for s in ("NH", "RI", "PA") for y in range(2014, 2020)}
            and len(history["rows"]) == 18, "Missing or repeated historical window")
    for state in ("PA", "NH"):
        require(history["currentParityOnly"][state]["matchingQuantiles"] == 19, "Incomplete parity")
    if fresh is not None:
        def stable(doc):
            return {**{k: v for k, v in doc.items() if k not in ("sha256", "currentParityOnly")},
                    "currentParityOnly": {s: {k: v for k, v in rec.items() if k != "offlineRun"}
                                          for s, rec in doc["currentParityOnly"].items()}}
        require(stable(fresh) == stable(history), "Recomputed trend or current CLI check differs")
    return history


def area_history(root, coverage, study):
    """Build each local comparison and check both national weighting conventions."""
    path = root / "tools/baseline_replay/national-windows.json"
    require(replay.digest(path) == "a6e16c95c1afbc9694dc72ebe6d4bd58f6167fd179eb6c60fa24a5e252198b84",
            "Historical window comparison changed")
    doc = replay.read(path)
    require(doc["model"] == replay.MODEL[:16] and doc["draws"] == 5000
            and len(doc["rows"]) == 282 and len(doc["coverage"]) == 47, "Unexpected historical inputs")
    eligible = {r["abbr"] for r in coverage["states"]} - {"NC", "MI", "WA"}
    require(set(doc["coverage"]) == eligible, "Unexpected study geography")
    for state in coverage["states"]:
        code = state["abbr"]
        if code not in eligible:
            continue
        area = doc["coverage"][code]
        rows = [r for r in doc["rows"] if r["state"] == code]
        require([r["cutoff"] for r in rows] == list(range(2014, 2020)), "Missing historical period")
        observed = sum(r["actual"] for r in rows)
        def error(key):
            return 100 * sum(abs(r[key] - r["actual"]) for r in rows) / observed
        state["history"] = dict(retained=area["retained"], reference=area["reference"],
                                trend=error("p50"), lastYear=error("lastYear"),
                                inside=sum(r["p10"] <= r["actual"] <= r["p90"] for r in rows),
                                low=sum(r["p50"] < r["actual"] for r in rows), rows=rows)
    local = [s["history"] for s in coverage["states"] if s["abbr"] in eligible]
    all_areas = study["summary"]["all"]
    require(sum(r["inside"] for r in local) == all_areas["inside"]
            and sum(r["low"] for r in local) == all_areas["p50"]["low"], "Historical counts differ")
    for measure, field in (("trend", "p50"), ("lastYear", "lastYear")):
        pooled = 100 * sum(abs(r[field] - r["actual"]) for r in doc["rows"]) / sum(r["actual"] for r in doc["rows"])
        equal = sum(r[measure] for r in local) / len(local)
        require(abs(all_areas[field]["wapePct"] - pooled) < 0.000001 and
                abs(all_areas[field]["equalStateWapePct"] - equal) < 0.000001, "Historical rates differ")


def check(*, write=False, fresh=None):
    history = historical(ROOT, fresh)
    history["scope"] = history["scope"].replace("E-036", "range calibration")
    fees = policy.build(ROOT)
    historical_only = fees["historical_baseline_only"]
    historical_only["note"] = historical_only["note"].replace("E-058", "baseline study")
    require(fees["evidence_limit"]["eligible_episodes"] == 0, "Review updated protocol before publishing")
    with TemporaryDirectory() as tmp:
        tables = Path(tmp) / "tables"
        coverage = national(ROOT, tables)
        study = replay.read(ROOT / "tools/baseline_replay/national-summary.json")
        require(study["counts"]["discrepancies"] == [] and study["summary"]["all"]["n"] == 282
                and study["summary"]["all"]["jurisdictions"] == 47, "National trend evidence changed")
        area_history(ROOT, coverage, study)
        proof = replay_publication.recorded()
        require(proof["table_sha256"] == coverage["hashes"] and proof["table_quantiles"] == coverage["matches"]
                and proof["full_quantiles"] == 204661 and proof["draws_per_command"] == 5000,
                "National comparison differs from app export")
        for r in coverage["states"]:
            result = proof["runs"][r["abbr"].lower()]
            require(result["app_id"] == r["run_id"] and result["command_id"] == r["official"],
                    "Simulation identities differ from publication")
            # The committed extract has a separate command ID. Verify it above,
            # then use the matched website ID wherever we display the same figures.
            fee = fees["states"].get(r["abbr"].lower())
            if fee is not None:
                require(fee["published_run_id"] == r["official"], "Fee run differs from the state command")
                fee["published_run_id"] = r["run_id"]
            del r["official"]
            r["replayed"] = result["matched_quantiles"]
        coverage["full_quantiles"] = proof["full_quantiles"]
        coverage["consistency"] = proof["consistency"]
        bundle = dict(version=2, national=coverage, trend=history, fees=fees, study=study)
        files = {"current_checks.json": (json.dumps(bundle, separators=(",", ":"), allow_nan=False)
                                          + "\n").encode()}
        for name, data in files.items():
            if write:
                (BUNDLE / name).write_bytes(data)
            else:
                require((BUNDLE / name).read_bytes() == data, f"{name} is out of sync")
    print(f'{len(coverage["states"])} commands matched the website and dated log. '
          f'{sum(coverage["matches"].values()):,} published quantiles checked. No outcomes scored.')


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Write the app bundle. Default verifies it.")
    check(write=parser.parse_args().write)
