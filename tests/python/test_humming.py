"""Humming report (D-143): `make humming` runs and its JSON schema stays stable."""

import json
import subprocess
from pathlib import Path

import pytest

from pipeline import humming
from pipeline.provenance_doc import plain_dashes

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
    assert set(doc) == {"description", "decision", "statuses", "criteria", "summary", "inputs", "inputs_notes", "scoring_basis", "scoring_v4", "e188", "e196"}  # D-428: the Spokane note, reported, not gating
    assert set(doc["inputs_notes"]) <= set(doc["inputs"])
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
        assert set(r) - {"standards"} == C1_ROW_KEYS
        assert r["status_80"] in STATUSES and r["status_50"] in STATUSES
    levels = {r["level"] for r in c1["rows"]}
    assert {"county", "state", "city", "held-out state", "retrocast (tuning)", "retrocast (fresh)", "locked test set"} <= levels
    locked = [r for r in c1["rows"] if r["level"] == "locked test set"]
    assert locked and locked[0]["coverage_80"] is None
    assert locked[0]["breakdown"] == "locked test set: scored once at model-freeze-3 (D-282)" and not locked[0]["gating"]  # D-282: a ratio band, not a coverage gate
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


def test_city_and_tuning_retrocast_50_are_measured_and_not_gating(made):
    """E-108 (D-146): 50% coverage for the city back-test and the tuning retrocasts comes from saved quantiles and does
    not gate. Since D-281 and D-282 the fresh cases report their recorded coverage and gate; the locked set reports its
    D-282 result and does not gate (its registered rule is a ratio band, not a range coverage)."""
    rows = json.loads((made / "humming.json").read_text())["criteria"][0]["rows"]
    city = next(r for r in rows if r["level"] == "city")
    assert city["coverage_50"] is not None and city["gating"] and not city["gating_50"]
    tuning = [r for r in rows if r["level"] == "retrocast (tuning)"]
    assert tuning and all(r["coverage_50"] is not None and not r["gating"] for r in tuning)
    fresh = next(x for x in rows if x["level"] == "retrocast (fresh)")
    scores = [json.loads((ROOT / f"validation/retrocasts/{c}/score.json").read_text())
              for c in ("raleigh_missing_middle_2021", "grand_rapids_housing_now_2018")]
    assert fresh["gating"] and fresh["n_independent_cases"] == 2
    assert fresh["coverage_80"] == sum(s["inside_80pct"] for s in scores) / 2 and fresh["coverage_50"] == sum(s["inside_50pct"] for s in scores) / 2
    assert fresh["status_80"] in ("met", "not met") and "D-281" in fresh["note"]
    locked = next(x for x in rows if x["level"] == "locked test set")
    assert locked["status_80"] == locked["status_50"] == "not yet measurable" and not locked["gating"] and "0.688" in locked["note"]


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


def test_cycle_bias_rows_are_reported_not_gating(made):
    """E-108b (D-146): bias over the cycle (full, bust, expansion) beside the unchanged E-058 figure; status on E-058 only."""
    c4 = json.loads((made / "humming.json").read_text())["criteria"][3]
    cy = c4["cycle"]
    assert cy["gating"] is False and "does not anticipate turns in the housing cycle" in c4["statement"]
    windows = {r["window"] for r in cy["rows"]}
    assert windows == {"full_cycle", "bust", "expansion", "e058_existing"}
    e058 = {r["breakdown"]: r["median_signed_log_error"] for r in cy["rows"] if r["window"] == "e058_existing"}
    parts = {p["part"].split(", ")[-1]: p["median_signed_log_error"] for p in c4["parts"] if p["part"].startswith("baseline five-year county totals")}
    assert e058 == parts
    for r in cy["rows"]:
        lo, hi = r["ci95_state_cluster"]
        assert lo <= r["median_signed_log_error"] <= hi and r["n_independent_cases_states"] > 0
    bust = next(r for r in cy["rows"] if r["window"] == "bust" and r["breakdown"] == "overall")
    assert set(bust["start_years"]) == set(range(2005, 2010))


