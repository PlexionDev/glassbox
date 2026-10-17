"""Office parcel counts for the office-conversion lever (E-091): count-only queries, refusal of records, committed file."""

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

import pytest

from pipeline import office_stock

ROOT = Path(__file__).resolve().parents[2]


def test_query_is_count_only():
    q = urllib.parse.parse_qs(urllib.parse.urlparse(office_stock.query_url({"MUNICODE": "101", "USEDESC": "X"})).query)
    assert q["limit"] == ["0"]
    assert q["resource_id"] == [office_stock.RESOURCE]
    assert json.loads(q["filters"][0]) == {"MUNICODE": "101", "USEDESC": "X"}
    assert "fields" not in q and "q" not in q


def test_total_reads_count_and_refuses_records():
    assert office_stock.total({"success": True, "result": {"total": 125, "records": []}}) == 125
    with pytest.raises(SystemExit):
        office_stock.total({"success": True, "result": {"total": 1, "records": [{"PARID": "x"}]}})
    with pytest.raises(SystemExit):
        office_stock.total({"success": False, "error": "nope"})


def test_committed_file_holds_counts_only():
    doc = json.loads((ROOT / "validation/office_stock.json").read_text())
    assert "CC0" in doc["licence"]
    uses = {r["use"]: r for r in doc["rows"]}
    assert set(uses) == set(office_stock.USES)
    for r in doc["rows"]:
        assert set(r) == {"use", "downtown_wards_1_2", "by_ward", "county"}
        assert r["downtown_wards_1_2"] == sum(r["by_ward"].values()) <= r["county"]
    assert uses["OFFICE-ELEVATOR -3 + STORIES"]["downtown_wards_1_2"] > 50


def test_carto_aggregate_keeps_one_row_only():
    assert office_stock.aggregate({"rows": [{"n": 13, "p50": 95.3712}]}) == {"n": 13, "p50": 95.37}
    with pytest.raises(SystemExit):
        office_stock.aggregate({"rows": [{"a": 1}, {"a": 2}]})
    doc = json.loads((ROOT / "validation/office_stock.json").read_text())
    q = doc["philadelphia"]["queries"]
    assert q["stock"]["result"]["sqft_pre1980"] <= q["stock"]["result"]["sqft"]
    assert q["sales_since_2022"]["result"]["p10"] <= q["sales_since_2022"]["result"]["p50"] <= q["sales_since_2022"]["result"]["p90"]


def test_downtown_rents_parse_and_summary():
    from pipeline import downtown_rents as dr
    head = "GEO_ID|B25111_E001|B25111_M001|B25111_E002|B25111_M002|B25111_E003|B25111_M003"
    rows = ["1400000US42003020100|1678|1|-666666666|-2|1581|1", "1400000US42003020300|2312|1|2457|1|2214|1", "1400000US99999999999|1|1|1|1|1|1"]
    t = dr.parse(("\n".join([head, *rows]) + "\n").encode())
    assert set(t) == {"42003020100", "42003020300"}
    assert t["42003020100"]["built_2020_later"] is None and t["42003020300"]["built_2010_2019"] == 2214
    s = dr.summarise(t)["pittsburgh"]
    assert s["new_vintage_medians"] == [1581, 2214, 2457] and s["min"] == 1581 and s["max"] == 2457
    doc = json.loads((ROOT / "validation/downtown_rents.json").read_text())
    assert doc["markets"]["pittsburgh"]["new_vintage_medians"] == [1581, 2214, 2457]
