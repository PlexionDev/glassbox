"""Run the two PA SB 1346 cases offline for the state and counties only.

The published CLI is unchanged. Its district allocation needs a block crosswalk
missing from the extracts. A private copy of the household-age table omits only
the ACS district-by-county records (612 and 622). The CLI then has no district
shares. All ACS county and place records used for the bill's coverage remain.
The model receives --no-long-range and --sensitivity skip to omit ancillary
reports, keeping its production draws. No model cache is used or written.
Only five-year state and county quantiles leave the temporary workspace.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import polars as pl
from polars.testing import assert_frame_equal

from tools import repro_quantiles as Q

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "STATE AND COUNTIES ONLY. Five-year offline comparison. No district estimates or long-range projections."
CASES = {"pa_sb1346": [], "app-pa-sb1346": ["--economy", "typical"]}
EXCLUSIONS = ["4260000:42101", "4261000:42003"]
HEADLINES = {
    "current_law": "/baseline/five_year_total",
    "all_adu_types": "/adu_all_types_scenario/increment_vs_baseline/five_year_total",
    "approval_clock": "/approval_clock_scenario/increment_vs_baseline/five_year_total",
}
COMMAND = "uv run --frozen python -m tools.sb1346_audit"
REPORT_FLAGS = ["--no-long-range", "--sensitivity", "skip"]
# Identical published five-year groups in both references, including all county IDs.
PUBLISHED_GROUPS = "926e484a7b16d1968b797c438e48e48f643af7edc64df74fbc6296ccfa9e0a2b"
# Q.figures_sha256 of each independent 5,000-draw offline run, measured with
# the original CLI and sensitivity panel. Neither digest supplies a model input.
OFFLINE_FIGURES = "80cd9dfb01e63dc09f33a4d775a05a4cf562af767b9fbd77d269338a8176e8f0"


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(source: Path, dest: Path) -> dict:
    """Record the source and derived checksums. Never rewrite the source."""
    provenance = json.loads((source / "provenance.json").read_text())
    require(provenance["mode"] == "fixtures", "Expected the offline extracts")
    require(not (source / "districts").exists(), "Expected fresh offline inputs without a district crosswalk")
    table = "acs5_households_age"
    age = next(s for s in provenance["sources"] if s["table"] == table)
    dest.mkdir(parents=True, exist_ok=False)
    for path in source.glob("*.parquet"):
        shutil.copyfile(path, dest / path.name)
    for s in provenance["sources"]:
        for name, entry in {s["table"]: s, **s.get("extra_tables", {})}.items():
            require(digest(dest / f"{name}.parquet") == entry["output_sha256"], f"Input checksum mismatch for {name}")
    path = dest / f"{table}.parquet"
    before = pl.read_parquet(path)
    removed = {code: before.filter(pl.col("sumlev") == code).height for code in ("612", "622")}
    require(all(removed.values()) and before.height == age["rows"], "Expected both district summary levels")
    kept = before.filter(~pl.col("sumlev").is_in(list(removed)).fill_null(False))
    require(kept.height == before.height - sum(removed.values()), "Unexpected household row count")
    require(kept.filter(pl.col("sumlev") == "050").height > 0, "Missing county records")
    kept.write_parquet(path, compression="snappy")
    assert_frame_equal(kept, pl.read_parquet(path), check_exact=True)
    change = {"table": table, "original_sha256": age["output_sha256"], "original_rows": before.height,
              "omitted_rows_by_summary_level": removed, "subset_sha256": digest(path), "retained_rows": kept.height}
    age.update(rows=kept.height, output_sha256=change["subset_sha256"], geographic_subset=change)
    (dest / "provenance.json").write_text(json.dumps(provenance))
    return change


def argv(label: str) -> list[str]:
    # Fixed arguments, never execute a command read from a reference file.
    return ["node", "cli/run.ts", "--state", "42", *CASES[label], "--exclude-places", ",".join(EXCLUSIONS),
            "--approval-clock", "pa_sb1346", "--adu-headline", "all_types"]


def compare(groups: dict, reference: dict) -> dict:
    target = {p: v for p, v in reference.items() if not p.startswith("/district_increments/")}
    payload = json.dumps(target, sort_keys=True, separators=(",", ":")).encode()
    require(hashlib.sha256(payload).hexdigest() == PUBLISHED_GROUPS, "Published reference changed")
    require(groups.keys() == target.keys(), "Unexpected or missing state/county five-year groups")
    for p, rows in groups.items():
        for key in ("index", "name", "quantiles"):
            require(rows.get(key) == target[p].get(key), f"Different identifiers or quantiles for {p}")
    new, published = Q.ungroup(groups), Q.ungroup(target)
    require(new.keys() == published.keys(), "Missing or extra five-year figures")
    counts = {k: {"identical": 0, "different": 0} for k in ("state", "county")}
    changes = []
    for path, expected in published.items():
        actual = new[path]
        require(actual.keys() == expected.keys(), f"Missing quantiles at {path}")
        require(not path.startswith("/baseline/") or actual == expected, f"Current law changed at {path}")
        level = "county" if "/counties/" in path else "state"
        for q, original in expected.items():
            value = actual[q]
            counts[level]["identical" if value == original else "different"] += 1
            if value != original:
                changes.append({"pointer": path, "quantile": q, "published": original, "offline": value, "delta": value - original})
    headlines = {name: {q: {"published": published[p][q], "offline": new[p][q]} for q in ("p10", "p50", "p90")}
                 for name, p in HEADLINES.items()}
    return {"counts": counts, "headlines": headlines, "differences": changes}


def extract(label: str, result: dict, change: dict) -> dict:
    ref = Q.load(label)
    rep, run = result["reproduce"], ref["run"]
    require(run["label"] == label and run["offline_command"] == Q.OFFLINE_PREFIX + " ".join(argv(label)),
            "Published command changed")
    require(result["state_fips"] == "42" and rep["data_mode"] == "fixtures" and rep["settings"]["status"] == "production",
            "Unexpected state, inputs or overrides")
    require(rep["model_code_sha256"] == run["model_code_sha256"] and result["run_id"] != run["run_id"],
            "Model or run identity mismatch")
    require(any(s["source"] == "census_acs5_households" and s["table_sha256"] == change["subset_sha256"]
                for s in rep["data_versions"]), "CLI did not use the scoped household table")
    excluded = result["excluded_places"]
    require(excluded["places"] == EXCLUSIONS and {"adu_all_types", "approval_clock_scenario"} <= set(excluded["applies_to"]),
            "Both city exclusions must apply to the ADUs and approval clock")
    require(excluded["counties"]["42101"]["lots_reached"] == 0 and
            0 < excluded["counties"]["42003"]["lots_reached"] < 1, "Unexpected city coverage")
    require(result["approval_clock_scenario"]["variant"] == "pa_sb1346", "Wrong clock provision")
    require("district_increments" not in result and "counts" not in result["long_range_context"]
            and not isinstance(result["yearly_outputs"]["districts"], dict)
            and not any(result["demographics"]["district_pyramids"][c] for c in ("lower", "upper")), "Unexpected district output")
    require(result["yearly_outputs"]["checks"]["pass"] and result["napkin_check"]["ok"], "Yearly or pace check failed")
    figures = Q.grouped(result)
    measured = Q.figures_sha256(result)
    require(measured == OFFLINE_FIGURES, f"{label} changed from the measured state and county results")
    return {"scope": SCOPE, "published_reference": label, "published_run_id": run["run_id"],
            "published_reference_sha256": digest(Q.OUT / f"{label}.json"), "offline_run_id": result["run_id"],
            "model_code_sha256": rep["model_code_sha256"], "reproduce": COMMAND, "household_table": change,
            "model_arguments_on_subset": [*argv(label)[2:], *REPORT_FLAGS],
            "offline_figures_sha256": measured,
            "forecast_years": result["forecast_years"], "excluded_places": excluded,
            "reading": "Additional permitted homes over current law. ADUs and the 14-day approval clock are separate. Do not add them. "
                       "The ADU estimate may run high. The extracts omit some out-of-state reference data and reform estimates can differ.",
            "comparison": "All five-year state and county quantiles in the published record. Delta equals offline minus published.",
            **compare(figures, ref["figures"]), "offline_figures": figures}


def run(out: Path) -> list[dict]:
    pin = json.loads((ROOT / "packages" / "law" / "model-pin.json").read_text())
    require(digest(ROOT / "cli/run.ts")[:16] == pin["cli_run_sha256"], "CLI differs from the law package pin")
    require(not any(s["fips"] == "42" for s in json.loads((ROOT / "validation/no_inspection.json").read_text())["states"]),
            "Pennsylvania is masked")
    env = {**os.environ, "GLASSBOX_OFFLINE": "1"}
    require(not any(k.startswith("GLASSBOX_") and k not in ("GLASSBOX_OFFLINE", "GLASSBOX_STACK") and v
                    for k, v in env.items()), "Run this audit without Glassbox environment overrides")
    reports = []
    print(SCOPE, flush=True)
    with tempfile.TemporaryDirectory(prefix="sb1346-") as tmp:
        base = Path(tmp)
        subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(base / "source")],
                       cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
        change = prepare(base / "source/processed", base / "data/processed")
        for label in CASES:
            print(f"Running {label} with Philadelphia and Pittsburgh excluded.", flush=True)
            work = base / label
            cmd = ["node", "--import", "./tests/model/no-network.ts", *argv(label)[1:], *REPORT_FLAGS,
                   "--data-dir", str(base / "data/processed"), "--out-dir", str(work)]
            subprocess.run(cmd, cwd=ROOT, env=env, check=True, stdout=subprocess.DEVNULL)
            result = json.loads((work / "run_42.json").read_text())
            reports.append(extract(label, result, change))
    require(reports[0]["offline_run_id"] != reports[1]["offline_run_id"], "Expected distinct run IDs")
    require(reports[0]["offline_figures"] == reports[1]["offline_figures"], "App and document five-year figures differ")
    require(not out.resolve().is_relative_to((ROOT / "validation").resolve()), "Keep audit outputs outside validation")
    out.mkdir(exist_ok=True, parents=True)
    print("Both runs match the measured offline comparison. Reform figures differ from the published results.")
    print("ADUs may run high. The approval clock is a separate estimate. Do not add the two.")
    for report in reports:
        path = out / (report["published_reference"] + ".json")
        path.write_text(json.dumps(report, indent=2) + "\n")
        print(f"{path}  {report['counts']}")
        for name, quantiles in report["headlines"].items():
            print(f"  {name} P10 / P50 / P90   " + "   ".join(
                kind + " " + " / ".join(str(pair[kind]) for pair in quantiles.values()) for kind in ("published", "offline")))
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=SCOPE)
    parser.add_argument("--out-dir", type=Path, default=Path("outputs/state-and-counties-only"))
    run(parser.parse_args().out_dir)