def test_cycle_statement_is_the_generated_one_everywhere():
    """E-108b: the plain statement in the card and the model doc is the generated one, and X is the full-cycle figure."""
    cyc = json.loads((ROOT / "validation/baseline_cycle_bias.json").read_text())
    st = cyc["statement"]
    full = cyc["windows"]["full_cycle"]["overall"]["median_signed_log_error"]
    assert f"over the full cycle the bias is {full:+.3f}" in st
    card = json.loads((ROOT / "validation/calibration_card.json").read_text())["baseline_cycle_statement"]
    assert card["text"] == st and card["full_cycle"] == cyc["windows"]["full_cycle"]["overall"] and card["bust"] == cyc["windows"]["bust"]["overall"]
    assert st in (ROOT / "docs/MODEL_AND_ASSUMPTIONS.md").read_text()


def test_bias_disclosure_reports_both_figures():
    """Paul (2026-10-19): wherever the baseline bias is disclosed, the expansion-period figure (E-058 start years) and the
    full-cycle figure (start years 2005-2020), each with its start years, generated from validation/baseline_cycle_bias.json."""
    from pipeline.cycle_bias import disclosure, lean, year_list
    cyc = json.loads((ROOT / "validation/baseline_cycle_bias.json").read_text())
    text = disclosure(cyc)
    w = cyc["windows"]
    for k in ("e058_existing", "full_cycle"):
        assert year_list(w[k]["start_years"]) in text and lean(w[k]["overall"]["median_signed_log_error"]) in text
    assert year_list([2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019]) == "2010–2014, 2016 and 2018–2019"
    assert lean(0.184) == "about 17% under the actual" and lean(-0.2) == "about 22% over the actual" and "about 0%" in lean(0.0)
    card = json.loads((ROOT / "validation/calibration_card.json").read_text())
    assert card["baseline_cycle_statement"]["plain"] == text
    weak = [x for v in card.values() if isinstance(v, list) for x in v if isinstance(x, dict) and x.get("id") == "E-058 / E-105 / E-115 / E-117"]
    assert len(weak) == 1 and weak[0]["disclosure"].startswith(text)
    hum = json.loads((ROOT / "validation/humming.json").read_text())
    assert next(c for c in hum["criteria"] if c["id"] == 4)["disclosure"] == text
    assert plain_dashes(text) in (ROOT / "docs/HUMMING.md").read_text()  # D-366: the document quotes it with dashes in words


def test_cycle_bias_sign_and_refusal(tmp_path):
    from pipeline import cycle_bias
    assert cycle_bias.le(110, 99) > 0 and cycle_bias.le(90, 99) < 0  # + = model too low
    ci = cycle_bias.cluster_median_ci([0.1, 0.2, 0.3, 0.4], ["a", "a", "b", "b"], "t")
    assert 0.1 <= ci[0] <= ci[1] <= 0.4
    bad = tmp_path / "bt.json"
    bad.write_text(json.dumps({"settings": {"origins": [2010]}, "rows": []}))
    import sys
    old = sys.argv
    sys.argv = ["cycle_bias", "--rows", str(bad)]
    try:
        with pytest.raises(SystemExit):
            cycle_bias.main()
    finally:
        sys.argv = old


def test_criterion_7_revised_rule(made):
    """E-108c (amends D-143, D-147): centring, MDE for every pool and case, separation only where powered; the original
    rule stays visible as 'not met, underpowered'; drivers unchanged."""
    c7 = json.loads((made / "humming.json").read_text())["criteria"][6]
    a = next(p for p in c7["parts"] if p["part"].startswith("(a)"))
    b = next(p for p in c7["parts"] if p["part"].startswith("(b)"))
    c = next(p for p in c7["parts"] if p["part"].startswith("(c)"))
    orig = next(p for p in c7["parts"] if p["part"].startswith("original rule"))
    assert orig["status"] == "reported" and orig["value"].startswith("original rule: not met, underpowered")
    assert b["status"] == "reported"
    power = b["power"]
    cases = {r["row"] for r in power if r["kind"] == "case"}
    assert cases == set(humming.RETRO)
    for r in power:
        # the placebo-distribution MDE governs; the diagnostic MDE is shown beside it (Paul, 2026-10-18)
        assert r["mde_log"] > 0 and r["mde_placebo_share"] > 0 and "placebo_p" in r
        assert r["powered"] == (r["expected_over_mde_placebo"] >= 1) and r["powered_diagnostic"] == (r["expected_over_mde"] >= 1)
    powered = [r for r in power if r["in_rule"] and r["powered"]]
    assert (c["status"] == "met") == all(r["separates"] for r in powered)
    assert (a["status"] == "met") == all(r["centred"] for r in power if r["in_rule"])
    assert any("drivers stable" in p["part"] for p in c7["parts"])
    md = (made / "HUMMING.md").read_text()
    assert ("| Case or pool | Effect | Placebo p | Placebo MDE (share) | Expected / placebo MDE (governing) | Diagnostic MDE (log) | "
            "Expected / diagnostic MDE | Powered? | Separates?") in md
    port = next(r for r in power if r["row"] == "portland_rip_2020")
    assert not port["powered"] and port["powered_diagnostic"] and port["effect_share"] < 0  # 0.54 placebo-distribution, 2.95 diagnostic
    assert any(f.startswith("Portland (Multnomah): negative measured change, inconclusive under the placebo-based test") and "0.54" in f
               and "2.95" in f and "E-074" in f for f in c["flags"])


