"""City permit-level truth (W2, D-107, E-076): adapters classify without personal fields, and every guard refuses
before a portal is contacted (sealed places and counties, unscored outcome windows, the D-082 ADU lock)."""

import datetime as dt
import json

import polars as pl
import pytest

from adapters import city_permits as C
from adapters.city_permits import austin, houston, minneapolis, pittsburgh, san_francisco
from pipeline import city_permits as CP


def fake_city(**k):
    return {"id": "x", "name": "X", "state": "99", "place_fips": "9900001", "county_fips": "99001", **k}


# --- adapters ------------------------------------------------------------------------------------------------------
def test_canonical_rejects_unknown_classes():
    with pytest.raises(ValueError):
        C.canonical([{"issue_date": "2020-01-01", "work_class": "rebuild", "structure": "1", "adu_type": "none", "status": "issued"}], fake_city())


def test_canonical_columns_hold_no_personal_fields():
    df = C.canonical([{"issue_date": "2020-03-04", "work_class": "new_building", "structure": "2", "adu_type": "none",
                       "units_added": -3, "status": "issued"}], fake_city())
    assert list(df.columns) == list(C.SCHEMA)
    assert df["units_added"].to_list() == [0]  # never negative
    assert not {"address", "owner", "name", "parcel", "apn", "description", "latitude"} & {c.lower() for c in df.columns}


def test_austin_classes():
    c = austin.classify({"permit_class": "R- 102 Secondary Apartment", "work_class": "New", "housing_units": "1", "status_current": "Final"})
    assert (c["structure"], c["adu_type"], c["units_added"], c["status"]) == ("adu", "unspecified", 1, "finaled")
    c = austin.classify({"permit_class": "C- 104 Three & Four Family Bldgs", "work_class": "New", "housing_units": "4", "status_current": "Active"})
    assert (c["structure"], c["units_added"], c["status"]) == ("3-4", 4, "issued")
    c = austin.classify({"permit_class": "R- 435 Renovations/Remodel", "work_class": "Remodel", "housing_units": "9", "adu_text": "Y", "status_current": "Final"})
    assert (c["work_class"], c["adu_type"], c["units_added"]) == ("conversion", "conversion", 1)  # remodel units are not homes added
    assert austin.classify({"permit_class": "C-1000 Commercial Remodel", "work_class": "Remodel", "housing_units": "300"}) is None
    assert "description," not in austin.SELECT and "address" not in austin.SELECT  # the text is used server-side only


def test_minneapolis_classes():
    r = {"occupancyType": "SFD", "workType": "Conversion", "dwellingUnitsNew": 2, "dwellingUnitsEliminated": 1, "status": "Closed"}
    c = minneapolis.classify(r, adu=False)
    assert (c["work_class"], c["structure"], c["units_added"], c["status"]) == ("conversion", "1", 1, "finaled")
    c = minneapolis.classify({"occupancyType": "Accessory", "workType": "New", "status": "Issued"}, adu=True)
    assert (c["structure"], c["adu_type"], c["units_added"]) == ("adu", "detached", 1)
    assert not {"applicantName", "fullName", "Display", "APN", "comments", "applicantAddress1"} & set(minneapolis.FIELDS)


def test_san_francisco_classes():
    c = san_francisco.classify({"permit_type": "3", "adu": "Y", "existing_units": "6.0", "proposed_units": "9.0", "status": "complete"})
    assert (c["work_class"], c["adu_type"], c["units_added"], c["status"]) == ("conversion", "conversion", 3, "finaled")
    c = san_francisco.classify({"permit_type": "2", "adu": "N", "existing_units": "0", "proposed_units": "3", "status": "issued"})
    assert (c["work_class"], c["structure"], c["units_added"]) == ("new_building", "3-4", 3)
    assert san_francisco.classify({"permit_type": "8", "adu": "N", "existing_units": "2", "proposed_units": "2"}) is None


def test_pittsburgh_classes_and_header():
    assert pittsburgh.classify("NEW CONSTRUCTION", "Residential - Two Family", "")["units_added"] == 2
    c = pittsburgh.classify("ADDITION / ALTERATION", "Residential - Single Family", "CONVERT BASEMENT TO ACCESSORY DWELLING UNIT")
    assert (c["structure"], c["adu_type"]) == ("adu", "conversion")
    assert pittsburgh.classify("NEW CONSTRUCTION", "Commercial", "OFFICE") is None
    cols = pittsburgh._columns(("PERMITNUMBER", "ISSUEDATE", "OWNERNAME", "TYPEOFWORKDESCRIPTION", "TYPEOFSTRUCTURE", "WORKDESCRIPTION"))
    assert cols == {"date": 1, "work": 3, "structure": 4, "desc": 5}


