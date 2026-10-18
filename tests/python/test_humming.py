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
               "median_width_abs", "median_width_rel", "gating", "note", "status_80", "gap_80", "status_50", "gap_50"}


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
    p1 = {f.stem for f in (humming.ROOT / "levers").glob("*.yaml") if (humming.yaml.safe_load(f.read_text()) or {}).get("priority") == "P1"}
    assert {f.split("/")[-1][:-5] for f in files} == p1 and not c8["p1_files_not_scored_here"]  # every P1 lever is scored (D-145)
    for r in c8["levers"]:
        parts = [(b["grade"], b["direction"]) for b in r["by_output"]] if r["by_output"] else [(r["evidence_grade"], r["bias_direction"])]
        ok = all(r["out_of_sample"] == "passed" or (g == "limited" and b in ("over", "under")) for g, b in parts)
        if r["model_status"] == "not_modeled":
            assert r["status"] == humming.EXEMPT and r["gap"] is None
        else:
            assert (r["status"] == "met") == ok


def test_unmodeled_levers_are_listed_but_exempt():
    # Paul, 2026-10-17: unmodeled levers are exempt from criterion 8; LIHTC stays listed with its direction and grade.
    r = humming.lever_row("x", "lihtc_expansion", {**_lever(grade="moderate", direction="under"), "status": "not_modeled"})
    assert r["status"] == humming.EXEMPT and r["gap"] is None and r["rule_if_scored"] == "not met"
    assert r["evidence_grade"] == "moderate" and r["bias_direction"] == "under"
    # The same entry, once modeled, is scored again (and fails: moderate, no passed check).
    assert humming.lever_row("x", "lihtc_expansion", {**_lever(grade="moderate", direction="under"), "status": "partial"})["status"] == "not met"
    assert humming.roll_up(["met", humming.EXEMPT]) == "met" and humming.roll_up([humming.EXEMPT]) == "not yet measurable"
    assert humming.roll_up(["not met", humming.EXEMPT]) == "not met"
    c8 = humming.criterion_8()
    lihtc = [r for r in c8["levers"] if r["file"] == "levers/lihtc_expansion.yaml"]
    assert lihtc and lihtc[0]["status"] == humming.EXEMPT and (lihtc[0]["bias_direction"], lihtc[0]["evidence_grade"]) == ("under", "moderate")
    assert "levers/lihtc_expansion.yaml" in c8["exempt_not_modeled"]


def test_unknown_bias_is_not_met():
    # Paul, 2026-10-17 (D-145): 'unknown' counts as not met for criterion 8.
    assert not humming.lever_met("none", "limited", "unknown")
    assert not humming.lever_met("not confirmed", "limited", "unknown")
    assert not humming.lever_met("none", "moderate", "over")
    assert humming.lever_met("none", "limited", "over") and humming.lever_met("none", "limited", "under")
    assert humming.lever_met("passed", "moderate", "unknown")


def _lever(grade="limited", direction="over", provisional=False, retrocast=None, by_output=None):
    d = {"priority": "P1", "evidence": {"grade": grade, "provisional": provisional},
         "bias": {"direction": direction}, "cross_check": {"retrocast": retrocast}}
    if by_output:
        d["bias"]["by_output"] = by_output
    return d


def test_unmatched_retrocast_needs_review_and_is_not_met():
    assert not humming.lever_met("review needed", "limited", "over")
    r = humming.lever_row("x", "min_lot_size_caps", _lever(retrocast="some_new_case"))
    assert r["out_of_sample"] == "review needed" and r["status"] == "not met"
    r = humming.lever_row("x", "min_lot_size_caps", _lever(retrocast="houston_lot_size_2013"))
    assert r["out_of_sample"] != "review needed" and r["status"] == "met"


def test_by_output_grades_and_directions():
    ok = [{"output": "a", "grade": "limited", "direction": "under"}, {"output": "b", "grade": "limited", "direction": "over"}]
    assert humming.lever_row("x", "adaptive_reuse", _lever(direction="under", by_output=ok))["status"] == "met"
    bad_grade = [ok[0], {**ok[1], "grade": "moderate"}]
    r = humming.lever_row("x", "adaptive_reuse", _lever(direction="under", by_output=bad_grade))
    assert r["status"] == "not met" and "differs from evidence.grade" in r["gap"]
    r = humming.lever_row("x", "adaptive_reuse", _lever(direction="unknown", by_output=ok))
    assert r["status"] == "not met" and "top-level" in r["gap"]
    unk = [ok[0], {**ok[1], "direction": "unknown"}]
    assert humming.lever_row("x", "adaptive_reuse", _lever(direction="under", by_output=unk))["status"] == "not met"


def test_provisional_levers_count_and_need_a_direction():
    r = humming.lever_row("x", "occupancy_coliving", _lever(provisional=True, direction="unknown"))
    assert r["provisional"] and r["status"] == "not met" and "unknown" in r["gap"]
    assert humming.lever_row("x", "occupancy_coliving", _lever(provisional=True))["status"] == "met"
