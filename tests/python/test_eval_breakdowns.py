"""D-207: weighted interval score, breakdown bins, exact coverage text and the proposed no-worse rule (reporting only)."""

import json
import math
from pathlib import Path

import pytest

from pipeline import eval_breakdowns as eb
from pipeline import humming, noworse_proposal, scorecard

ROOT = Path(__file__).resolve().parents[2]


def _quantile_form(y: float, q: dict) -> float:
    """Bracher et al. (2021) eq. (4): WIS = 1/(2K + 1) x sum over the 2K + 1 quantiles of 2 (1(y <= q_tau) - tau)(q_tau - y)."""
    taus = {"p10": 0.1, "p25": 0.25, "p50": 0.5, "p75": 0.75, "p90": 0.9}
    t = lambda x: math.log1p(x)
    return sum(2 * ((t(y) <= t(q[k])) - tau) * (t(q[k]) - t(y)) for k, tau in taus.items()) / 5


@pytest.mark.parametrize("y", [0, 3, 40, 95, 100, 130, 400, 5000])
def test_wis_equals_the_papers_quantile_form(y):
    q = {"p10": 20.0, "p25": 60.0, "p50": 100.0, "p75": 150.0, "p90": 300.0}
    assert eb.wis(y, q) == pytest.approx(_quantile_form(y, q), abs=1e-12)


def test_wis_by_hand():
    # y at the median: only the widths count. log1p scale; widths 2 and 1 in log units.
    q = {"p10": math.e ** 1 - 1, "p25": math.e ** 1.5 - 1, "p50": math.e ** 2 - 1, "p75": math.e ** 2.5 - 1, "p90": math.e ** 3 - 1}
    want = (0.5 * 0 + 0.1 * 2 + 0.25 * 1) / 2.5
    assert eb.wis(math.e ** 2 - 1, q) == pytest.approx(want)
    # y below every quantile by one log unit from p10: penalties 2/alpha x distance.
    y = math.e ** 0 - 1
    want = (0.5 * 2 + 0.1 * (2 + 10 * 1) + 0.25 * (1 + 4 * 1.5)) / 2.5
    assert eb.wis(y, q) == pytest.approx(want)


def test_interval_score_matches_existing_definition():
    assert eb.interval_score(5, 1, 3, 0.2) == pytest.approx(2 + 10 * 2)
    assert eb.interval_score(2, 1, 3, 0.2) == pytest.approx(2)


def test_size_bins_fixed_edges():
    assert [eb.size_bin(x) for x in (0, 19.9, 20, 100, 100.1, 1000, 1000.1)] == [
        "under 20", "under 20", "20 to 100", "20 to 100", "over 100 to 1,000", "over 100 to 1,000", "over 1,000"]
    spec = json.loads((ROOT / eb.SPEC).read_text())
    assert spec["breakdowns"]["county_size"]["bins"] == eb.SIZE_BINS


def test_committed_breakdowns_exclude_masked_states_and_do_not_gate():
    doc = json.loads(eb.DEST.read_text())
    # made while the rule held (D-157); the rule is lifted since (D-284): the four states it then excluded
    lifted = json.loads((ROOT / "validation/no_inspection.json").read_text())["lifted"]["states_lifted"]
    assert doc["excluded_states"] == sorted(s["fips"] for s in lifted) == ["26", "30", "37", "53"]
    assert doc["gating"] is False and set(doc["breakdowns"]) == {"horizon", "county_size", "county_type", "cycle_phase"}
    assert [r["bin"] for r in doc["breakdowns"]["horizon"]] == [f"year {h}" for h in range(1, 6)]
    for rows in doc["breakdowns"].values():
        for r in rows:
            assert r["n_independent_cases_states"] <= 46 and r["n_obs"] > 0 and r["wis"]["se"] > 0
    hum = json.loads((ROOT / "validation/humming.json").read_text())["criteria"][0]
    assert all(r["status"] == "reported" for r in hum["eval_breakdowns"]["rows"]) and hum["eval_breakdowns"]["gating"] is False


def test_exact_coverage_text():
    assert humming.cov_txt(0.749, "80") == "0.749 vs 80% target (band 70–90%)"
    assert humming.cov_txt(0.4, "50") == "0.400 vs 50% target (band 40–60%)"
    assert scorecard.cov_txt(0.749, 80) == "0.749 vs 80% target (band 70–90%)"
    md = (ROOT / "docs/HUMMING.md").read_text()
    assert "| 0.727 vs 80% target (band 70 to 90%) |" in md  # D-366: the document shows ranges in words


def test_proposed_rule_judgement():
    j = noworse_proposal.judge
    assert j("score", 0.004, 0.001, 0.01, level=0.5)["proposed"] == "pass"  # 0.8% relative
    assert j("score", 0.006, 0.001, 0.01, level=0.5)["proposed"] == "fail"  # 1.2%
    assert j("score", -0.01, 0.001, 0.01)["proposed"] == "pass"  # an improvement needs no level
    with pytest.raises(SystemExit):
        j("score", 0.01, 0.001, 0.01)
    assert j("bias", 0.02, 0.005, 0.02) == {"worse_change": 0.02, "worse_change_units": "absolute", "proposed_margin": 0.02, "proposed": "pass", "clear": False, "floors_ok": True}


def test_proposal_is_marked_and_not_applied():
    doc = json.loads((ROOT / "validation/experiments/d207/noworse_side_by_side.json").read_text())
    assert doc["status"] == "PROPOSED, not in force; not applied retroactively"
    assert doc == noworse_proposal.build()
    text = (ROOT / "docs/TUNING-PROGRAM.md").read_text()
    assert "PROPOSED, not in force" in text and "not applied retroactively" in text
    assert "D-191" in text and "Decision recorded (D-191)" in text


def test_side_by_side_table_matches_the_json():
    doc = json.loads((ROOT / "validation/experiments/d207/noworse_side_by_side.json").read_text())
    text = (ROOT / "docs/TUNING-PROGRAM.md").read_text()
    for x in doc["experiments"]:
        f191 = ", ".join(g for g, v in x["gates"].items() if v["d191"] == "fail") or "none"
        fp = ", ".join(g for g, v in x["gates"].items() if v["proposed"] == "fail") or "none"
        row = f"| {x['experiment']} | {'pass' if x['targets_pass'] else 'fail'} | {f191} | {fp} | {x['outcome_d191']} | {x['outcome_if_proposed_rule']} (not applied) |"
        assert row in text, row
        assert x["outcome_d191"] == "reject" and x["d191_decision"].startswith(("REJECT", "reject"))


def test_humming_refuses_stale_breakdowns():
    ev = json.loads(eb.DEST.read_text())
    humming.check_eval(ev)
    bad = {**ev, "built_from": {**ev["built_from"], "validation/baseline_humming_rows.json": "0" * 64}}
    with pytest.raises(SystemExit):
        humming.check_eval(bad)
