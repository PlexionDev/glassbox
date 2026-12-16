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
        "cog": {"county_property_tax": 200_000, "municipality_property_tax": 200_000, "school_district_property_tax": 600_000, "municipality_transfer_tax": 50_000,
                "county_general_spending": 1_200_000, "county_general_revenue": 1_100_000, "county_debt_issued": 150_000, "county_debt_retired": 50_000,
                "county_variable_spending": 300_000, "county_intergovernmental_revenue": 400_000,
                "municipality_general_spending": 2_000_000, "municipality_general_revenue": 2_000_000, "municipality_variable_spending": 800_000,
                "municipality_intergovernmental_revenue": 500_000,
                "school_district_general_spending": 3_000_000, "school_district_general_revenue": 3_000_000, "school_district_intergovernmental_revenue": 1_500_000,
                "population": 1000},
        "jobs": 1000,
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


def _one_home(mix, fee_mode="documented", fee_cut=None, opts=None):
    inp = F.Inputs(_synthetic())
    p = F.county_params(inp, "99001", 1)[0]
    p["new_local"], p["school_marginal"] = 0.5, 0.4  # fixed for hand computation
    return F.per_home(inp, "99001", p, mix, fee_mode, fee_cut, opts), p


def test_per_unit_terms_by_hand():
    t = F.per_unit_terms(_synthetic()["counties"]["99001"])
    res = 1000 / 2000
    # county: aid and the spending it pays for both left out (D-356); net new borrowing set apart
    assert t["county"]["cost_aid_fixed"] == pytest.approx(res * (1_200_000 - 100_000 - 400_000) / 1000)
    assert t["county"]["other_revenue_aid_fixed"] == pytest.approx(res * (1_100_000 - 200_000 - 400_000) / 1000)
    assert t["county"]["cost_with_aid"] - t["county"]["other_revenue_with_aid"] == pytest.approx(t["county"]["cost_aid_fixed"] - t["county"]["other_revenue_aid_fixed"])
    assert t["county"]["cost_marginal"] == pytest.approx(res * 300_000 * (1 - 400_000 / 1_200_000) / 1000)
    assert t["municipality"]["other_revenue_with_aid"] == pytest.approx(res * (2_000_000 - 200_000 - 50_000) / 1000)  # transfer tax counted directly
    # schools: residential share 1, full district cost, no aid for a new pupil
    assert t["school_district"]["residential_share"] == 1.0
    assert t["school_district"]["cost_aid_fixed"] == pytest.approx(3_000_000 / 100)
    assert t["school_district"]["other_revenue_aid_fixed"] == pytest.approx((2_400_000 - 1_500_000) / 100)
    assert t["school_district"]["other_revenue_with_aid"] == pytest.approx(2_400_000 / 100)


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
    assert "realty_transfer_tax_on_resales" not in rev["school_district"]  # netted in its other revenue per pupil
    t = F.per_unit_terms(_synthetic()["counties"]["99001"])
    assert cst["county"]["services_for_residents"] == pytest.approx(2.0 * 0.5 * t["county"]["cost_aid_fixed"])
    assert rev["county"]["other_revenue_per_resident"] == pytest.approx(2.0 * 0.5 * t["county"]["other_revenue_aid_fixed"])
    assert cst["school_district"]["schools"] == pytest.approx(0.5 * 0.5 * t["school_district"]["cost_aid_fixed"])
    assert rev["school_district"]["other_revenue_per_pupil"] == pytest.approx(0.5 * 0.5 * t["school_district"]["other_revenue_aid_fixed"])
    assert cst["state"] == {}  # D-355: no yearly state cost


