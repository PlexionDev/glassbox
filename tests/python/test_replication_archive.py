"""The replication archive, the offline rebuild of a state and the citable dataset (tools/replication_archive.py; D-536).

Fast checks read committed files only. The rebuild check builds the archive's tables into a temporary folder and remakes
two states' published runs from it alone (Wyoming and Delaware, about half a minute each), comparing every quantile with
the committed quantile files; it runs when this machine holds the published input tables (data/processed matching the
committed record) and says why it skips otherwise. No network.
"""

import csv
import hashlib
import io
import json
import os
import re
import subprocess
from pathlib import Path

import polars as pl
import pytest
import yaml

from pipeline.run import built_from_fixtures
from tools import replication_archive as R

ROOT = Path(__file__).resolve().parents[2]
_RULES = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())
BANNED = re.compile("|".join(_RULES["banned_copy_patterns"] + _RULES["strategy_patterns"]), re.I)  # R19 and R13 lists
DOCS = [R.README, R.DICTIONARY, R.CITATION]


def _record_matches_local_tables() -> bool:
    rec = json.loads(R.RECORD.read_text())
    return all((R.DATA / t["file"]).exists() and R.sha256(R.DATA / t["file"]) == t["sha256"] for t in rec["tables"])


def test_register_names_sources_terms_and_a_fetch_command_for_every_table():
    reg = R.register()
    known = {s["id"] for s in yaml.safe_load(R.SOURCES.read_text())["sources"]} | {"fed_h15_treasury", "glassbox_provenance"}
    files = [t["file"] for t in reg["tables"]]
    assert len(files) == len(set(files)) and len(files) >= 25
    for t in reg["tables"]:
        assert t["sources"] and set(t["sources"]) <= known, t["file"]
        assert isinstance(t["redistribute"], bool) and t["terms_note"].strip() and t["fetch"].strip(), t["file"]
        assert not t["file"].startswith(("asof", "raw_asof", "partc_parcels")), "no as-of or sealed data in the archive"
    s = reg["sealed_input"]
    assert s["in_archive"] is False and s["input"].startswith("GLASSBOX_ADU_HOLDOUT_FILE") and s["why_sealed"] and s["effect"]


def test_committed_record_matches_the_register_and_the_working_states():
    reg, rec = R.register(), json.loads(R.RECORD.read_text())
    assert rec["version"] == reg["version"] and rec["archive"] == R.archive_name()
    assert [t["file"] for t in rec["tables"]] == [t["file"] for t in reg["tables"] if t["redistribute"]]
    assert all(re.fullmatch(r"[0-9a-f]{64}", t["sha256"]) and t["bytes"] > 0 for t in rec["tables"])
    assert [s["abbr"] for s in rec["states"]] == [s["abbr"] for s in R.states()]
    assert "MT" not in {s["abbr"] for s in rec["states"]} and len(rec["states"]) == 50
    for s in rec["states"]:
        q = R.QUANT / f"{s['abbr'].lower()}.json"
        assert R.sha256(q) == s["quantile_file_sha256"], f"{s['abbr']}: quantile file changed; run make archive"
        assert s["run_id"] == json.loads(q.read_text())["run"]["run_id"]
    assert rec["sealed_input"] == reg["sealed_input"]


def test_csv_matches_the_committed_record_and_covers_every_state_and_scenario():
    text = R.csv_text()
    pinned = json.loads(R.RECORD.read_text())["csv"]
    assert hashlib.sha256(text.encode()).hexdigest() == pinned["sha256"], "the citable CSV changed: run make archive"
    rows = list(csv.DictReader(io.StringIO(text)))
    assert len(rows) == pinned["rows"]
    by_state: dict[str, list[dict]] = {}
    for r in rows:
        by_state.setdefault(r["state_abbr"], []).append(r)
    assert set(by_state) == {s["abbr"] for s in R.states()} and "MT" not in by_state
    base = ["current_law", "adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark"]
    for st, rs in by_state.items():
        ids = [r["scenario_id"] for r in rs]
        assert ids[:6] == base, st
        assert ids[6:] in ([], ["fee_companion_documented_fees"])
    for r in rows:
        if r["status"] == "figure":
            p10, p50, p90 = int(r["p10"]), int(r["p50"]), int(r["p90"])
            assert p10 <= p50 <= p90
        else:
            assert r["scenario_id"] == "tod_benchmark" and r["p50"] == "" and r["status"].startswith("no figure")


def test_csv_figures_equal_the_published_quantiles():
    for r in csv.DictReader(io.StringIO(R.csv_text())):
        if r["status"] != "figure":
            continue
        figs = json.loads((ROOT / r["figure_source"]).read_text())["figures"]
        if r["scenario_id"] == "current_law":
            g = figs["/baseline/five_year_total"]
            q = dict(zip(g["quantiles"], g["values"]))
        else:
            g = figs["/scenarios/*/increment_vs_baseline/five_year_total"]
            q = dict(zip(g["quantiles"], g["values"][g["name"].index(r["scenario_id"])]))
        assert (int(r["p10"]), int(r["p50"]), int(r["p90"])) == (q["p10"], q["p50"], q["p90"]), (r["state_abbr"], r["scenario_id"])


