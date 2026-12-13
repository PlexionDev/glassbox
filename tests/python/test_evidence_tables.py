"""The evidence tables (D-532, pipeline/evidence_tables.py): current, copied from committed records only, no sealed
path read, no figure changed, and plain copy (no dashes, codes or banned words)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import yaml

from pipeline import evidence_tables as et

ROOT = Path(__file__).resolve().parents[2]
J = lambda rel: json.loads((ROOT / rel).read_text())  # noqa: E731


def test_outputs_are_current():
    assert et.main(["--check"]) == 0


def test_no_sealed_source():
    bundle = J("app/public/bundles/evidence.json")
    for rel in bundle["sources"]:
        assert not rel.startswith(et.SEALED_PREFIXES), rel
        assert rel.startswith(("validation/", "assumptions/", "app/public/bundles/")), rel


def test_study_figures_equal_the_evidence_tables():
    eff = J("validation/effects/measured_effects.json")
    n = 0
    for lv in eff["levers"]:
        assert lv["studies"], lv["id"]
        for s in lv["studies"]:
            k = J(s["source_file"])
            hit = [x for x in k["studies"] if x["id"] == s["study_id"]]
            assert len(hit) == 1
            assert s["estimate"] == hit[0]["estimate"] and s["units"] == hit[0]["units"]
            assert s["grade"] in et.GRADES
            n += 1
    assert n >= 25
    ids = {lv["id"] for lv in eff["levers"]}
    assert {"adu", "missing_middle", "parking", "fees", "transit", "approval_clock"} <= ids


def test_model_values_shown_are_the_current_ones():
    """The table is evidence beside the current figures: every central value it shows is the one in the assumptions file."""
    eff = J("validation/effects/measured_effects.json")
    for lv in eff["levers"]:
        for p in lv["model_parameters"]:
            doc = yaml.safe_load((ROOT / p["file"]).read_text())
            cur = [x for x in doc["parameters"] if x["id"] == p["id"]][0]
            assert p["central"] == cur["value"], p["id"]


def test_missing_middle_says_it_is_a_raw_rate():
    eff = J("validation/effects/measured_effects.json")
    mm = [lv for lv in eff["levers"] if lv["id"] == "missing_middle"][0]
    assert mm["central_is_raw_post_reform_rate"] and mm["central_kind"] == "raw_rate"
    assert "raw rate counted after a reform" in mm["central_plain"] and "not a measured effect" in mm["central_plain"]
    assert mm["grade"] in ("C", "D")


def test_calibration_rows_copy_the_card():
    card = J(et.CARD)
    cal = J("validation/effects/reform_calibration.json")
    rows = {r["case"]: r for r in cal["rows"]}
    expect = len(card["retrocasts"]) + len(card["register_v2_episodes"]["episodes"]) + len(card["fresh_cases"]["cases"]) + 1
    assert len(rows) == expect == 15
    for r in card["retrocasts"]:
        x = rows[r["case"]]
        assert (x["actual"], x["forecast"], x["inside_80"]) == (r["actual"], r["forecast_80pct"], r["inside_80pct"])
        assert not x["held_out"]
    for k, e in card["register_v2_episodes"]["episodes"].items():
        x = rows[k]
        assert (x["actual"], x["forecast"], x["inside_80"]) == (e["actual"], e["forecast_80pct"], e["inside_80pct"]) and x["held_out"]
        # the ratio is arithmetic on the recorded figures and agrees with the recorded log error
        assert math.isclose(math.log(x["ratio_actual_to_middle"]), e["log_error"], abs_tol=0.01)
    for c in card["fresh_cases"]["cases"]:
        assert rows[c["case"]]["held_out"] and rows[c["case"]]["actual"] == c["actual"]
    assert rows["spokane_boca_2022"]["actual"] == card["tuning_case_scored_once"]["actual"] and not rows["spokane_boca_2022"]["held_out"]
    assert cal["locked_adu"]["result_as_recorded"] == et.no_dash(card["locked_test_set"]["adu_uptake"]["result"])  # dashes made plain only
    assert cal["locked_adu"]["actual_over_estimate"] == 0.688
    allg = cal["groups"][0]
    assert allg["cases"] == 15 and allg["inside_80"] == sum(r["inside_80"] for r in cal["rows"])


def test_baseline_rows_copy_the_backtests():
    base = J("validation/effects/baseline_vs_naive.json")
    b = J(et.BENCH)["all"]["forecasters"]
    first = base["rows"][0]
    assert (first["model"], first["naive"]) == (b["model"]["mean_abs_log_error"], b["last3"]["mean_abs_log_error"])
    assert first["verdict"] == "tie"
    assert any(r["verdict"] == "naive rule better" for r in base["rows"]), "the confirmation years where the simple rule's ranges won stay shown"


def test_outside_estimates_cover_every_panel_row():
    out = J("validation/effects/outside_estimates.json")
    ext = J(et.EXTERNAL)
    n = sum(max(1, len(r["comparisons"])) + (1 if r.get("like_for_like") else 0) for r in ext["rows"])
    assert len(out["headlines"]) == n
    lfl = [h for h in out["headlines"] if h["gap_kind"] == "like for like"]
    assert lfl and all("not the headline" in h["headline"] and "make setup" in h["gap_explained"] for h in lfl)
    labels = [h for h in out["headlines"] if h["scenario_label"]]
    assert any("upper end" in h["scenario_label"] for h in labels)
    assert {r["choice"] for r in out["reform_rates"]} >= {"hb2186", "sb1346", "hb2185"}


def test_copy_is_plain():
    bundle = J("app/public/bundles/evidence.json")
    assert et.text_problems(bundle["effects"]) == []
    assert et.text_problems(bundle["calibration"]) == []
    assert et.text_problems(bundle["baseline"]) == []
    assert et.text_problems(bundle["outside"]) == []
    doc = (ROOT / "docs/EVIDENCE-EFFECTS.md").read_text()
    assert "–" not in doc and "—" not in doc
    assert "Next steps, to be tested before adoption" in doc