def test_readings_change_only_what_they_name():
    t = F.per_unit_terms(_synthetic()["counties"]["99001"])
    main, _ = _one_home({"mm": 1.0})
    gross, _ = _one_home({"mm": 1.0}, opts={"attribution": "gross"})
    assert gross["annual_costs"]["county"]["services_for_residents"] == pytest.approx(2 * main["annual_costs"]["county"]["services_for_residents"])
    assert gross["annual_revenue"]["county"]["property_tax"] == main["annual_revenue"]["county"]["property_tax"]
    marg, _ = _one_home({"mm": 1.0}, opts={"cost_basis": "marginal"})
    assert marg["annual_costs"]["county"]["services_for_residents"] == pytest.approx(2.0 * 0.5 * t["county"]["cost_marginal"])
    assert marg["annual_costs"]["school_district"]["schools"] == pytest.approx(0.5 * 0.5 * t["school_district"]["cost_aid_fixed"] * 0.4)
    assert marg["annual_revenue"]["county"]["other_revenue_per_resident"] == pytest.approx(2.0 * 0.5 * t["county"]["other_revenue_aid_fixed"])
    aid, _ = _one_home({"mm": 1.0}, opts={"aid": "average"})
    assert aid["annual_revenue"]["school_district"]["other_revenue_per_pupil"] == pytest.approx(0.5 * 0.5 * t["school_district"]["other_revenue_with_aid"])
    net = lambda d, lv: sum(d["annual_revenue"][lv].values()) - sum(d["annual_costs"][lv].values())  # noqa: E731
    assert net(aid, "county") == pytest.approx(net(main, "county"))  # county aid moves with the spending it pays for
    mkt, _ = _one_home({"mm": 1.0}, opts={"value_basis": "market"})
    assert mkt["annual_revenue"]["county"]["property_tax"] == pytest.approx(main["annual_revenue"]["county"]["property_tax"] * 400_000 / 300_000)
    occ, _ = _one_home({"mm": 1.0}, opts={"occupancy": True})
    assert occ["annual_costs"]["county"]["services_for_residents"] <= main["annual_costs"]["county"]["services_for_residents"]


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


def test_transfer_tax_local_half_counted_once():
    """The municipality's half of the local rate is a line; the school district's half is inside its other revenue
    per pupil (netted from Census of Governments taxes), so it has no line of its own."""
    out, _ = _one_home({"mm": 1.0})
    value = 4_000_000 / 20
    assert out["annual_revenue"]["municipality"]["realty_transfer_tax_on_resales"] == pytest.approx(value * 0.05 * 0.01 * 0.5)
    assert "realty_transfer_tax_on_resales" not in out["annual_revenue"]["school_district"]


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
                                          "fees_at_the_county_level_after_the_cut", "fees_given_up_on_current_law_homes", "services_for_residents", "schools", "other_revenue_per_resident",
                                          "other_revenue_per_pupil"}, (key, kind, lv)
        assert st_["annual_costs_at_build_out"]["state"]["total"]["p90"] == 0, key  # D-355: no yearly state cost
        assert "costs" not in st_["annual_per_home_by_level_at_build_out"]["state"], key  # D-356: state revenue only
        assert set(st_["sensitivities"]) == set(F.SENSITIVITIES), key
        assert all(v["label"] for v in st_["sensitivities"].values())
        assert set(st_["costs_range_across_attribution_and_cost_basis"]) == set(F.LEVELS)


def test_fee_lines_once_per_scenario_in_committed_output():
    out = json.loads((ROOT / "validation/fiscal/fiscal_42.json").read_text())
    for key, sc in out["scenarios"].items():
        m = sc["state"]["one_time_five_year"]["municipality"]
        documented = "permit_connection_and_impact_fees" in m
        bench = "fees_at_the_benchmark_level_after_the_cut" in m or "fees_given_up_on_current_law_homes" in m
        assert not (documented and bench), key
        # item 5 (after D-396): the documented-fee cut gives up fees too, at each county's level
        assert bench == (key in ("fee_benchmark", "fee_companion_documented_fees")), key
        assert ("fees_at_the_county_level_after_the_cut" in m) == (key == "fee_companion_documented_fees"), key
        for lv in ("state", "county", "school_district"):
            assert not any("fee" in k for k in sc["state"]["one_time_five_year"][lv]), (key, lv)


def test_pennsylvania_scenarios_present_with_every_level():
    out = json.loads((ROOT / "validation/fiscal/fiscal_42.json").read_text())
    assert {"current_law", "adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark", "hb2186", "sb1346", "hb2185"} <= set(out["scenarios"])
    for sc in out["scenarios"].values():
        assert set(sc["state"]["annual_net_by_level_at_build_out"]) == set(F.LOCAL)  # D-356: no state net
        ba = sc["state"]["by_attribution"]
        assert ba["default"] == ("gross" if sc["key"] == "current_law" else "net_new")
        assert isinstance(ba["gross"], dict) and (isinstance(ba["net_new"], dict) or sc["key"] == "current_law")
        for c in sc["counties"].values():
            assert set(c["gross_reading"]) == {"annual_revenue_at_build_out", "annual_costs_at_build_out", "annual_net_at_build_out"}  # D-358
        assert len(sc["counties"]) == 67
    assert set(out["formulas"]) and all(isinstance(v, str) and len(v) > 40 for v in out["formulas"].values())
    assert all(p["label"] in ("measured", "estimated", "assumed", "not available") for p in out["parameters"])


