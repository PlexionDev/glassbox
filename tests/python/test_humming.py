"""Humming report (D-143): `make humming` runs and its JSON schema stays stable."""

import json
import subprocess
from pathlib import Path

import pytest

from pipeline import humming

ROOT = Path(__file__).resolve().parents[2]
STATUSES = {"met", "not met", "not yet measurable"}
CRITERION_KEYS = {"id", "name", "target", "status", "summary"}
C1_ROW_KEYS = {"level", "horizon", "breakdown", "source", "n_obs", "n_independent_cases", "n_folds", "coverage_80", "ci95_80", "coverage_50", "ci95_50",
               "median_width_abs", "median_width_rel", "gating", "gating_50", "note", "status_80", "gap_80", "status_50", "gap_50"}


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    out = tmp_path_factory.mktemp("humming")
    subprocess.run(["make", "-s", "humming", f"HUMMING_DIR={out}"], cwd=ROOT, check=True, capture_output=True, text=True)
    return out


def test_make_humming_writes_every_output(made):
    for f in ("humming.json", "HUMMING.md", "humming/calibration.svg", "humming/pit.svg"):
        assert (made / f).stat().st_size > 0, f
    assert (made / "humming/calibration.svg").read_text().startswith("<svg")


def test_schema_is_stable(made):
    doc = json.loads((made / "humming.json").read_text())
    assert set(doc) == {"description", "decision", "statuses", "criteria", "summary", "inputs"}
    assert doc["decision"] == "D-143" and set(doc["statuses"]) == STATUSES
    crits = doc["criteria"]
    assert [c["id"] for c in crits] == list(range(1, 9))
    assert [c["name"] for c in crits] == ["Calibration", "Sharpness", "Skill", "Bias", "Reform effects", "Blind tests", "Robustness", "Levers"]
    for c in crits:
        assert CRITERION_KEYS <= set(c) and c["status"] in STATUSES
    assert sum(doc["summary"].values()) == 8
    c1 = crits[0]
    assert {"definitions", "rows", "retrocast_cases", "plot_files", "plot_data", "not_yet_measurable"} <= set(c1)
    for r in c1["rows"]:
        assert set(r) == C1_ROW_KEYS
        assert r["status_80"] in STATUSES and r["status_50"] in STATUSES
    levels = {r["level"] for r in c1["rows"]}
    assert {"county", "state", "city", "held-out state", "retrocast (tuning)", "retrocast (fresh)", "locked test set"} <= levels
    locked = [r for r in c1["rows"] if r["level"] == "locked test set"]
    assert locked and locked[0]["breakdown"] == "locked test set: not yet scored (D-057, D-082)" and locked[0]["coverage_80"] is None
    for p in c1["plot_data"].values():
        assert len(p["coverage"]) == 9 and len(p["ci95"]) == 9 and len(p["pit_hist"]) == 10 and sum(p["pit_hist"]) == p["n"]
    for c in crits[1:]:
        assert any(k in c for k in ("parts", "cases", "levers"))


def test_band_status_and_roll_up():
    assert humming.band_status(0.72, 0.7, 0.9) == ("met", 0.0)
    assert humming.band_status(0.6, 0.7, 0.9) == ("not met", -0.1)
    assert humming.band_status(None, 0.7, 0.9)[0] == "not yet measurable"
    assert humming.roll_up(["met", "not yet measurable"]) == "not yet measurable"
    assert humming.roll_up(["met", "not met", "not yet measurable"]) == "not met"
    assert humming.roll_up(["met", "reported"]) == "met"


def test_cluster_bootstrap_is_seeded_and_brackets_the_ratio():
    clusters = [[10, 8], [10, 7], [10, 9], [10, 6], [10, 8]]
    a = humming.cluster_ci(clusters, [1], "t", reps=500)
    assert a == humming.cluster_ci(clusters, [1], "t", reps=500)
    assert a[0][0] <= 0.76 <= a[0][1]


def test_quantile_and_bias_bounds():
    assert humming._q([0.0, 1.0, 2.0, 3.0], 0.5) == pytest.approx(1.5)
    assert humming.in_bias(0.09) and not humming.in_bias(0.1) and humming.in_bias(-0.1) and not humming.in_bias(-0.11)


def test_levers_rule_reads_every_named_file():
    c8 = humming.criterion_8()
    files = {r["file"] for r in c8["levers"]}
    assert len(files) == sum(len(v) for v in humming.P1_LEVERS.values())
    for r in c8["levers"]:
        ok = r["out_of_sample"] == "passed" or (r["evidence_grade"] == "limited" and r["bias_direction"] in ("over", "under"))
        assert (r["status"] == "met") == ok


def test_city_and_tuning_retrocast_50_are_measured_and_not_gating(made):
    """E-108 (D-146): 50% coverage for the city back-test and the tuning retrocasts comes from saved quantiles and does
    not gate; fresh cases and the locked set stay not yet scored."""
    rows = json.loads((made / "humming.json").read_text())["criteria"][0]["rows"]
    city = next(r for r in rows if r["level"] == "city")
    assert city["coverage_50"] is not None and city["gating"] and not city["gating_50"]
    tuning = [r for r in rows if r["level"] == "retrocast (tuning)"]
    assert tuning and all(r["coverage_50"] is not None and not r["gating"] for r in tuning)
    for lvl in ("retrocast (fresh)", "locked test set"):
        r = next(x for x in rows if x["level"] == lvl)
        assert r["status_80"] == r["status_50"] == "not yet measurable"


def test_skill_benchmark_per_level(made):
    """D-146: state level against its best simple benchmark by data, county level against the 3-year average."""
    c3 = json.loads((made / "humming.json").read_text())["criteria"][2]
    state, county = c3["parts"]
    assert county["benchmark_name"] == "last3"
    every = state["every_benchmark"]
    assert state["benchmark_name"] == min(every, key=lambda b: every[b]["mean_abs_log_error"])
    assert c3["best_benchmark"] == {"state": state["benchmark_name"], "county": "last3"}


def test_retrocast_quantile_files_reproduce_the_registration():
    """E-108: every tuning quantiles.json reproduces its frozen prereg.json p10/p50/p90; none exists for fresh cases."""
    base = ROOT / "validation/retrocasts"
    for case in humming.RETRO:
        q = json.loads((base / case / "quantiles.json").read_text())
        pre = json.loads((base / case / "prereg.json").read_text())
        assert q["all_match"] and q["code_commit"] == pre["code_commit"]
        assert {k: q["forecast"]["quantiles"][k] for k in ("p10", "p50", "p90")} == {k: pre["forecast_80pct"][k] for k in ("p10", "p50", "p90")}
        qs = list(q["forecast"]["quantiles"].values())
        assert len(qs) == 19 and qs == sorted(qs)
    for sealed in ("grand_rapids_housing_now_2018", "raleigh_missing_middle_2021"):
        assert not (base / sealed / "quantiles.json").exists()
