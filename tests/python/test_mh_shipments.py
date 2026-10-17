"""Manufactured-home shipments to states (pipeline/mh_shipments.py; E-087): parser on an in-memory table, and the
committed file's shape."""

import json
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest

from pipeline import mh_shipments as m


def _table(states: dict[str, list]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Annual Shipments to States"])
    ws.append(["State", "2026", "2025", "2024", "2023", "2022", "2021", "2020"])
    for name, vals in states.items():
        ws.append([name, *vals])
    ws.append(["Destination Pending", 1, 1, 1, 1, 1, 1, 1])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_parse_reads_2021_2025_and_skips_other_rows():
    rows = {name: [9, 5, 4, 3, 2, 1, 99] for name in m.FIPS}
    rows["Pennsylvania"] = [1082, 1923, 1681, 1685, 2088, 1779, 1648]
    out = m.parse(_table(rows))
    assert out["42"]["shipments"] == {"2021": 1779, "2022": 2088, "2023": 1685, "2024": 1681, "2025": 1923}
    assert out["42"]["mean_2021_2025"] == 1831.2
    assert len(out) == len(m.FIPS)


def test_parse_blank_and_dash_are_zero_other_text_refused():
    rows = {name: [9, 5, 4, 3, 2, 1, 99] for name in m.FIPS if name != "District of Columbia"}
    rows["Hawaii"] = [8, 4, None, "-", 9, 5, 11]
    out = m.parse(_table(rows))
    assert out["15"]["shipments"] == {"2021": 5, "2022": 9, "2023": 0, "2024": 0, "2025": 4}
    rows["Hawaii"] = [8, 4, "(S)", 0, 9, 5, 11]
    with pytest.raises(SystemExit):
        m.parse(_table(rows))


def test_parse_refuses_a_missing_state():
    rows = {name: [9, 5, 4, 3, 2, 1, 99] for name in m.FIPS if name not in ("District of Columbia", "Wyoming")}
    with pytest.raises(SystemExit):
        m.parse(_table(rows))


def test_parse_refuses_a_changed_layout():
    with pytest.raises(SystemExit):
        m.parse(_table({"Pennsylvania": [1, 2, 3, 4, 5, 6, 7]}))


def test_committed_file():
    d = json.loads(Path("validation/manufactured_shipments.json").read_text())
    assert d["years"] == [2021, 2022, 2023, 2024, 2025]
    assert d["url"].startswith("https://www2.census.gov/")
    assert len(d["sha256_xlsx"]) == 64
    for fips, s in d["states"].items():
        assert fips in m.FIPS.values()
        assert s["mean_2021_2025"] == round(sum(s["shipments"].values()) / 5, 1)