def test_no_net_across_levels_and_used_parameters_published():
    for st in STATES:
        text = (ROOT / f"validation/fiscal/fiscal_{st}.json").read_text()
        assert '"all_levels"' not in text  # D-358: the gross net is stored for the three local levels only (checked separately)
        out = json.loads(text)
        ids = {p["id"]: p for p in out["parameters"]}
        assert "state_service_spending_per_resident" not in ids
        assert ids["new_resident_share_local"]["label"] == "assumed" and ids["new_resident_share_state"]["label"] == "assumed"
        assert "county_cost_aid_fixed" in ids and "school_district_cost_aid_fixed" in ids


@pytest.mark.parametrize("st", STATES)
def test_closure_average_existing_home(st):
    """Consistency check (not validation): the average existing home nets close to zero over all revenue at the county,
    municipal and school levels; the tolerance was set in pipeline/fiscal_assumptions.yaml before the first result."""
    import yaml
    cfg = yaml.safe_load((ROOT / "pipeline/fiscal_assumptions.yaml").read_text())["closure"]
    assert cfg["set_before_results"] is True and cfg["tolerance"] == 0.25
    inp = F.Inputs(json.loads((ROOT / f"validation/fiscal/inputs_{st}.json").read_text()))
    c = F.closure(inp)
    committed = json.loads((ROOT / f"validation/fiscal/fiscal_{st}.json").read_text())["closure"]
    assert json.dumps(c, sort_keys=True) == json.dumps(committed, sort_keys=True)
    assert "not validation" in c["what"]
    for lv in ("county", "municipality", "school_district"):
        v = c["levels"][lv]
        assert v and v["counties"] > 10, lv
        assert "statewide_gap_weighted_by_residents" in v["gap_over_property_tax"] and "within_tolerance" not in v["gap_over_property_tax"]
        gap = v["gap_over_all_revenue"]["statewide_gap_weighted_by_residents"]
        assert abs(gap) <= cfg["tolerance"], (st, lv, gap)


def test_deterministic_small_run():
    a = F.build("42", n=40)
    b = F.build("42", n=40)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


@pytest.mark.parametrize("st", ("20",))
def test_committed_output_reproduces(st):
    """The committed file is exactly what the committed inputs and runs give (Kansas: the quickest full rebuild)."""
    committed = json.loads((ROOT / f"validation/fiscal/fiscal_{st}.json").read_text())
    parts = ROOT / "outputs/fiscal_district_parts"
    if "district_parts" in committed and (parts / "official_current" / f"district_parts_{st}.json").is_file():
        # D-545: with the run's district parts (outputs/, made by pipeline/fiscal_parts.py), each district block must equal
        # its committed district file, and the rest the committed output
        again = F.build(st, n=committed["draws"], parts_dir=parts)
        for key, sc in again["scenarios"].items():
            blk = sc.pop("districts", None)
            ref = committed["scenarios"][key].get("districts")
            assert (blk is None) == (ref is None), key
            if blk:
                assert {"scenario": key, "state_fips": st, **blk} == json.loads((ROOT / ref["file"]).read_text())
                sc["districts"] = ref
    else:  # without the parts (a fresh checkout): everything but the district blocks
        again = F.build(st, n=committed["draws"])
        for sc in committed["scenarios"].values():
            sc.pop("districts", None)
        for k in ("district_parts", "built_by"):
            committed.pop(k, None), again.pop(k, None)
        committed["not_available"] = [x for x in committed["not_available"]]
        again["not_available"] = [x for x in again["not_available"] if not x.startswith("Legislative district amounts")]
    assert json.dumps(again, sort_keys=True) == json.dumps(committed, sort_keys=True)


def test_r14_can_anchor_fiscal_numbers(tmp_path):
    from tools import brief_check as B
    out = json.loads((ROOT / "validation/fiscal/fiscal_42.json").read_text())
    ptr = "/scenarios/hb2186/state/annual_costs_at_build_out/school_district/total/p50"
    v = out["scenarios"]["hb2186"]["state"]["annual_costs_at_build_out"]["school_district"]["total"]["p50"]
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


def _numbers(out: dict, path: str = ""):
    """Every value that is not text, with its JSON Pointer, in key order: the calculated content of an output."""
    if isinstance(out, dict):
        for k in sorted(out):
            yield from _numbers(out[k], f"{path}/{k}")
    elif isinstance(out, list):
        for i, v in enumerate(out):
            yield from _numbers(v, f"{path}/{i}")
    elif not isinstance(out, str):
        yield [path, out]


