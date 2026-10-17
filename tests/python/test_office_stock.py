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