def test_houston_summary(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Year", "Month", "Single Family", "Multi-Family", "Residential"])
    for y, m, sf, mf in [(2013, 12, 9, 9), (2014, 1, 10, 3), (2014, 2, 12, 4)]:
        ws.append([y, m, sf, mf, sf + mf])
    wb.save(tmp_path / houston.FILENAME)
    df = houston.clean(tmp_path, 2014, 2014)
    assert CP.measure(df, "units_1_city_summary")["value"] == 22
    assert set(df["granularity"]) == {"monthly_summary"}


def test_measures():
    rows = [
        {"issue_date": "2021-01-01", "work_class": "new_building", "structure": "2", "adu_type": "none", "units_added": 2, "status": "issued"},
        {"issue_date": "2021-02-01", "work_class": "conversion", "structure": "3-4", "adu_type": "none", "units_added": 1, "status": "finaled"},
        {"issue_date": "2021-03-01", "work_class": "new_building", "structure": "3-4", "adu_type": "none", "units_added": 4, "status": "other"},
        {"issue_date": "2022-01-01", "work_class": "conversion", "structure": "adu", "adu_type": "conversion", "units_added": 1, "status": "issued"},
    ]
    df = C.canonical(rows, fake_city())
    m = CP.measure(df, "units_2_4_incl_conversions")
    assert (m["value"], m["new_buildings_only"], m["adu_units_reported_separately"]) == (3, 2, 1)  # cancelled rows out
    assert CP.measure(df, "adu_units")["by_type"] == {"conversion": 1}


# --- guards ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("city", [fake_city(state="37", place_fips="3755000", county_fips="37183"),   # Raleigh
                                  fake_city(state="53", place_fips="5367000", county_fips="53063"),   # Spokane
                                  fake_city(state="26", place_fips="2634000", county_fips="26081"),   # Grand Rapids
                                  fake_city(state="30", place_fips="3050200", county_fips="30063"),   # any Montana place
                                  fake_city(state="37", place_fips="3719000", county_fips="37063")])  # Durham (sealed county)
def test_sealed_places_and_counties_are_never_read(city):
    with pytest.raises(SystemExit, match="sealed"):
        CP.check_allowed(city, 2000, 2001)


def test_no_usable_adapter_targets_a_sealed_place():
    for cid in CP.ADAPTERS:
        assert CP.sealed_reason(CP.adapter(cid).CITY) is None, cid


def test_sealed_city_never_reaches_fetch(monkeypatch):
    called = []
    mod = type("M", (), {"CITY": fake_city(state="37", place_fips="3755000", county_fips="37183"),
                         "fetch": staticmethod(lambda *a: called.append(a)), "clean": staticmethod(lambda *a: None)})
    monkeypatch.setattr(CP, "adapter", lambda c: mod)
    with pytest.raises(SystemExit):
        CP.load("x", 2018, 2019, "test")
    assert called == []


def test_outcome_window_needs_a_committed_score(monkeypatch):
    case = {"id": "c1", "reform_date": "2019-11-08", "place": {"geoid": "9900001"}}
    monkeypatch.setattr(CP, "linked_cases", lambda city: [case])
    monkeypatch.setattr(CP, "case_scored", lambda cid: False)
    CP.check_allowed(fake_city(), 2010, 2018)  # before the reform: allowed
    with pytest.raises(SystemExit, match="sealed until its score.json"):
        CP.check_allowed(fake_city(), 2018, 2020)
    import pipeline.retrocast as R
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: True)
    monkeypatch.setattr(CP, "prereg_names_permit_truth", lambda c, city: False)
    with pytest.raises(SystemExit):  # at scoring, but the prereg did not name this source
        CP.check_allowed(fake_city(), 2020, 2024, at_scoring_case="c1")
    monkeypatch.setattr(CP, "prereg_names_permit_truth", lambda c, city: True)
    assert CP.check_allowed(fake_city(), 2020, 2024, at_scoring_case="c1")
    monkeypatch.setattr(CP, "case_scored", lambda cid: True)
    assert "c1 scored" in CP.check_allowed(fake_city(), 2020, 2024)


def test_unscored_real_case_window_refused(monkeypatch):
    """A real place case without score.json (simulated) blocks its city's outcome years."""
    monkeypatch.setattr(CP, "case_scored", lambda cid: False)
    with pytest.raises(SystemExit, match="austin_home_2023"):
        CP.check_allowed(austin.CITY, 2024, 2025)


def test_california_adu_lock():
    with pytest.raises(SystemExit, match="D-082"):
        CP.check_allowed(san_francisco.CITY, 2022, 2024)
    with pytest.raises(SystemExit, match="hold-out"):
        CP.check_allowed({**san_francisco.CITY, "county_name": "Santa Clara", "place_fips": "0668000"}, 2018, 2019)


def test_prereg_flag_requires_primary_role(tmp_path, monkeypatch):
    import pipeline.retrocast as R
    monkeypatch.setattr(R, "CASE_OUT", tmp_path)
    (tmp_path / "c").mkdir()
    (tmp_path / "c" / "prereg.json").write_text(json.dumps({"permit_level_truth": {"source": "city_permits:austin", "role": "not used"}}))
    assert not CP.prereg_names_permit_truth("c", "austin")
    (tmp_path / "c" / "prereg.json").write_text(json.dumps({"permit_level_truth": {"source": "city_permits:austin", "role": "primary"}}))
    assert CP.prereg_names_permit_truth("c", "austin")
    assert not CP.prereg_names_permit_truth("c", "minneapolis")  # another city's source does not open this one