def _numbers_sha(out: dict) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(list(_numbers(out)), separators=(",", ":")).encode()).hexdigest()


# D-358: the gross reading's yearly net per local level was added; every value stored before it is unchanged. Pinned at
# 3c7ba2bf as a hash of the whole file; since D-361 changed caution and assumption wording only, the pin is on every
# value that is not text (pointer and value), read from validation/fiscal/fiscal_<fips>.json as committed at c66453e4.
# D-363: Pennsylvania's reform homes moved (the eligible-lot refit on the remaining parcel-truth rows), so its fiscal
# amounts moved with them; the method is unchanged and Indiana's and Kansas's pins (whose fiscal runs did not change)
# still hold. Pennsylvania re-pinned at the D-363 regeneration.
OLD_NUMBERS_SHA = {  # D-406 (freeze-5 regeneration): re-pinned; the budgets read the regenerated runs (HB 2185 on its 602(d)
    # reading and Westmoreland's flood share in Pennsylvania; Indiana and Kansas now read the run their answer bundles show,
    # where freeze-3.3's budget inputs still held the freeze-3 run's scenario figures). Was 9e5ac7f3..., a49feab2..., 77e930d8...
    # D-447: rail stops from the NTD Facility Inventory; only the transit scenario's values move in Pennsylvania and Indiana
    # (checked value by value against the committed files; was 127de54e..., 677939f5...)
    # D-452 (model version 6 rerun): re-pinned; the budgets read the remade runs and inputs. Only scenarios whose homes moved
    # change (PA missing middle, parking, HB 2185, HB 2186, SB 1346; IN missing middle and parking; KS current law, fee,
    # missing middle and parking). Was 8ac8e762..., 1f8a188f..., ffb6faaa... and 2885b231..., fa97c9f8..., d414adb1...
    # D-488 (sigma lane): re-pinned; σ's draws now centre on its fitted value, so every scenario's homes and the current-law
    # rate multipliers move in all three states. Was 7c44f606..., b924d224..., a03a8d09... and 4d5eb0bd..., 621e7226..., e6a30e2b...
    "42": "4ae23fda3d471fb01e160a540c3d16da69ba3cc495b8757c2a0d4b1ee39dbcc2",
    "18": "ef34e03b4e0f333a49f06aef8470ed2ba024ec4aecef943830b53fb6a9efc4a7",
    "20": "3aa9e6ef2d52822d589501069328b1c4ad619b863a33ff6d7d39ff511127e5c9",  # D-417: county sales tax from Publication KS-1700 (only county one-time amounts, their sums and parameter rows move; was 2c230deb...)
}


def _strip_gross_net(out: dict) -> dict:
    # D-402 additions (district blocks, the documented-fee scenario) are left out, so the pin still checks every earlier value
    out["scenarios"].pop("fee_companion_documented_fees", None)
    for sc in out["scenarios"].values():
        sc.pop("districts", None)
    del out["kinds"]["gross_reading_annual_net_at_build_out"]
    for sc in out["scenarios"].values():
        del sc["state"]["by_attribution"]["gross"]["annual_net_at_build_out"]
        for c in sc["counties"].values():
            del c["gross_reading"]["annual_net_at_build_out"]
    return out


@pytest.mark.parametrize("st", ["42", "18", "20"])
def test_existing_values_unchanged_by_gross_net(st):
    out = _strip_gross_net(json.loads((ROOT / f"validation/fiscal/fiscal_{st}.json").read_text()))
    assert _numbers_sha(out) == OLD_NUMBERS_SHA[st]


