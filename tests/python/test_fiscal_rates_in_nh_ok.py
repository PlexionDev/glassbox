"""State tax rates for Indiana, New Hampshire and Oklahoma (pipeline/fiscal_rates.yaml; D-416).

Each rate is checked against the text of the page it was read from (re-read from data/raw when the page is here), the
committed inputs record every page with its SHA-256, the Oklahoma brackets reproduce the Tax Commission's own "Pay $X"
amounts at every threshold, New Hampshire's transfer tax is the statute's $0.75 per $100 from each of buyer and seller,
the taxes New Hampshire levies none of say so, and Indiana, whose sites refuse automated use, has no rate and a reason
on every line instead of a zero."""

import json
from pathlib import Path

import pytest
import yaml

from pipeline import fiscal as F
from pipeline import fiscal_inputs as FI

ROOT = Path(__file__).resolve().parents[2]
SPEC = yaml.safe_load((ROOT / "pipeline/fiscal_rates.yaml").read_text())["states"]
RAW = ROOT / "data/raw"


def _inputs(fips: str) -> dict:
    return json.loads((ROOT / f"validation/fiscal/inputs_{fips}.json").read_text())


def _out(fips: str) -> dict:
    return json.loads((ROOT / f"validation/fiscal/fiscal_{fips}.json").read_text())


def _pages_here(sid: str, pages: list[str]) -> bool:
    return all((RAW / sid / p).is_file() for p in pages)


# ------------------------------------------------------------------------------------------------- Oklahoma
def test_oklahoma_brackets_reproduce_the_tax_commission_amounts():
    r = SPEC["40"]["rates"]["personal_income_tax"]
    pay = {"single": [(1000, 2.50), (2500, 13.75), (3750, 35.63), (4900, 67.25), (7200, 153.50)],
           "joint": [(2000, 5.00), (5000, 27.50), (7500, 71.25), (9800, 134.50), (14400, 307.00)]}
    for status, rows in pay.items():
        br = r["brackets"][status]
        assert br[-1] == [None, 0.0475] and [b[1] for b in br] == [0.0025, 0.0075, 0.0175, 0.0275, 0.0375, 0.0475]
        for top, amount in rows:
            tax, lo = 0.0, 0.0
            for hi, rate in br:
                t = top if hi is None else min(top, hi)
                if t > lo:
                    tax += (t - lo) * rate
                lo = hi if hi is not None else lo
            assert abs(tax - amount) < 0.006, (status, top)
    assert r["standard_deduction"] == {"single": 6350, "joint": 12700} and r["exemption"] == {"single": 1000, "joint": 2000}
    assert SPEC["40"]["rates"]["sales_use_tax_state"]["value"] == 0.045


def test_oklahoma_effective_rate_for_a_county_household():
    inp = F.Inputs(_inputs("40"))
    g = "40109"
    c = inp.d["income_basis"]["counties"][g]
    y, m = c["median_household_income"], c["married_couple_share"]

    def tax(status):  # the published schedule: "Pay $153.50 plus 4.75% over $7,200" (single), "$307.00 plus 4.75% over $14,400" (joint)
        ti = y - {"single": 6350 + 1000, "joint": 12700 + 2000}[status]
        return {"single": 153.50 + 0.0475 * (ti - 7200), "joint": 307.00 + 0.0475 * (ti - 14400)}[status] / y
    assert abs(inp.pit(g) - (m * tax("joint") + (1 - m) * tax("single"))) < 1e-9
    assert 0.03 < inp.pit(g) < 0.0475


@pytest.mark.skipif(not _pages_here("fiscal_ok_tax_rates", ["sales-use-tax.html", "pay-taxes.html", "511-Pkt.pdf", "Currentcsv.csv"]), reason="Oklahoma rate pages not fetched here")
def test_oklahoma_pages_still_say_it():
    rt, recs = FI.rates("40", {g: c["name"] for g, c in _inputs("40")["counties"].items()})
    assert set(rt["rates"]) == {"personal_income_tax", "sales_use_tax_state"} and len(rt["local_sales_tax"]) == 74
    committed = {f["file"]: f["sha256"] for f in _inputs("40")["files"] if f["source"] == "fiscal_ok_tax_rates"}
    assert {r["file"]: r["sha256"] for r in recs} == committed


def test_oklahoma_outputs_count_sales_and_income_and_say_why_not_transfer():
    out = _out("40")
    st = out["scenarios"]["current_law"]["state"]
    assert {"sales_use_tax_on_materials", "income_tax_on_construction_wages"} <= set(st["one_time_five_year"]["state"])
    assert set(st["annual_revenue_at_build_out"]["state"]) == {"total"}
    t = out["state_tax_lines"]["state/realty_transfer_tax_on_resales"]
    assert t["status"] == "not worked out" and "refuses automated access" in t["why"]
    assert out["inputs"] == "validation/fiscal/inputs_40.json" and _inputs("40")["run"]["run_id"] == json.loads((ROOT / "docs/generated/runs/ok.json").read_text())["run_id"]


# --------------------------------------------------------------------------------------------- New Hampshire
def test_new_hampshire_transfer_tax_is_the_statute_rate_from_buyer_and_seller():
    r = SPEC["33"]["rates"]["realty_transfer_tax_state"]
    assert r["value"] == 2 * 0.75 / 100
    assert any("$.75 per $100" in x for x in r["must_contain"]) and any("shall apply to both the purchaser" in x for x in r["must_contain"])
    assert set(SPEC["33"]["rates"]) == {"realty_transfer_tax_state"}  # no sales, income or local transfer rate
    assert set(SPEC["33"]["levies_none"]) == {"sales_use_tax_state", "personal_income_tax", "local_sales_tax", "realty_transfer_tax_local"}


