"""E-123 lagged rental vacancy: report choice by information date, Table 3 parsing (text and xlsx), the gap, the
BIFF8 helpers (no network)."""

import datetime as dt
import struct

import openpyxl
import pytest

from adapters.national import census_hvs_state_rvr_asof as hvs
from adapters.national import xls_biff8 as xb
from pipeline import e123_rental_vacancy as E


def test_public_date_rule():
    assert hvs.public_date(2010, None) == dt.date(2011, 6, 1)  # undated: conservative 1 June of V + 1
    assert hvs.public_date(2010, dt.date(2011, 1, 18)) == dt.date(2011, 6, 1)  # saved earlier: still 1 June
    assert hvs.public_date(2010, dt.date(2011, 8, 3)) == dt.date(2011, 9, 1)  # re-saved later: from then
    assert hvs.public_date(2018, dt.date(2019, 2, 19), dt.date(2019, 4, 4)) == dt.date(2019, 6, 1)
    assert hvs.public_date(2018, None, dt.date(2019, 12, 4)) == dt.date(2020, 1, 1)


def test_report_as_of_each_start_year():
    pub = {v: hvs.public_date(v, None) for v in hvs.VINTAGES}
    for o in E.START_YEARS:
        v = E.report_as_of(E.info_date(o), pub)
        assert v == o and pub[v] <= E.info_date(o)
    assert E.report_as_of(dt.date(2013, 4, 23), pub) == 2011  # Houston retrocast: the 2012 report counts from June 2013
    pub[2012] = dt.date(2013, 9, 1)  # a report re-saved after its information date falls back a year
    assert E.report_as_of(E.info_date(2012), pub) == 2011
    with pytest.raises(ValueError):
        E.report_as_of(dt.date(2004, 1, 1), pub)


def _rates(v):
    return {f: {y: 5.0 + (y - 1986) * 0.1 + int(f) / 100 for y in range(1986, v + 1)} for f in hvs.STATE_NAMES}


def _txt(v):
    r = _rates(v)
    out = [f"Table 3.  Rental Vacancy Rates, by State:  1986 to {v}", ""]
    years = list(range(1986, v + 1))
    for i in range(0, len(years), 6):
        blk = years[i:i + 6]
        hdr = []
        for y in blk:
            hdr.append(str(y))
            if y == 2002:
                hdr.append("2002\\r")
        out += ["", "                          " + "     ".join(hdr), "", "United States........     7.3"]
        for f, n in hvs.STATE_NAMES.items():
            vals = []
            for y in blk:
                vals.append(f"{r[f][y]:.1f}")
                if y == 2002:
                    vals.append(f"{r[f][y] + 1:.1f}")  # revised column
            dots = "." if f == "11" else "......"
            out.append(f"{n}{dots}     " + "     ".join(vals))
    out += ["", "\\r Revised."]
    return "\r\n".join(out) + "\r\n"


def test_clean_text_report(tmp_path):
    (tmp_path / "ann05t3.txt").write_text(_txt(2005), encoding="latin-1")
    t = hvs.clean(tmp_path, 2005)
    assert len(t["rates"]) == 51 and t["last_year"] == 2005 and t["revised_years"] == [2002]
    want = _rates(2005)
    assert t["rates"]["11"][2004] == pytest.approx(round(want["11"][2004], 1))  # DC's single-dot label
    assert t["rates"]["06"][2002] == pytest.approx(round(want["06"][2002] + 1, 1))  # the revised column wins


def test_clean_xlsx_report_and_footnoted_year(tmp_path):
    v = 2025
    r = _rates(v)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "A"
    ws.append([f"Table 3. Rental Vacancy Rates, by State: 1986 to {v}"])
    years = list(range(1986, v + 1))
    for i in range(0, len(years), 8):
        blk = years[i:i + 8]
        ws.append([None, *[f"{y}*" if y == 2025 else (" 1989r1" if y == 1989 else y) for y in blk]])
        for f, n in hvs.STATE_NAMES.items():
            ws.append([n + "......", *[r[f][y] for y in blk]])
    ws.append(["Source: U.S. Census Bureau, Current Population Survey/Housing Vacancy Survey, March 24, 2026."])
    wb.save(tmp_path / "ann25t_3.xlsx")
    t = hvs.clean(tmp_path, v)
    assert t["rates"]["42"][2025] == pytest.approx(r["42"][2025]) and t["source_date"] == dt.date(2026, 3, 24)
    assert t["revised_years"] == [1989]


def test_gap_is_two_year_level_minus_own_15_year_mean():
    v = 2010
    tab = {"last_year": v, "rates": {f: {y: float(y - 1990) for y in range(1986, v + 1)} for f in hvs.STATE_NAMES}}
    g = E.gaps(tab)
    # two-year level (19 + 20) / 2 = 19.5; 15-year mean of 6 ... 20 = 13
    assert g["42"]["x"] == pytest.approx(6.5) and set(g) == set(E.STATES)


def test_rk_and_sst_continue():
    assert xb._rk((1234 << 2) | 2) == 1234
    assert xb._rk((1234 << 2) | 3) == pytest.approx(12.34)
    hi = struct.unpack("<Q", struct.pack("<d", 7.5))[0] >> 32
    assert xb._rk(hi & 0xFFFFFFFC) == 7.5
    # two strings; the second's characters cross into a CONTINUE record, which restarts with a flags byte (16-bit chars)
    first = struct.pack("<II", 2, 2) + struct.pack("<HB", 3, 0) + b"abc" + struct.pack("<HB", 4, 0) + b"de"
    cont = b"\x01" + "fg".encode("utf-16-le")
    assert xb._sst([first, cont]) == ["abc", "defg"]


def test_biff8_rejects_non_ole(tmp_path):
    p = tmp_path / "x.xls"
    p.write_bytes(b"not an ole file" * 40)
    with pytest.raises(ValueError, match="OLE2"):
        xb.read(p)
    assert xb.last_saved(p) is None


def test_grid_is_fixed_before_results():
    assert E.BETA_GRID[0] == -0.15 and E.BETA_GRID[-1] == 0.10 and len(E.BETA_GRID) == 101
    assert E.N0 == 2000 and E.MEAN_YEARS == 15 and E.H == 5 and E.SEED == 123


def test_rk_negative_integer():
    assert xb._rk(((-7) << 2) & 0xFFFFFFFF | 2) == -7
    assert xb._rk(((-250) << 2) & 0xFFFFFFFF | 3) == pytest.approx(-2.5)


RAW = E.RAW


@pytest.mark.skipif(not (RAW / "ann14t_3.xls").exists() or not (RAW / "ann15t_3.xlsx").exists(), reason="raw HVS files not fetched")
def test_xls_report_equals_next_xlsx_report_where_they_overlap():
    a, b = hvs.clean(RAW, 2014)["rates"], hvs.clean(RAW, 2015)["rates"]
    assert all(a[s][y] == b[s][y] for s in a for y in a[s])