# --- the D-107 scoring rule -----------------------------------------------------------------------------------------
def load_case(cid):
    from pipeline.retrocast import CASES
    return json.loads((CASES / f"{cid}.json").read_text())


def test_truth_for_case():
    assert CP.truth_for_case(load_case("austin_home_2023"))["source"] == "city_permits:austin"
    assert CP.truth_for_case(load_case("mpls_2040_2019"))["measure"] == "units_2_4_incl_conversions"
    assert CP.truth_for_case(load_case("portland_rip_2020")) is None  # no usable source (pending terms)
    assert CP.truth_for_case(load_case("houston_lot_size_2013")) is None  # 1-unit case, summary source
    assert CP.truth_for_case(load_case("ca_adu_2017")) is None  # state case: permit-level truth is partial


def test_prereg_refuses_bps_outcome_where_permit_truth_exists():
    from pipeline.retrocast import PERMIT_TRUTH_LOADER, permit_truth_plan
    case = {**load_case("mpls_2040_2019"), "id": "new_case"}
    with pytest.raises(SystemExit, match="permit-level truth exists"):
        permit_truth_plan(case)
    ok = permit_truth_plan({**case, "outcome": {**case["outcome"], "loader": PERMIT_TRUTH_LOADER}})
    assert ok["role"] == "primary" and ok["source"] == "city_permits:minneapolis"
    w = permit_truth_plan({**case, "outcome": {**case["outcome"], "permit_truth_waiver": "reason"}})
    assert w["role"] == "not used"
    assert permit_truth_plan(load_case("portland_rip_2020"))["source"] is None


def test_permit_truth_loader_is_gated(monkeypatch):
    from pipeline import retrocast_outcomes as O
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: False)
    with pytest.raises(SystemExit, match="sealed until prereg"):
        O.city_permit_truth(load_case("austin_home_2023"))


def test_calibration_rule():
    r = CP.calibration_rule(["San Francisco", "Los Angeles", "Alameda"])
    assert not r["adopt"] and r["covered_by_permit_level_truth"] == ["San Francisco"]
    assert CP.calibration_rule(["San Francisco"])["adopt"]
    assert not CP.calibration_rule(["San Francisco", "Santa Clara"])["adopt"]  # a hold-out county in the list


def test_city_permit_sources_stay_out_of_make_data():
    from pipeline.run import load_sources
    assert not [s for s in load_sources() if s.get("city_permits_only")]
    import yaml
    from pathlib import Path
    ids = {s["id"] for s in yaml.safe_load(Path("pipeline/sources.yaml").read_text())["sources"] if s.get("city_permits_only") and not s.get("disabled")}
    assert ids == {CP.adapter(c).CITY["source_id"] for c in CP.ADAPTERS}


def test_austin_caps_per_unit_permits_at_the_building():
    base = {"work_class": "new_building", "structure": "2", "adu_type": "none", "status": "issued"}
    rows = [{**base, "units_added": 2, "_master": "M1", "issue_date": "2024-01-01"},  # each side repeats the building's 2
            {**base, "units_added": 2, "_master": "M1", "issue_date": "2024-01-02"},
            {**base, "units_added": 1, "_master": "M2", "issue_date": "2024-01-01"},  # one permit per unit, 1 each
            {**base, "units_added": 1, "_master": "M2", "issue_date": "2024-01-01"},
            {**base, "units_added": 2, "_master": "M3", "issue_date": "2024-02-01"}]
    assert sum(r["units_added"] for r in austin.cap_by_master(rows)) == 6


def test_whole_file_sources_gate_every_year_they_hold(monkeypatch):
    """Houston's spreadsheet holds 2004 on: asking for early years must still pass the gate for every later year."""
    seen = []
    monkeypatch.setattr(CP, "check_allowed", lambda city, a, b, s=None: seen.append((a, b)) or (_ for _ in ()).throw(SystemExit("stop")))
    with pytest.raises(SystemExit):
        CP.load("houston", 2005, 2006, "test")
    assert seen == [(2004, 9999)]


def test_minneapolis_adu_filter_skips_adult():
    assert "'% ADU%'" not in minneapolis.ADU_WHERE and "'ADU%'" not in minneapolis.ADU_WHERE


def test_pittsburgh_is_dropped_from_use():
    """D-299: city_permits_pittsburgh (WPRDC) is refused by the loader and disabled in the registry; the host is not cleared."""
    import yaml
    from pipeline import source_access
    assert "pittsburgh" not in CP.ADAPTERS and "D-299" in CP.DROPPED["pittsburgh"]
    with pytest.raises(SystemExit, match="dropped from use"):
        CP.adapter("pittsburgh")
    src = next(s for s in yaml.safe_load((CP.ROOT / "pipeline/sources.yaml").read_text())["sources"] if s["id"] == "city_permits_pittsburgh")
    assert src["license_status"] == "not-usable" and "D-299" in src["disabled"]
    assert not [b for b in source_access._recorded().get("data.wprdc.org", []) if "city_permits_pittsburgh" in b]
