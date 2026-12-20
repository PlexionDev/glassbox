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
        bundle = dict(version=1, national=coverage, trend=history, fees=fees)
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
