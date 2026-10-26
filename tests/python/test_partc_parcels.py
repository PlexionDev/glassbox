"""Part C record-level acquisition (D-304): field filter, gated year-built reader, geometry reduction, clause evaluation.
Offline: no request is made (pytest-socket)."""

import csv
import gzip
import json
import subprocess
from pathlib import Path

import pytest

from pipeline import partc_parcels as P

ROOT = Path(__file__).resolve().parents[2]


def test_every_county_plan_keeps_no_personal_field():
    plan = P.plan()
    assert len(plan) == 11
    for a in plan.values():
        P.check_field_lists(a)  # raises on a personal-looking kept name or a non-year gated field
        assert not any(P.PERSONAL.search(P.field_name(f)) for f in a["fields_kept"])


def test_keep_fields_drops_everything_not_listed():
    rec = {"PARCEL": "1", "LAND_USE": "1101", "OWN1": "A PERSON", "ADDR1": "1 MAIN ST", "SALE_DATE": 0, "YEAR_BUILT": 2015}
    assert P.keep_fields(rec, ["PARCEL", "LAND_USE"]) == {"PARCEL": "1", "LAND_USE": "1101"}


@pytest.mark.parametrize("bad", ["OWNER1", "OWN2", "OWNER_NAME", "MAILING_ADDRESS_1", "CARE_OF", "GRANTOR", "SITUS", "LastSalePr", "Name", "owner_1",
                                 "mailing_zip", "location"])
def test_keep_fields_refuses_personal_names(bad):
    with pytest.raises(P.Stop):
        P.keep_fields({bad: "x"}, ["PARCEL", bad])


def test_gated_list_holds_year_built_only():
    a = {"county": "X", "fields_kept": ["PARCEL"], "fields_gated": ["YEAR_BUILT", "YR_REM"]}
    with pytest.raises(P.Stop):
        P.check_field_lists(a)


def _gated(tmp_path: Path, years) -> Path:
    p = tmp_path / "g.csv.gz"
    with gzip.open(p, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["key", "year_built"])
        for i, y in enumerate(years):
            w.writerow([str(i), "" if y is None else y])
    return p


def test_reader_withholds_years_from_the_window_start(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "REGISTERED", tmp_path / "absent.json")
    p = _gated(tmp_path, [1950, 2009, 2010, 2024, None, 0])
    got = P.read_year_built("42000", p)
    assert got == {"0": 1950, "1": 2009, "2": None, "3": None, "4": None, "5": None}  # withheld looks like missing


def test_reader_opens_only_at_the_scoring_commit(tmp_path, monkeypatch):
    reg = tmp_path / "e186.json"
    reg.write_text(json.dumps({"experiment": "E-186"}))
    monkeypatch.setattr(P, "REGISTERED", reg)
    p = _gated(tmp_path, [2009, 2015])
    assert P.read_year_built("42000", p) == {"0": 2009, "1": None}  # registered but not scored
    reg.write_text(json.dumps({"experiment": "E-186", "scoring_commit": "abc123"}))
    assert P.read_year_built("42000", p) == {"0": 2009, "1": 2015}


def test_reader_has_no_count_of_withheld_values():
    assert not [n for n in dir(P) if "withheld" in n.lower() or n.lower().startswith("count")]


def test_window_matches_the_registration():
    reg = json.loads(P.DRAFT.read_text())
    assert P.DRAFT == P.REGISTERED  # the draft became the registration (D-305)
    assert reg["window"]["start"] == P.WINDOW_START == min(reg["test_set"]["origins"]) + 1
    assert reg["experiment"] == "E-186" and reg["registered"] == "2026-10-26" and reg["gate"] == "report_only"