def test_portland_limit_and_candidate_are_recorded():
    m = (ROOT / "docs/MODEL_AND_ASSUMPTIONS.md").read_text()
    assert "Portland (Multnomah): negative measured change, inconclusive under the placebo-based test" in m and "E-074" in m
    lim = next(line for line in m.splitlines() if line.startswith("33. "))
    assert "0.54" in lim and "2.95" in lim and "post-freeze" in lim
    card = next(r for r in json.loads((ROOT / "validation/calibration_card.json").read_text())["retrocasts"] if r["case"] == "portland_rip_2020")
    assert card["criterion_7"]["expected_over_mde_placebo_governing"] == 0.54 and card["criterion_7"]["expected_over_mde_diagnostic"] == 2.95
    assert "revisit missing middle (E-074 hold), including the Portland E-107 result" in (ROOT / "docs/TUNING-PROGRAM.md").read_text()


def test_e108c_formulas_and_original_rule_text(made):
    from pipeline import e108c_placebo_power as pp
    assert abs(pp.pool_mde([0.3, 0.4]) - 0.25) < 1e-12  # sqrt(0.09 + 0.16) / 2
    med, ci = pp.median_ci([[0.0, 0.1, -0.1, 0.05, -0.05] * 4], "t", pool=False)
    assert med == 0.0 and ci[0] <= 0 <= ci[1]
    power = json.loads((ROOT / "validation/experiments/e108c/power.json").read_text())
    assert power["reproduces_e107"] and {r["row"] for r in power["rows"] if r["kind"] == "pool"} >= {"pool: adu", "pool: missing_middle", "pool: lot_size"}
    for r in power["rows"]:  # both bases in the experiment file; the placebo-distribution MDE governs (Paul, 2026-10-18)
        assert r["powered"] == (r["expected_over_mde_placebo"] >= 1) and r["powered_diagnostic"] == (r["expected_over_mde"] >= 1)
    assert power["c_met"] and not power["c_met_diagnostic"] and power["powered_rows"] == []
    c7 = json.loads((made / "humming.json").read_text())["criteria"][6]
    orig = next(p for p in c7["parts"] if p["part"].startswith("original rule"))
    assert orig["value"].startswith("original rule: not met, underpowered (expected effects 13–54% of the placebo-distribution MDE in 6 of 6 "
                                    "cases; 21–90% of the diagnostic MDE in 5 of 6 cases)")


def test_app_parking_note_carries_both_bias_figures():
    """Paul (2026-10-19): the app's parking label note discloses both figures, as generated from the cycle file."""
    from pipeline.cycle_bias import short_disclosure
    text = short_disclosure(json.loads((ROOT / "validation/baseline_cycle_bias.json").read_text()))
    rules = json.loads((ROOT / "app/display_rules.json").read_text())
    assert text in rules["confidence"]["validation"]["mechanisms"]["parking"]["note"]
    for st in ("pa", "nh"):
        assert text in (ROOT / f"app/public/bundles/{st}/answers.json").read_text() or text.replace("–", "\\u2013") in (ROOT / f"app/public/bundles/{st}/answers.json").read_text()


