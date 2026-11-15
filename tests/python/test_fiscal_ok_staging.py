"""Oklahoma fiscal inputs staged the way New Hampshire's were (pipeline/fiscal_ok_staging.py; D-416):
the per-pupil, effective-rate and spending-per-resident rules on synthetic inputs, then the committed file: every county
has the three inputs with its label, the staged values are the ones the committed Oklahoma fiscal inputs hold, and no
budget figure is present in the staged file."""

import json
from pathlib import Path

import pytest

from pipeline import fiscal_ok_staging as S

ROOT = Path(__file__).resolve().parents[2]
STAGED = ROOT / "validation/fiscal/staged_inputs_40.json"
INPUTS = ROOT / "validation/fiscal/inputs_40.json"


def test_per_pupil_is_current_spending_over_enrolment():
    pp = S.per_pupil({"40001": {"pupils": 1000, "current_spending": 12_000_000}, "40003": {"pupils": 0, "current_spending": 5}})
    assert pp == {"40001": {"value": 12000, "pupils": 1000, "label": "measured", "basis": pp["40001"]["basis"]}}


def test_effective_rate_needs_usable_estimates_and_is_never_filled_in():
    z = S.FI.Z90
    acs = {"40001": {"b25103": {"est": 1000.0, "se": 50 / z}, "b25077": {"est": 200000.0, "se": 4000 / z}},
           "40003": {"b25103": {"est": 1000.0, "se": 2000 / z}, "b25077": {"est": 200000.0, "se": 4000 / z}},  # margin above the estimate
           "40005": {"b25103": None, "b25077": {"est": 150000.0, "se": 1.0}}}
    r, none = S.tax_rates(acs)
    assert r == {"40001": {"value": 0.005, "label": "estimated", "why": S.RATE_WHY}}
    assert none == ["40003", "40005"]
    assert S.RATE_WHY == "effective rate from median taxes paid over median home value, not the statutory rate"


def test_spending_per_resident_over_the_county_population():
    s = S.spending_per_resident({"40001": {"county_general_spending": 2_000_000, "municipality_general_spending": 5_000_000, "population": 10_000, "population_basis": "x"},
                                 "40003": {"county_general_spending": 1, "population": None}})
    assert s == {"40001": {"county": {"value": 200.0, "label": "measured"}, "municipality": {"value": 500.0, "label": "measured"}, "population": 10_000, "population_basis": "x"}}


@pytest.mark.skipif(not STAGED.exists(), reason="staged inputs not built")
def test_committed_staged_inputs_match_the_fiscal_inputs():
    d = json.loads(STAGED.read_text())
    assert d["state_fips"] == "40" and len(d["counties"]) == 77 and d["no_usable_rate"] == []
    inp = json.loads(INPUTS.read_text())
    assert inp["run"]["extract"] == "docs/generated/runs/ok.json"  # computed only from the published Oklahoma run
    for g, x in d["counties"].items():
        pp, rt, sp = x["per_pupil_current_spending"], x["effective_property_tax_rate"], x["general_spending_per_resident"]
        assert pp["label"] == "measured" and 5000 < pp["value"] < 40000, g
        assert rt["label"] == "estimated" and rt["why"] == S.RATE_WHY and 0 < rt["value"] < 0.03, g
        assert sp["county"]["value"] >= 0 and sp["municipality"]["value"] >= 0, g
        c = inp["counties"].get(g)
        if c is None:  # three counties are outside the published run; the budgets cover the run's counties only
            continue
        assert pp["value"] == round(c["school"]["current_spending"] / c["school"]["pupils"]), g
        assert abs(rt["value"] - c["acs"]["b25103"]["est"] / c["acs"]["b25077"]["est"]) < 1e-5, g
        assert abs(rt["value"] - c["property_tax_rate"]) < 0.005, g  # the calculation uses the run's own (pooled) rate; the staged one is close
        assert sp["county"]["value"] == round(c["cog"].get("county_general_spending", 0) / c["cog"]["population"], 2), g
    assert sorted(set(d["counties"]) - set(inp["counties"])) == ["40043", "40057", "40067"]
    shas = {f["file"]: f["sha256"] for f in inp["files"]}
    for f in d["files"]:
        assert shas[f["file"]] == f["sha256"], f["file"]  # the same raw files as the fiscal inputs
    text = STAGED.read_text()
    for k in ("annual_revenue", "annual_costs", "annual_net", "one_time_five_year"):
        assert k not in text
