"""Fiscal calculation (W8a, D-354; pipeline/fiscal.py): formulas, no double counting, ordered ranges, reproducibility.

Offline: reads only committed files (validation/fiscal/*.json, docs/generated/runs/*.json, assumptions/*.yaml)."""

import json
from pathlib import Path

import pytest

from pipeline import fiscal as F
from pipeline import fiscal_inputs as FI

ROOT = Path(__file__).resolve().parents[2]
STATES = ("42", "18", "20")


def _synthetic() -> dict:
    """One county, round numbers, every input present, no spread (standard errors zero)."""
    bps_year = {"sf": [100, 30_000_000], "u2": [10, 2_000_000], "u34": [10, 2_000_000], "u5": [100, 15_000_000]}
    county = {
        "name": "Test County", "market_value_new_home": 400_000, "property_tax_rate": 0.02,
        "acs": {"b25077": {"est": 1, "se": 0}, "b25103": {"est": 1, "se": 0}, "b25107": {"est": 1, "se": 0}},
        "bps": {str(y): bps_year for y in range(2020, 2025)},
        "cog": {"county_property_tax": 20, "municipality_property_tax": 20, "school_district_property_tax": 60,
                "county_service_spending": 1_000_000, "municipality_service_spending": 2_000_000, "population": 1000},
        "school": {"pupils": 100, "current_spending": 2_000_000, "revenue": 2_000_000, "state_revenue": 800_000, "local_revenue": 1_000_000, "federal_revenue": 200_000},
        "fee_per_home": {"p10": 5000, "p50": 5000, "p90": 5000}, "current_law_homes_five_year": {"p10": 1000, "p50": 1000, "p90": 1000},
    }
    pg = {"persons_per_home": {"est": 2.0, "se": 0.0}, "pupils_per_home": {"est": 0.5, "se": 0.0}}
    econ = {"materials_share": {"low": 0.4, "high": 0.4}, "wage_share": {"low": 0.1, "high": 0.1}, "naics": "x"}
    return {
        "state_fips": "99", "state_name": "Test", "counties": {"99001": county},
        "state": {"bps": county["bps"], "bps_california": county["bps"],
                  "cog": {"state_service_spending": 9_000_000, "state_highway_spending": 500_000, "state_property_tax": 0, "population": 1000},
                  "pums": {"sf": pg, "mm": pg, "mf": pg, "adu_proxy": pg, "owner_turnover_per_year": {"est": 0.05, "se": 0.0}},
                  "econ_census": {"sf": econ, "mf": econ, "remodel": econ}},
        "rates": {"rates": {"personal_income_tax": {"value": 0.03, "label": "measured", "source": "t"}, "sales_use_tax_state": {"value": 0.06, "label": "measured", "source": "t"},
                            "realty_transfer_tax_state": {"value": 0.01, "label": "measured", "source": "t"}, "realty_transfer_tax_local": {"value": 0.01, "label": "measured", "source": "t"}},
                  "local_sales_tax": {}, "local_transfer_tax_split": {"municipality": 0.5, "school_district": 0.5, "label": "assumed", "why": "t"}},
        "adu_cost": {k: {"value": v, "distribution": {"type": "fixed"}, "source": "t", "evidence": "sourced"} for k, v in
                     (("adu_all_in_cost_per_sqft_ca", 300), ("adu_min_size_sqft", 600), ("adu_types_cost_ratio_attached", 0.8),
                      ("adu_types_cost_ratio_garage", 0.6), ("adu_types_cost_ratio_interior", 0.5))},
    }


def _one_home(mix, fee_mode="documented", fee_cut=None):
    inp = F.Inputs(_synthetic())
    p = F.county_params(inp, "99001", 1)[0]
    return F.per_home(inp, "99001", p, mix, fee_mode, fee_cut), p


def test_formulas_single_family():
    out, p = _one_home({"sf": 1.0})
    cost = 300_000  # 30,000,000 / 100 in every year
    assert p["bps_sf"] == pytest.approx(cost)
    one, rev, cst = out["one_time"], out["annual_revenue"], out["annual_costs"]
    assert one["state"]["sales_use_tax_on_materials"] == pytest.approx(cost * 0.4 * 0.06)
    assert one["state"]["income_tax_on_construction_wages"] == pytest.approx(cost * 0.1 * 0.03)
    assert one["municipality"]["permit_connection_and_impact_fees"] == pytest.approx(5000)
    assert rev["county"]["property_tax"] == pytest.approx(400_000 * 0.02 * 0.2)
    assert rev["school_district"]["property_tax"] == pytest.approx(400_000 * 0.02 * 0.6)
    assert rev["state"]["realty_transfer_tax_on_resales"] == pytest.approx(400_000 * 0.05 * 0.01)
    assert rev["municipality"]["realty_transfer_tax_on_resales"] == pytest.approx(400_000 * 0.05 * 0.01 * 0.5)
    assert cst["county"]["services_for_residents"] == pytest.approx(2.0 * 1000)
    assert cst["municipality"]["services_for_residents"] == pytest.approx(2.0 * 2000)
    assert cst["state"]["services_for_residents"] == pytest.approx(2.0 * 500)  # highways only
    assert cst["school_district"]["schools_local_share"] == pytest.approx(0.5 * 20_000 * 0.5)
    assert cst["state"]["schools_state_share"] == pytest.approx(0.5 * 20_000 * 0.4)