def test_d243_both_standards_beside_every_coverage_row(made):
    """D-243 (Paul, 2026-10-21): every coverage row shows D-211 and protocol v2, labelled; the status as scored is untouched."""
    doc = json.loads((made / "humming.json").read_text())
    c1 = doc["criteria"][0]
    rows = c1["rows"] + c1["eval_breakdowns"]["rows"]
    for r in rows:
        if r["coverage_80"] is None and r["coverage_50"] is None:
            continue
        st = r["standards"]
        assert set(st) == {"D-211", "protocol_v2"}
        if r["coverage_50"] is not None:
            assert st["protocol_v2"]["50"] == "v2: no target for 50% ranges"
        if r["coverage_80"] is not None:
            v = r["coverage_80"]
            # D-271: protocol v2's own result: PASS / FAIL only where the row meets v2's evidence minimum
            assert st["protocol_v2"]["80"].startswith(("pass" if 0.75 <= v <= 0.85 else "fail", "insufficient evidence"))
            assert st["D-211"]["80"].startswith("pass") or not (0.70 <= v <= 0.90)
    county = doc["criteria"][2]["parts"][1]["standards"]
    assert county["protocol_v2"] == "v2: margin not declared (registered before D-243)"
    md = (made / "HUMMING.md").read_text()
    assert "80%: D-211 / v2" in md and "v2: margin not declared (registered before D-243)" in md


def test_d271_v2_column_is_protocol_v2s_own_result(made):
    """D-271: the v2 column is pipeline/protocol_v2.calibration's result for the row, with v2's evidence minimum (100 rows,
    10 clusters, 3 independent periods): a row below it, or with a count not recorded, is INSUFFICIENT EVIDENCE, never
    "pass" on the point estimate alone."""
    from pipeline import humming as H, protocol_v2 as P
    doc = json.loads((made / "humming.json").read_text())
    c1 = doc["criteria"][0]
    rows = [r for r in c1["rows"] + c1["eval_breakdowns"]["rows"] if r.get("standards") and r["coverage_80"] is not None]
    assert rows
    for r in rows:
        v2 = r["standards"]["protocol_v2"]["80"]
        assert v2.split(":")[0] in ("pass", "fail", "insufficient evidence"), v2
    # the gating county row rests on three start years (2016, 2018, 2019): one independent five-year period
    gate = next(r for r in c1["rows"] if r["level"] == "county" and r["horizon"] == "five-year total" and r["breakdown"] == "all" and r["gating"])
    assert gate["standards"]["protocol_v2"]["80"].startswith("insufficient evidence")
    assert P.independent_periods([2016, 2018, 2019], 5, 5) == 1
    md = (made / "HUMMING.md").read_text()
    assert "[D-211 pass / v2 insufficient evidence]" in md
    # the reading follows protocol_v2.calibration exactly
    ok = {"rows": 500, "clusters": 20, "origins": [2000, 2005, 2010, 2015]}
    assert H.v2_calibration(0.80, ok).startswith("pass")
    assert H.v2_calibration(0.90, ok).startswith("fail")
    assert H.v2_calibration(0.80, {**ok, "clusters": 9}).startswith("insufficient evidence")
    assert H.v2_calibration(0.80, {**ok, "origins": [2016, 2018, 2019]}).startswith("insufficient evidence")
    assert H.v2_calibration(0.80, {**ok, "origins": None}).startswith("insufficient evidence: support not recorded")
    assert H.v2_calibration(0.80, None).startswith("insufficient evidence")


def test_d324_one_scoring_basis_with_the_old_beside(made):
    """D-324: criteria 2 and 3 are scored on the origin-safe rolling table (criterion 1's basis), the E-058 table shown beside
    as the old basis, with the after-the-results disclosure; the 2005-2020 rolling run is reported with origin-block intervals."""
    doc = json.loads((made / "humming.json").read_text())
    for c in doc["criteria"][1:3]:
        assert "baseline_benchmarks_rolling.json" in c["basis"]
        assert "chosen after the results on both bases had been seen" in c["basis_disclosure"]
        assert c["old_basis"]["label"].startswith("old basis") and c["old_basis"]["parts"]
    v4 = doc["scoring_v4"]
    assert v4["gating"] is False and set(v4["horizons"]) == {"h1_5", "h2_6"}
    for h, x in v4["horizons"].items():
        assert min(x["scored_origins"]) >= 2010 and min(x["calibration_origins"]) == 2005  # never 1995-2004 (E-188)
        gate = [r for r in x["coverage_rows"] if r["horizon"] == "five-year total" and r["breakdown"] == "all"]
        assert {r["level"] for r in gate} == {"county", "state"}
        assert all(r["ci95_80_origin_block"] and r["ci95_80"] for r in gate)
    assert {r["horizon"] for r in v4["horizons"]["h2_6"]["coverage_rows"]} >= {"horizon year 2", "horizon year 6"}