def test_square_area_and_centroid():
    # a square of 0.001 degrees at latitude 40: about 364 ft by 279 ft
    lon0, lat0, d = -77.0, 40.0, 0.001
    ring = [[lon0, lat0], [lon0, lat0 + d], [lon0 + d, lat0 + d], [lon0 + d, lat0]]  # clockwise (ArcGIS outer ring)
    lon, lat, area = P.ring_area_centroid([ring])
    assert abs(lon - (lon0 + d / 2)) < 1e-9 and abs(lat - (lat0 + d / 2)) < 1e-9
    ft_deg = P.EARTH_R_FT * 3.141592653589793 / 180
    import math
    want = (d * ft_deg) * (d * ft_deg * math.cos(math.radians(lat0 + d / 2)))
    assert abs(area - want) / want < 1e-3
    hole = [[lon0 + d / 4, lat0 + d / 4], [lon0 + 3 * d / 4, lat0 + d / 4], [lon0 + 3 * d / 4, lat0 + 3 * d / 4], [lon0 + d / 4, lat0 + 3 * d / 4]]
    _, _, a2 = P.ring_area_centroid([ring, hole])
    assert abs(a2 - 0.75 * want) / want < 1e-3


def test_audit_residential_clauses_parse():
    audit = json.loads(P.AUDIT.read_text())
    for r in audit["counties"]:
        if r["tier"] in ("P1", "P2"):
            c = r["candidates"][r["chosen"]]
            P.clause_fn(c["residential_clause"]["where"])
            # every field the clause reads is kept, so the sanity check can run on the records
            kept = {P.field_name(f) for f in P.plan()[r["geoid"]]["fields_kept"]}
            for t in __import__("re").split(r"\s+AND\s+", c["residential_clause"]["where"]):
                assert P._TERM.match(t)["f"] in kept, (r["county"], t)


def test_clause_evaluation():
    f = P.clause_fn("LAND_USE='1101' AND STYLE NOT IN ('10','09',' ')")
    assert f({"LAND_USE": "1101", "STYLE": "01"}) and not f({"LAND_USE": "1101", "STYLE": "09"}) and not f({"LAND_USE": "1102", "STYLE": "01"})
    g = P.clause_fn("LAND_USE_1 IN (101,110,111)")
    assert g({"LAND_USE_1": "101"}) and g({"LAND_USE_1": "110.0"}) and not g({"LAND_USE_1": "120"})
    h = P.clause_fn("category_code='1' AND building_code_description LIKE 'DET%'")
    assert h({"category_code": "1", "building_code_description": "DET 2 STY"}) and not h({"category_code": "1", "building_code_description": "ROW 2 STY"})


def test_record_folders_are_git_ignored():
    for p in ("data/partc_parcels/42001/parcels.csv.gz", "data/partc_parcels/gated/42041_year_built.csv.gz"):
        r = subprocess.run(["git", "check-ignore", "-q", p], cwd=ROOT)
        assert r.returncode == 0, p


def test_manifest_carries_no_record_or_personal_value():
    if not P.MANIFEST.exists():
        pytest.skip("no acquisition yet")
    m = json.loads(P.MANIFEST.read_text())
    text = json.dumps(m)
    assert "year_built\":" not in text.replace("\"fields_gated\"", "")  # no year values, only field names
    for g, rec in m["counties"].items():
        assert not any(P.PERSONAL.search(f) for f in rec.get("fields_kept", [])), g
        for pg in rec.get("pages", []) + rec.get("gated_pages", []):
            assert set(pg) <= {"url_template", "offset", "sha256", "bytes", "rows"}, (g, sorted(pg))


# --------------------------------------------------------------------------- the added states (D-306, E-187 draft)


def test_every_added_state_plan_keeps_no_personal_or_construction_field():
    plan = P.ms_plan()
    assert plan, "the E-187 draft lists the added states"
    dated = ("date", "upd", "revis", "transf", "permit", "insp", "sale", "edit", "_yr", "year")
    for st, a in plan.items():
        P.check_field_lists({"county": st, "fields_kept": a["fields_kept"], "fields_gated": a["fields_gated"]})
        assert not any(P.PERSONAL.search(f) for f in a["fields_kept"]), st
        assert not [f for f in a["fields_kept"] if any(x in f.lower() for x in dated)], st
        assert all(c["where"] for c in a["counties"]), st


