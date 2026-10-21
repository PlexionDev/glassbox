"""Mortgage spread derived from FHFA NMDB (pipeline/mortgage_spread.py, D-252)."""

import csv
import io
import json
import re
import zipfile

import pytest

from pipeline import mortgage_spread as m


def test_percentile_is_type_7():
    xs = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert m.pct(xs, 0.05) == pytest.approx(1.2)
    assert m.pct(xs, 0.95) == pytest.approx(4.8)
    assert m.pct([3.0], 0.5) == 3.0


def test_rule_rounds_half_up_to_a_tenth():
    assert m.r1(2.05) == 2.1 and m.r1(2.04) == 2.0 and m.r1(1.65) == 1.7
    tri = m.triangular([1.6 + 0.01 * i for i in range(101)])  # 1.60 ... 2.60
    assert tri == {"min": 1.7, "mode": 2.1, "max": 2.6}


def test_nmdb_reader_keeps_national_home_purchase_rows(tmp_path):
    cols = ["SOURCE", "FREQUENCY", "GEOLEVEL", "GEOID", "GEONAME", "MARKET", "PERIOD", "YEAR", "QUARTER", "MONTH", "SUPPRESSED", "SERIESID", "VALUE1", "VALUE2"]
    rows = [
        ["N", "Q", "National", "USA", "US", m.MARKET, "", "2001", "2", "", "0", "AVE_INTRATE", "7.1", ""],
        ["N", "Q", "National", "USA", "US", m.MARKET, "", "2001", "2", "", "0", "PCT_ARM", "12", ""],
        ["N", "Q", "National", "USA", "US", "All Mortgages (Refinance)", "", "2001", "2", "", "0", "AVE_INTRATE", "6.9", ""],
        ["N", "Q", "Census Division", "D1", "NE", m.MARKET, "", "2001", "2", "", "0", "AVE_INTRATE", "7.3", ""],
        ["N", "Q", "National", "USA", "US", m.MARKET, "", "2001", "3", "", "1", "AVE_INTRATE", "", ""],
    ]
    buf = io.StringIO()
    csv.writer(buf).writerows([cols, *rows])
    z = tmp_path / "n.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("n.csv", buf.getvalue())
    assert m.nmdb_quarters(z) == {(2001, 2): {"AVE_INTRATE": 7.1, "PCT_ARM": 12.0}}


def test_treasury_quarters_average_trading_days(tmp_path):
    (tmp_path / "daily_treasury_yield_curve_2001.csv").write_text(
        'Date,"10 Yr"\n04/02/2001,5.0\n05/01/2001,5.2\n07/02/2001,5.4\n07/03/2001,N/A\n')
    q = m.treasury_quarters(tmp_path)
    assert q[(2001, 2)] == (pytest.approx(5.1), 2) and q[(2001, 3)] == (pytest.approx(5.4), 1)


def test_committed_parameters_match_the_derivation():
    assert m.check() == []
    doc = json.loads(m.OUT.read_text())
    s = [r["spread_pp"] for r in doc["quarters"]]
    assert m.triangular(s) == doc["triangular_pp"]
    assert doc["coverage"]["covered"] and all(doc["window"]["first"][:4] <= str(y) <= doc["window"]["last"][:4] for y in doc["coverage"]["years_used"])
    text = (m.VG.read_text() + m.T1.read_text()).lower()
    assert not re.search(r"freddie|pmms|\bfred\b|mortgage30us", text)