# D-361: the cautions (pipeline/fiscal.py CAUTIONS) and the assumption wording (pipeline/fiscal_assumptions.yaml) changed;
# every calculated number is byte-identical. Pinned: every value that is not text, with its pointer, in
# validation/fiscal/fiscal_<fips>.json as committed at c66453e4 (before the wording change).
NUMBERS_SHA_C66453E4 = {  # D-406: re-pinned with OLD_NUMBERS_SHA at the freeze-5 regeneration  # Pennsylvania re-pinned at the D-363 regeneration (its homes moved; see OLD_NUMBERS_SHA)
    # D-402 (after D-396): Pennsylvania gains the district blocks and the documented-fee scenario (every earlier number
    # unchanged, checked against the committed file before the rebuild: was 5050ec33...); Kansas gains its published
    # sales and income tax rates (item 15: was d12dbd82...)
    # D-444: transit homes split by station-area homes; Pennsylvania's district files and the parts identity gap moved
    # (statewide figures unchanged; was 3f95f89a..., district blocks in their own files, validation/fiscal/districts_42)
    # D-447: only the transit scenario's values move in Pennsylvania and Indiana (was 2ca45388..., 7b93b11f...)
    # D-452 (model version 6 rerun): re-pinned; the budgets read the remade runs and inputs. Only scenarios whose homes moved
    # change (PA missing middle, parking, HB 2185, HB 2186, SB 1346; IN missing middle and parking; KS current law, fee,
    # missing middle and parking). Was 8ac8e762..., 1f8a188f..., ffb6faaa... and 2885b231..., fa97c9f8..., d414adb1...
    # D-488 (sigma lane): re-pinned; σ's draws now centre on its fitted value, so every scenario's homes and the current-law
    # rate multipliers move in all three states. Was 7c44f606..., b924d224..., a03a8d09... and 4d5eb0bd..., 621e7226..., e6a30e2b...
    "42": "3e8ae91caa9e0a3ab016f45186c44002acfcb204cc8757395e818e1cec32bcd8",
    "18": "dcb47e7f12b1a2735670869ad30b15064cf968ba50f39b15ca188f9ace443600",  # D-545: House and Senate district figures added (was 72c200b4..., which still holds without them)
    "20": "99a59f5f5ba42ed60f921b4bf558ee37ab6a11261a638ec28da2ecd825a064c4",  # D-545: district figures added (was 44162631..., D-417, which still holds without them)
}
# D-545: the pins before the district figures were added; every earlier value is unchanged
NUMBERS_SHA_BEFORE_DISTRICTS = {"18": "72c200b46cd3a08951bc8df7e5fe0183d43556d1e2ec385c8fd19cfe0b4a9aa4",
                                "20": "441626314391499a5a97195a9498b482f7700a4906f5d4b62a64e5140e5ae90c"}


@pytest.mark.parametrize("st", sorted(NUMBERS_SHA_BEFORE_DISTRICTS))
def test_district_figures_leave_every_earlier_number_identical(st):
    out = json.loads((ROOT / f"validation/fiscal/fiscal_{st}.json").read_text())
    for sc in out["scenarios"].values():
        sc.pop("districts", None)
    out.pop("district_parts", None)
    assert _numbers_sha(out) == NUMBERS_SHA_BEFORE_DISTRICTS[st]


@pytest.mark.parametrize("st", ["42", "18", "20"])
def test_wording_change_leaves_every_number_identical(st):
    out = json.loads((ROOT / f"validation/fiscal/fiscal_{st}.json").read_text())
    assert _numbers_sha(out) == NUMBERS_SHA_C66453E4[st]


def test_numbers_pin_sees_a_changed_number_and_ignores_text():
    out = json.loads((ROOT / "validation/fiscal/fiscal_20.json").read_text())
    base = _numbers_sha(out)
    out["cautions"] = [*out["cautions"], "a new sentence"]
    assert _numbers_sha(out) == base
    q = out["scenarios"]["current_law"]["state"]["annual_net_by_level_at_build_out"]["county"]
    q["p50"] += 1
    assert _numbers_sha(out) != base


def test_cautions_state_the_range_basis_the_sign_the_valuation_and_both_directions():
    text = " ".join(F.CAUTIONS)
    assert "range under the stated assumptions" in text and "not a tested interval" in text
    assert "sign can turn on that assumed share" in text and "not stored" in text
    assert "opposite of the supply model's own condition" in text and "school-district net can change sign" in text
    assert "Missing-middle scenarios" in text and "likely run high" in text
    assert "in the policy's favour" in text and "no overall direction can be stated" in text


@pytest.mark.parametrize("st", ["42", "18", "20"])
def test_gross_net_local_levels_only_and_between_revenue_and_cost_bounds(st):
    out = json.loads((ROOT / f"validation/fiscal/fiscal_{st}.json").read_text())
    for sc in out["scenarios"].values():
        blocks = [sc["state"]["by_attribution"]["gross"]] + [c["gross_reading"] for c in sc["counties"].values()]
        for b in blocks:
            net = b["annual_net_at_build_out"]
            assert set(net) == {"county", "municipality", "school_district"}
            for lv, q in net.items():
                assert q["p10"] <= q["p50"] <= q["p90"]
                rev, cost = b["annual_revenue_at_build_out"][lv], b["annual_costs_at_build_out"][lv]
                # draw by draw net lies between (revenue P10 - cost P90) and (revenue P90 - cost P10)
                assert rev["p10"] - cost["p90"] - 1e-6 <= q["p50"] <= rev["p90"] - cost["p10"] + 1e-6