def test_added_states_exclude_sealed_and_tuning_counties():
    from pipeline.sealed import is_sealed
    plan = P.ms_plan()
    geoids = [c["geoid"] for a in plan.values() for c in a["counties"]]
    assert not {"37183", "37063", "26081", "27053", "48453", "41051", "48201"} & set(geoids)
    assert not [g for g in geoids if is_sealed(g, 2025)]


def test_added_state_reader_waits_for_e187(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "REGISTERED", tmp_path / "e186.json")
    (tmp_path / "e186.json").write_text(json.dumps({"experiment": "E-186", "scoring_commit": "abc123"}))
    monkeypatch.setattr(P, "MS_REGISTERED", tmp_path / "e187.json")
    p = _gated(tmp_path, [2009, 2015])
    assert P.read_year_built("55025", p) == {"0": 2009, "1": None}  # E-186 scored does not open an E-187 county
    (tmp_path / "e187.json").write_text(json.dumps({"experiment": "E-187", "scoring_commit": "def456"}))
    assert P.read_year_built("55025", p) == {"0": 2009, "1": 2015}


def test_greater_than_clause_and_record_rule():
    ok = P.clause_fn("PROPCLASS = '1' AND IMPVALUE > 0")
    assert ok({"PROPCLASS": "1", "IMPVALUE": "120000.0"}) and not ok({"PROPCLASS": "1", "IMPVALUE": "0.0"})
    assert not ok({"PROPCLASS": "1", "IMPVALUE": ""})
    rule = P.ms_plan()["NC"]["residential"]
    f = P._record_rule(rule)
    assert f({"parusedesc": "SINGLE FAMILY RESIDENTIAL"}) and f({"parusedesc": "1.01-SFD Dwelling"})
    assert not f({"parusedesc": "VACANT RESIDENTIAL"}) and not f({"parusedesc": "TOWN HOUSE  SFR"}) and not f({"parusedesc": ""})


def test_added_state_year_fields_are_gated_names():
    for f in ("YR_CONSTR", "structyear", "YEARBLT", "YR_BLT", "year_built"):
        assert P.YEAR_FIELD.match(f)


def test_amendment_1_rules_read_county_codes():
    nc = P._record_rule(P.ms_rule("NC", "37081"))
    assert nc({"parusedesc": "RESIDENTIAL", "improvval": "150000.0"}) and nc({"parusedesc": "D-Dwelling", "improvval": "1"})
    assert not nc({"parusedesc": "RESIDENTIAL", "improvval": "0.0"}) and not nc({"parusedesc": "VACANT RESIDENTIAL", "improvval": "5"})
    mn = P._record_rule(P.ms_rule("MN", "27059"))
    assert mn({"useclass1": "1A-Residential Homestead", "dwell_type": "", "emv_bldg": "200000"})
    assert mn({"useclass1": "Non-Comm Seasonal Residential Recreational", "dwell_type": "", "emv_bldg": "1"})
    assert not mn({"useclass1": "Residential 1-3 Units Previously SRR", "dwell_type": "", "emv_bldg": "1"})
    assert not mn({"useclass1": "201", "dwell_type": "", "emv_bldg": "1"})
    assert P.ms_rule("NY", "36081")["where"].startswith("BLDG_STYLE") and "'260'" in P.ms_rule("NY", "36001")["where"]


def test_amendment_3_adds_nebraska_with_the_same_rules():
    plan = P.ms_plan()
    assert "NE" in plan and plan["NE"]["fields_gated"] == ["BuildingYear"]
    assert P.ms_rule("NE")["where"] == "Property_Parcel_Type = '01' AND Property_Parcel_Status = '01'"
    assert not [c for c in plan["NE"]["counties"] if c["geoid"][:2] != "31"]
