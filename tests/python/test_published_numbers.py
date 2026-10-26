"""Published numbers agree with the committed files they quote (D-082 consistency checks, E-057)."""

import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V = ROOT / "validation"


def _j(rel: str) -> dict:
    return json.loads((ROOT / rel).read_text())


def _decision(did: str) -> str:
    return next(l for l in (ROOT / "docs/DECISIONS.md").read_text().splitlines() if l.startswith(f"| {did} |"))


def test_adu_hide_one_county_factors_in_readme_and_d057_match_the_file():
    h = _j("validation/sigma_calibration.json")["hide_one_county"]
    typical, p90 = math.exp(h["typical_abs_log_error"]), math.exp(h["p90_abs_log_error"])
    readme = (ROOT / "README.md").read_text()
    m = re.search(r"misses its ADU permits by a factor of about ([\d.]+) in a typical county \(about ([\d.]+) at the 90th percentile", readme)
    assert m, "README no longer states the ADU hide-one-county factors"
    assert float(m.group(1)) == round(typical, 2) and float(m.group(2)) == round(p90, 2)
    d057 = _decision("D-057")
    assert f"×{typical:.2f} typical and ×{p90:.2f} at the 90th percentile" in d057


def test_d061_pennsylvania_label_counts_match_the_file():
    by = _j("validation/value_gap_labels.json")["states"]["42"]["median_permits_per_1000_households_by_label"]
    m = re.search(r"\*\*Rerun with the label\*\*[^:]*: Pennsylvania — seasonal (\d+) counties, value gap (\d+), zoning-bound (\d+), demand-bound (\d+)", _decision("D-061"))
    assert m
    assert [int(x) for x in m.groups()] == [by["seasonal / second-home market"]["n"], by["value gap"]["n"], by["zoning"]["n"], by["demand"]["n"]]


def test_calibration_card_fresh_cases_match_fresh_cases_json_and_their_scores():
    # D-285: the card records the scored blind tests (D-281) in place of the pending list
    fresh = _j("validation/retrocasts/fresh_cases.json")
    card = _j("validation/calibration_card.json")
    assert "fresh_cases_pending" not in card
    rows = card["fresh_cases"]["cases"]
    assert [r["case"] for r in rows] == [c["id"] for c in fresh["cases"]]
    assert not {r["case"] for r in rows} & {c["id"] for c in fresh["relabelled_tuning"]}
    for r in rows:
        s = _j(f"validation/retrocasts/{r['case']}/score.json")
        assert (r["actual"], r["forecast_80pct"], r["log_error"]) == (s["actual"], s["forecast_80pct"], s["log_error"])
        assert s["fresh_rule"]["verdict"] == "fail" and r["verdict"] == "FAIL (D-083)"


def test_scorecard_retrocast_row_counts_the_card():
    card = _j("validation/calibration_card.json")["retrocasts"]
    row = next(r for r in _j("validation/scorecard.json")["rows"] if r["area"] == "Retrocasts")
    assert row["value"] == f"{sum(r['inside_80pct'] for r in card)}/{len(card)}"
    assert f"| {row['value']} |" in (V / "scorecard.md").read_text()


def test_value_gap_method_text_matches_the_code():
    run = (ROOT / "cli/run.ts").read_text()
    method = re.search(r'method: "Per county, new single-family home:[^"]*"', run).group(0)
    code = (ROOT / "model/src/valueGap.ts").read_text()
    # Ceiling: observed new-home value where it exists, else median × premium capped by a 60th–80th percentile buyer.
    assert "const ceiling = c.newHomeValue > 0 ? market : Math.min(market, afford);" in code
    assert "c.incomeP60 + buyerPos[d]! * (c.incomeP80 - c.incomeP60)" in code
    assert "built 2020 or later" in method and "60th and 80th household-income percentiles" in method
    assert "median-income household can afford" not in method
    # Floor: valuation grossed up by its share of price, not stacked with separate soft costs and profit.
    assert "/ bpsShare[d]!" in code and "builder net profit" not in method


def test_york_disclosure_figures_match_the_diagnostic_file():
    """D-299 item 1: the York figures in the limits, the Part A registration and the calibration card are read from
    validation/accuracy/york_removal_diagnostic.json (diagnostic, not applied)."""
    dg = _j("validation/accuracy/york_removal_diagnostic.json")
    assert dg["label"] == "diagnostic, not applied" and dg["before_reproduces_committed"] is True
    b, a = dg["before"], dg["after_without_york"]
    committed = _j("validation/eligible_lots_validation.json")["lot_count"]
    assert b["hide_one_county_typical_abs_all"] == committed["train_leave_one_out"]["all"]["typical_abs"]
    pc, pc2 = (lambda x: f"{x * 100:.1f}%"), (lambda x: f"{x * 100:.2f}%")
    fig = (f"hide-one-county typical error {pc(b['hide_one_county_typical_abs_all'])} before and {pc(a['hide_one_county_typical_abs_all'])} after; "
           f"suburban counties {pc2(b['hide_one_county_typical_abs_suburban'])} to {pc2(a['hide_one_county_typical_abs_suburban'])}; "
           f"hiding a whole state {pc2(b['hide_one_state_typical_abs_all'])} to {pc2(a['hide_one_state_typical_abs_all'])}; "
           f"eligible_k_suburban {b['eligible_k_suburban']} to {a['eligible_k_suburban']}; "
           f"lot-count tuning counties {b['lot_count_tuning_counties']} to {a['lot_count_tuning_counties']}")
    for doc in ("docs/MODEL_AND_ASSUMPTIONS.md", "docs/ACCURACY-PARTA-REGISTRATION.md"):
        assert fig in (ROOT / doc).read_text(), doc
    york = _j("validation/calibration_card.json")["known_terms_problems"]["items"][0]
    d = york["diagnostic_not_applied"]
    assert d["source"] == "validation/accuracy/york_removal_diagnostic.json"
    assert all(d["before"][k] == b[k] and d["after_without_york"][k] == a[k] for k in d["before"])
    import yaml
    k = next(p for p in yaml.safe_load((ROOT / "assumptions/eligibility.yaml").read_text())["parameters"] if p["id"] == "eligible_k_suburban")
    assert k["value"] == b["eligible_k_suburban"]  # freeze-3 value unchanged
