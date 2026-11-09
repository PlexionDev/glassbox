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


def test_known_terms_limitation_figures_match_the_review_file():
    """D-299 item 1, D-302, D-334: the Pennsylvania truth rows whose terms never cleared, first disclosed together as one
    known terms limitation, are removed (D-334); limit 67, the Part A registration and the calibration card state it, every
    figure generated from validation/accuracy/truth_terms_review.json, whose set (c) the refit reproduces (pipeline/doc_blocks.py)."""
    from pipeline import doc_blocks
    t = _j("validation/accuracy/truth_terms_review.json")
    assert t["label"] == "D-302 diagnostic; removal set (c) applied by D-334" and t["before_reproduces_committed"] is True
    b = t["after"]["c_next_version"]  # D-334: applied, so the committed validation is set (c)
    # D-363 refitted the committed validation on the rows left after its own removal; set (c)'s figures stay the D-334 refit
    assert b["hide_one_county_typical_abs"]["all"] == 0.0495
    for doc, block in (("docs/MODEL_AND_ASSUMPTIONS.md", "ma_terms_limit"), ("docs/ACCURACY-PARTA-REGISTRATION.md", "parta_terms")):
        text = (ROOT / doc).read_text()
        body = text[text.index(f"<!-- gen:{block} start -->"):text.index(f"<!-- gen:{block} end -->")]
        assert 'data-src="terms" data-path="/after/c_next_version/eligible_k_suburban"' in body, doc
        assert "Massachusetts" in body and "York" in text, doc
    ma = (ROOT / "docs/MODEL_AND_ASSUMPTIONS.md").read_text()
    for r in t["known_terms_limitation"]["items"]:
        assert f">{r['county']}</span> (" in ma, r["county"]
    card = _j("validation/calibration_card.json")["known_terms_problems"]
    assert card == doc_blocks.card_known_terms(t)
    item = card["items"][0]
    assert len(item["rows"]) == 16 and item["limit"] == "docs/MODEL_AND_ASSUMPTIONS.md limit 67"
    # the restricted-rows figures are York's alone (the York diagnostic)
    y = _j("validation/accuracy/york_removal_diagnostic.json")["after_without_york"]
    assert item["removal_effect"]["after_without_restricted"]["eligible_k_suburban"] == y["eligible_k_suburban"]
    import yaml
    params = {p["id"]: p["value"] for p in yaml.safe_load((ROOT / "assumptions/eligibility.yaml").read_text())["parameters"]}
    assert all(params[f"eligible_k_{c}"] != b[f"eligible_k_{c}"] for c in ("rural", "suburban", "urban"))  # D-334's values, since refitted by D-363
