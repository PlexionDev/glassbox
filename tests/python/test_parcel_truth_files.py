"""D-363 phase 2: parcel-truth counts rebuilt from the publishers' files use the original query definitions.

No network and no downloaded file: the checks run on the committed truth rows, the committed counts record and small
rows written here. The counts themselves were taken once from the files (pipeline/parcel_truth_files.py count).
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import yaml

from pipeline import parcel_truth_count as C
from pipeline import parcel_truth_files as F
from pipeline.where_clause import WhereError, compile_where, fields_of

ROOT = Path(__file__).resolve().parents[2]
TRUTH = json.loads((ROOT / "validation/eligible_lots_truth.json").read_text())
COUNTS = json.loads((ROOT / "validation/parcel_truth_files/counts.json").read_text())["states"]
RECOVERED = ("WA", "VT", "WI", "CT", "NJ")


def _query(row: dict) -> dict:
    return {k: v[0] for k, v in parse_qs(urlparse(row["query_url"]).query).items()}


def test_every_recovered_state_is_counted_with_its_recorded_where_clause():
    """The clause applied to each file is the one in the truth rows' original service query, character for character."""
    for st in ("WA", "VT", "WI", "NJ"):
        rows = [r for r in TRUTH["rows"] if r["state"] == st]
        assert rows and {_query(r)["where"] for r in rows} == {COUNTS[st]["where"]}, st


def test_county_key_is_the_original_group_by_field():
    """Same county keys: the field the file is grouped by is the original query's groupBy field (Connecticut's
    service grouped by town; its file is grouped by planning region, the field the original roll-up produced)."""
    for st in ("WA", "VT", "WI", "NJ"):
        r = next(r for r in TRUTH["rows"] if r["state"] == st)
        assert _query(r)["groupByFieldsForStatistics"].split(",")[0] == C.STATES[st]["key"] == COUNTS[st]["county_key"], st
    ct = next(r for r in TRUTH["rows"] if r["state"] == "CT")
    assert "Town_Name" in _query(ct)["groupByFieldsForStatistics"] and set(C.CT_COG.values()) == {r["geoid"] for r in TRUTH["rows"] if r["state"] == "CT"}


def test_where_clauses_select_exactly_what_sql_selects():
    """The recorded clauses on rows built to sit on each side of every condition."""
    nj = compile_where("PROP_CLASS='2' AND DWELL=1 AND (PCLQCODE IS NULL OR PCLQCODE NOT LIKE 'C%')")
    assert nj({"PROP_CLASS": "2", "DWELL": 1, "PCLQCODE": None})
    assert nj({"prop_class": "2", "dwell": 1.0, "pclqcode": "Q"})
    assert not nj({"PROP_CLASS": "2", "DWELL": 1, "PCLQCODE": "C0001"})
    assert not nj({"PROP_CLASS": "2", "DWELL": 2, "PCLQCODE": None})
    assert not nj({"PROP_CLASS": "4A", "DWELL": 1, "PCLQCODE": None})
    assert not nj({"PROP_CLASS": "2", "DWELL": None, "PCLQCODE": None})  # unknown is not selected
    wi = compile_where("PROPCLASS='1' AND IMPVALUE>0")
    assert wi({"PROPCLASS": "1", "IMPVALUE": 5.0}) and not wi({"PROPCLASS": "1", "IMPVALUE": 0})
    assert not wi({"PROPCLASS": "1,2", "IMPVALUE": 5}) and not wi({"PROPCLASS": None, "IMPVALUE": 5})
    vt = compile_where("PROPTYPE='PARCEL' AND CAT IN ('R1','R2')")
    assert vt({"PROPTYPE": "PARCEL", "CAT": "R2"}) and not vt({"PROPTYPE": "PARCEL", "CAT": "R3"})
    assert not vt({"PROPTYPE": "ROW_ROAD", "CAT": "R1"}) and not vt({"PROPTYPE": "PARCEL", "CAT": None})
    wa = compile_where("LANDUSE_CD=11")
    assert wa({"LANDUSE_CD": 11}) and wa({"LANDUSE_CD": "11"}) and not wa({"LANDUSE_CD": 12}) and not wa({"LANDUSE_CD": None})
    assert compile_where("NOT (A = 1)")({"A": 2}) and not compile_where("NOT (A = 1)")({"A": None})
    assert compile_where("A LIKE 'x_z'")({"A": "xyz"}) and not compile_where("A LIKE 'x_z'")({"A": "XYZ"})
    assert fields_of("PROPTYPE='PARCEL' AND CAT IN ('R1','R2')") == {"proptype", "cat"}
    with pytest.raises(WhereError):
        compile_where("A ~ 1")