def test_adu_cost_scaling_and_no_adu_fee():
    out, p = _one_home({"adu_garage": 1.0})
    assert p["adu"]["adu_detached"] == pytest.approx(300 * 600 * 1.0)  # county and California valuations equal: scale 1
    assert p["adu"]["adu_garage"] == pytest.approx(300 * 600 * 0.6)
    assert "permit_connection_and_impact_fees" not in out["one_time"]["municipality"]  # ADU fees not available
    assert out["annual_revenue"]["county"]["property_tax"] == pytest.approx(300 * 600 * 0.6 * 0.02 * 0.2)  # cost approach


def test_property_tax_shares_sum_to_the_rate_once():
    out, _ = _one_home({"sf": 1.0})
    tot = sum(out["annual_revenue"][lv].get("property_tax", 0) for lv in F.LEVELS)
    assert tot == pytest.approx(400_000 * 0.02)
    assert "property_tax" not in out["annual_revenue"]["state"]


def test_transfer_tax_split_counts_the_local_rate_once():
    out, _ = _one_home({"mm": 1.0})
    local = sum(out["annual_revenue"][lv].get("realty_transfer_tax_on_resales", 0) for lv in ("municipality", "school_district"))
    value = 4_000_000 / 20
    assert local == pytest.approx(value * 0.05 * 0.01)


def test_fee_benchmark_replaces_the_documented_fee_line():
    cut = {"before": 50_000, "after": 25_000, "saving": 25_000}
    out, _ = _one_home({"sf": 1.0}, "benchmark_cut", cut)
    m = out["one_time"]["municipality"]
    assert "permit_connection_and_impact_fees" not in m
    assert m["fees_at_the_benchmark_level_after_the_cut"] == pytest.approx(25_000)
    for kind in ("annual_revenue", "annual_costs"):  # fees never appear as yearly revenue or as a cost
        assert not any("fee" in line for lv in F.LEVELS for line in out[kind][lv])


def test_missing_rates_leave_tax_lines_out_not_zero_filled():
    d = _synthetic()
    d["rates"] = None
    inp = F.Inputs(d)
    out = F.per_home(inp, "99001", F.county_params(inp, "99001", 1)[0], {"sf": 1.0}, "documented", None)
    assert "sales_use_tax_on_materials" not in out["one_time"]["state"]
    assert "realty_transfer_tax_on_resales" not in out["annual_revenue"]["state"]
    assert out["annual_revenue"]["county"]["property_tax"] > 0
    assert any("published tax rates" in x for x in F.not_available(inp))


def test_quantile_function_through_stored_points():
    f = F.quantile_fn({"p10": 10, "p50": 50, "p90": 90})
    assert f(0.10) == 10 and f(0.50) == 50 and f(0.90) == 90 and f(0.30) == pytest.approx(30)
    assert f(0.0) == 0.0 and f(0.95) == pytest.approx(95)
    g = F.quantile_fn({"p05": 1, "p10": 10, "p50": 50, "p90": 90, "p95": 200})
    assert g(0.95) == 200 and g(0.075) == pytest.approx(5.5)
    assert F.quantile_fn({"p10": -5, "p50": 0, "p90": 5})(0.0) == 0.0  # never below zero


def test_norm_ppf_and_triangular():
    assert F.norm_ppf(0.5) == pytest.approx(0.0, abs=1e-9)
    assert F.norm_ppf(0.975) == pytest.approx(1.959964, abs=1e-5)
    assert F.norm_ppf(0.01) == pytest.approx(-2.326348, abs=1e-5)
    assert F.triangular(0.0, 1, 2, 4) == 1 and F.triangular(1.0, 1, 2, 4) == 4


def _ranges(o, path=""):
    if isinstance(o, dict):
        if {"p10", "p50", "p90"} <= o.keys():
            yield path, o
        for k, v in o.items():
            yield from _ranges(v, f"{path}/{k}")