@pytest.mark.skipif(not _pages_here("fiscal_nh_tax_rates", ["rsa_78-b.htm", "rsa_77.htm", "rsa_77-b.htm", "nhtoc_v.htm"]), reason="New Hampshire statute pages not fetched here")
def test_new_hampshire_pages_still_say_it():
    rt, recs = FI.rates("33")
    assert rt["rates"]["realty_transfer_tax_state"]["value"] == 0.015 and set(rt["levies_none"]) == set(SPEC["33"]["levies_none"])
    committed = {f["file"]: f["sha256"] for f in _inputs("33")["files"] if f["source"] == "fiscal_nh_tax_rates"}
    assert {r["file"]: r["sha256"] for r in recs} == committed


def test_new_hampshire_outputs_say_levies_none_and_count_the_transfer_tax():
    out = _out("33")
    stl = out["state_tax_lines"]
    for k in ("state/sales_use_tax_on_materials", "state/income_tax_on_construction_wages", "county/local_sales_tax_on_materials",
              "municipality/local_sales_tax_on_materials", "municipality/realty_transfer_tax_on_resales"):
        assert stl[k]["status"] == "levies none", k
    assert set(out["scenarios"]) == {"current_law", "adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark"}
    for k, s in out["scenarios"].items():
        st = s["state"]
        assert set(st["one_time_five_year"]["state"]) == {"total"} and st["one_time_five_year"]["state"]["total"]["p90"] == 0, k
        assert st["annual_revenue_at_build_out"]["state"]["realty_transfer_tax_on_resales"]["p50"] > 0, k
        assert "municipality" not in st["annual_revenue_at_build_out"] or "realty_transfer_tax_on_resales" not in st["annual_revenue_at_build_out"]["municipality"], k


# --------------------------------------------------------------------------------------------------- Indiana
def test_indiana_has_no_rate_and_a_reason_on_every_line():
    assert SPEC["18"]["rates"] == {}
    nr = SPEC["18"]["not_read"]
    assert "terms allow personal use only" in nr["_all"] and "refuses automated access" in nr["_all"]
    out = _out("18")
    stl = out["state_tax_lines"]
    for k in ("state/sales_use_tax_on_materials", "state/income_tax_on_construction_wages", "state/realty_transfer_tax_on_resales",
              "county/local_income_tax_on_construction_wages", "municipality/realty_transfer_tax_on_resales"):
        assert stl[k]["status"] == "not worked out" and stl[k]["why"], k
    for s in out["scenarios"].values():
        assert s["state"]["one_time_five_year"]["state"] == {"total": {"p10": 0, "p50": 0, "p90": 0}}
    assert any(x.startswith("State tax rates: Indiana's tax rates are not read") for x in out["not_available"])
    ev = json.loads((ROOT / "validation/fiscal/in_rates_terms_evidence.json").read_text())["reads"]["fiscal_in_tax_rates"]
    assert any(r["url"] == "https://www.in.gov/core/terms_of_use.html" and r["verdict"] == "read" for r in ev)
    assert any(r["url"].startswith("https://iga.in.gov/") and r["verdict"] == "refused by guard" for r in ev)


def test_states_with_neither_keep_no_status_block():
    for fips in ("42",):
        assert "state_tax_lines" not in _out(fips)


# ------------------------------------------------------------------------------- county sales tax (D-417)
@pytest.mark.parametrize("fips,sid,page,n_run", [("40", "fiscal_ok_tax_rates", "Currentcsv.csv", 74), ("20", "fiscal_ks_tax_rates", "pub17001026.xlsx", 102)])
def test_county_sales_tax_tables(fips, sid, page, n_run):
    inp = _inputs(fips)
    ls = inp["rates"]["local_sales_tax"]
    assert len(ls) == n_run and all(r["level"] == "county" and r["label"] == "measured" and 0 <= r["value"] < 0.05 for r in ls.values())
    assert set(ls) <= set(inp["counties"])
    if (RAW / sid / page).is_file():
        tab, unmatched = FI.county_sales_table(fips, SPEC[fips]["local_sales_tax_table"], sid, {g: c["name"] for g, c in inp["counties"].items()})
        assert tab == {g: r["value"] for g, r in ls.items()} and unmatched == inp["rates"]["local_sales_tax_table"]["table_counties_not_in_the_run"]
    out = _out(fips)
    assert out["scenarios"]["current_law"]["state"]["one_time_five_year"]["county"]["local_sales_tax_on_materials"]["p50"] > 0
    assert out["state_tax_lines"]["municipality/local_sales_tax_on_materials"]["status"] == "not worked out"


def test_county_sales_table_spot_rates():
    assert _inputs("40")["rates"]["local_sales_tax"]["40001"]["value"] == 0.0175  # ADAIR COUNTY 1.75%
    assert _inputs("20")["rates"]["local_sales_tax"]["20001"]["value"] == 0.0125  # Allen County 0.0125


def test_oklahoma_income_tax_note():
    assert _out("40")["tax_line_notes"] == {"state/income_tax_on_construction_wages": "Uses the latest schedule the Oklahoma Tax Commission publishes (2025); any later rate change is not counted."}