def test_csv_labels_are_the_published_labels_and_scenarios_stay_out_of_the_headline():
    rules = json.loads(R.DISPLAY_RULES.read_text())["result_labels"]
    for r in csv.DictReader(io.StringIO(R.csv_text())):
        sid = r["scenario_id"]
        if sid == "current_law":
            assert r["label"] == "" and r["scenario_only"] == "no"
        elif sid == "adu_benchmark":
            assert r["label"].startswith("Likely high: in the held-back ADU test, actual permits came in at about 0.69 times the estimate")
            assert r["scenario_only"] == "no"
        else:
            kind = {"missing_middle_benchmark": "missing_middle", "parking_benchmark": "parking", "tod_benchmark": "tod"}.get(sid, "fees")
            assert r["label"] == rules["labels"][kind] and r["scenario_only"] == "yes"
            assert rules["required_words"][kind] in r["label"]


def test_data_dictionary_documents_every_column():
    text = R.DICTIONARY.read_text()
    for c in R.COLUMNS:
        assert f"`{c}`" in text, c
    assert "in four of every five of the model's simulated futures" in text


def test_citation_has_no_doi_and_no_placeholder():
    cff = yaml.safe_load(R.CITATION.read_text())
    assert cff["cff-version"] == "1.2.0" and cff["version"] == R.version() and cff["title"] and cff["authors"]
    assert "doi" not in cff and "identifiers" not in cff and "url" not in cff and "repository-code" not in cff
    assert not re.search(r"placeholder|TBD|XXXX|to be assigned", R.CITATION.read_text(), re.I)


@pytest.mark.parametrize("name", [p.name for p in DOCS] + [R.REGISTER.name, R.CSV_NAME])
def test_wording_rules(name):
    path = next((p for p in DOCS + [R.REGISTER] if p.name == name), None)
    text = path.read_text() if path else R.csv_text()
    assert "—" not in text and "–" not in text, "no em or en dashes"
    hit = BANNED.search(text)
    assert not hit, f"{name}: banned word {hit.group(0)!r}"
    if path != R.REGISTER:
        assert not re.search(r"\b[DER]-\d", text), f"{name}: no decision or experiment codes in documents"


def _fixture_holdout_state(coverage, window):
    if coverage.get("56", 0) >= window:
        return "56"
    assert coverage.get("42", 0) >= window, "the offline hold-out check needs a complete permit history"
    return "42"


def test_fixture_holdout_state_prefers_a_full_wyoming_history():
    assert _fixture_holdout_state({"56": 15, "42": 26}, 15) == "56"
    assert _fixture_holdout_state({"42": 26}, 15) == "42"
    with pytest.raises(AssertionError, match="complete permit history"):
        _fixture_holdout_state({"56": 5, "42": 5}, 15)


def test_a_run_without_the_hold_out_list_stops_and_names_the_input(tmp_path):
    # The test-only CI job runs before make data. Build the normal offline
    # inputs privately in that case, without depending on a previous test.
    data, data_args = R.DATA, []
    if not (data / "permits_county_annual.parquet").is_file():
        data = tmp_path / "fixture-data" / "processed"
        subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.run", "--fixtures", "--data-dir", str(data.parent)],
                       cwd=ROOT, check=True, timeout=600)
        data_args = ["--data-dir", str(data)]
    state = "56"
    if built_from_fixtures("permits_county_annual", data.parent):
        # The committed sample covers PA but omits WY. With a verified
        # fixture, select a state that reaches the same missing-input guard.
        rows = pl.read_parquet(data / "permits_county_annual.parquet", columns=["state_fips", "year"])
        coverage = dict(rows.group_by("state_fips").agg(pl.col("year").n_unique()).iter_rows())
        params = yaml.safe_load((ROOT / "assumptions/baseline.yaml").read_text())["parameters"]
        window = next(p["value"] for p in params if p["id"] == "fit_window_years")
        state = _fixture_holdout_state(coverage, window)
    env = {**os.environ, R.HOLDOUT_ENV: str(tmp_path / "absent.json")}
    r = subprocess.run(["node", "cli/run.ts", "--state", state, *data_args, "--sensitivity", "skip",
                        "--out-dir", str(tmp_path)], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=600)
    assert r.returncode != 0
    assert "ADU uptake hold-out list is missing" in r.stderr and R.HOLDOUT_ENV in r.stderr
    assert not list(tmp_path.glob("run_*.json"))


@pytest.mark.skipif(not _record_matches_local_tables(), reason="this machine's data/processed is not the published input tables "
                    "(a fresh clone has only the extracts of make data); build them or unpack the archive, then rerun")
def test_two_states_rebuild_exactly_from_the_archive_alone(tmp_path):
    dest = R.build(tmp_path / "archive", tar=False, write_record=False)
    assert R.verify(dest, quiet=True) == []
    built = sorted(p.relative_to(dest / "tables").as_posix() for p in (dest / "tables").rglob("*") if p.is_file())
    assert built == sorted(t["file"] for t in R.register()["tables"] if t["redistribute"]), "the archive holds the register's tables only"
    assert (dest / R.CSV_NAME).read_text() == R.csv_text()
    for st in ("wy", "de"):
        assert R.rebuild(st, dest, None, tmp_path / "runs") == 0, f"{st}: not identical to the published quantiles"


def test_verify_catches_a_changed_table(tmp_path):
    rec = json.loads(R.RECORD.read_text())
    small = min(rec["tables"], key=lambda t: t["bytes"])
    (tmp_path / "tables").mkdir()
    p = tmp_path / "tables" / small["file"]
    p.write_bytes(b"not the table")
    (tmp_path / "SHA256SUMS").write_text(f"{R.sha256(p)}  tables/{small['file']}\n")
    probs = R.verify(tmp_path, quiet=True)
    assert probs and "committed record" in probs[0]