def test_lot_bins_use_the_truth_file_edges():
    assert [C.bin_of(a) for a in (0.1149, 0.115, 0.2499, 0.25, 0.999, 1.0, 9.99, 10.0, 0, None)] == [
        "lt_0115", "b0115_025", "b0115_025", "b025_1", "b025_1", "b1_10", "b1_10", "ge_10", "missing", "missing"]
    assert C.TO_ACRES["sqft"](43560.0) == 1.0 and abs(C.TO_ACRES["m2"](4046.8564224) - 1.0) < 1e-12


def test_connecticut_rule_follows_the_recorded_codes():
    """sf_codes: single-family descriptions, not vacant, condo, PUD or exempt; generic towns: occupancy 1, not condo."""
    assert C.ct_explicit("Single Fam  MDL-01") and C.ct_explicit("ONE FAMILY") and C.ct_explicit("1-Family") and C.ct_explicit("Res Dwelling")
    assert not C.ct_explicit("Single Family Vacant") and not C.ct_explicit("Condo Single Fam") and not C.ct_explicit("Residential") and not C.ct_explicit(None)
    assert C.ct_generic("Residential", "1.0", "PARCEL") and C.ct_generic(None, "1", None)
    assert not C.ct_generic("Residential", "2.0", "PARCEL") and not C.ct_generic("Residential", "1.0", "CONDO") and not C.ct_generic("Commercial", "1", "PARCEL")


def test_truth_rows_carry_the_file_counts_and_their_source():
    by = {r["geoid"]: r for r in TRUTH["rows"]}
    for st in RECOVERED:
        s = COUNTS[st]
        assert s["sha256"] and s["url"] == F.FILES[st]["url"]
        for g, c in s["counties"].items():
            r = by[g]
            assert (r["sf_parcels"], r["total_parcels"], r["lot_bins_acres"]) == (c["sf_parcels"], c["total_parcels"], c["lot_bins_acres"]), g
            assert r["counted_from_file_d363"]["sha256"] == s["sha256"] and r["counted_from_file_d363"]["file"] == s["url"], g
            assert sum(c["lot_bins_acres"].values()) == c["sf_parcels"], g


def test_counts_record_holds_no_parcel_record():
    text = (ROOT / "validation/parcel_truth_files/counts.json").read_text()
    for word in ("OWNER", "owner_name", "SITEADRESS", "SITUS_ADDRESS", "PAMS_PIN", "PARCELID"):
        assert word not in text, word


def test_d363_ledger_drops_and_holds_out_by_host():
    led = TRUTH["removed_d363"]
    assert led["dropped"]["by_state"] == {"IN": 92, "MA": 14, "OH": 71, "UT": 6} and led["dropped"]["rows"] == 183
    assert led["held_out"]["by_state"] == {"NY": 5} and led["recovered_from_files"]["by_state"] == {"CT": 9, "NJ": 21, "VT": 14, "WA": 39, "WI": 72}
    assert led["rows_before"] == 420 and led["rows_after"] == 232 == len(TRUTH["rows"])
    states = {r["state"] for r in TRUTH["rows"]}
    assert not states & {"IN", "OH", "MA", "UT"}
    assert not any("cityofnewyork" in (r.get("query_url") or "") for r in TRUTH["rows"])
    assert all(r.get("terms_d363") for r in TRUTH["rows"] if r["state"] in ("MD", "DC"))


def test_registry_rows_for_every_copy_used():
    rows = {r["dataset"]: r for r in yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["datasets"]}
    hosts = {e["host"] for e in yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["hosts"]}
    for st, f in F.FILES.items():
        row = rows[f["dataset"]]
        assert row["url"] == f["url"] and urlparse(f["url"]).hostname in hosts | {"www.arcgis.com"}, st