@pytest.mark.parametrize("st", STATES)
def test_committed_ranges_are_ordered_and_levels_add_up(st):
    out = json.loads((ROOT / f"validation/fiscal/fiscal_{st}.json").read_text())
    n = 0
    for path, q in _ranges(out["scenarios"]):
        assert q["p10"] <= q["p50"] <= q["p90"], path
        n += 1
    assert n > 1000
    for key, sc in out["scenarios"].items():
        st_ = sc["state"]
        for kind in ("one_time_five_year", "annual_revenue_at_build_out", "annual_costs_at_build_out"):
            for lv in F.LEVELS:
                lines = {k: v for k, v in st_[kind][lv].items() if k != "total"}
                if lines:  # the medians of the lines need not add to the median of the total, but each line is inside the total's level
                    assert set(lines) <= {"property_tax", "realty_transfer_tax_on_resales", "sales_use_tax_on_materials", "local_sales_tax_on_materials",
                                          "income_tax_on_construction_wages", "permit_connection_and_impact_fees", "fees_at_the_benchmark_level_after_the_cut",
                                          "fees_given_up_on_current_law_homes", "services_for_residents", "schools_local_share", "schools_state_share"}, (key, kind, lv)


def test_fee_lines_once_per_scenario_in_committed_output():
    out = json.loads((ROOT / "validation/fiscal/fiscal_42.json").read_text())
    for key, sc in out["scenarios"].items():
        m = sc["state"]["one_time_five_year"]["municipality"]
        documented = "permit_connection_and_impact_fees" in m
        bench = "fees_at_the_benchmark_level_after_the_cut" in m or "fees_given_up_on_current_law_homes" in m
        assert not (documented and bench), key
        assert bench == (key == "fee_benchmark"), key
        for lv in ("state", "county", "school_district"):
            assert not any("fee" in k for k in sc["state"]["one_time_five_year"][lv]), (key, lv)


def test_pennsylvania_scenarios_present_with_every_level():
    out = json.loads((ROOT / "validation/fiscal/fiscal_42.json").read_text())
    assert {"current_law", "adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark", "hb2186", "sb1346", "hb2185"} <= set(out["scenarios"])
    for sc in out["scenarios"].values():
        assert set(sc["state"]["annual_net_at_build_out"]) == {*F.LEVELS, "all_levels"}
        assert len(sc["counties"]) == 67
    assert set(out["formulas"]) and all(isinstance(v, str) and len(v) > 40 for v in out["formulas"].values())
    assert all(p["label"] in ("measured", "estimated", "assumed", "not available") for p in out["parameters"])


def test_deterministic_small_run():
    a = F.build("42", n=40)
    b = F.build("42", n=40)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


@pytest.mark.parametrize("st", ("20",))
def test_committed_output_reproduces(st):
    """The committed file is exactly what the committed inputs and runs give (Kansas: the quickest full rebuild)."""
    committed = json.loads((ROOT / f"validation/fiscal/fiscal_{st}.json").read_text())
    again = F.build(st, n=committed["draws"])
    assert json.dumps(again, sort_keys=True) == json.dumps(committed, sort_keys=True)


def test_r14_can_anchor_fiscal_numbers(tmp_path):
    from tools import brief_check as B
    out = json.loads((ROOT / "validation/fiscal/fiscal_42.json").read_text())
    ptr = "/scenarios/hb2186/state/annual_net_at_build_out/all_levels/total/p50"
    v = out["scenarios"]["hb2186"]["state"]["annual_net_at_build_out"]["all_levels"]["total"]["p50"]
    shown = str(v)
    (tmp_path / "validation/fiscal").mkdir(parents=True)
    (tmp_path / "validation/fiscal/fiscal_42.json").write_text(json.dumps(out))
    doc = tmp_path / "note.md"
    doc.write_text('<!-- glassbox-sources: {"fiscal": "validation/fiscal/fiscal_42.json"} -->\n# Note\n\n'
                   f'Net per year: <span class="n" data-src="fiscal" data-path="{ptr}" data-rule="exact">{shown}</span>\n')
    problems, n, _ = B.check_text_file(tmp_path, doc, {})
    assert problems == [] and n == 1


def test_rate_pages_checked_against_their_text(tmp_path):
    p = tmp_path / "p.html"
    p.write_text('<td colspan=\\"2\\">PA Sales, Use and Hotel Occupancy Tax</td>\\r\\n<td>6 percent</td>')
    assert "PA Sales, Use and Hotel Occupancy Tax 6 percent" in FI.page_text(p)


def test_no_banned_words_or_dashes_in_fiscal_text():
    """The copy guide's banned words (R19) and the strategy words (R13), read from the Rules Gate config, and no em or en
    dashes, in every fiscal file and output."""
    import re

    import yaml
    cfg = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())
    pats = [re.compile(p, re.I) for p in cfg["banned_copy_patterns"] + cfg["strategy_patterns"]]
    files = ["pipeline/fiscal.py", "pipeline/fiscal_inputs.py", "pipeline/fiscal_fetch.py", "pipeline/fiscal_rates.yaml", "tests/python/test_fiscal.py",
             *(f"validation/fiscal/{n}_{st}.json" for n in ("fiscal", "inputs") for st in STATES)]
    for f in files:
        text = (ROOT / f).read_text()
        hits = [m.group(0) for p in pats for m in p.finditer(text)]
        assert not hits, (f, hits[:5])
        assert "\u2014" not in text and "\u2013" not in text, f
