"""E-126 mortgage delinquency: vintage choice by information date, the stand-in lag, the rise, the adapter (no network)."""

import datetime as dt

import pytest

from adapters.national import cfpb_mortgage_delinquency as mpt
from pipeline import e126_delinquency as E


def test_publication_lags_and_public_dates():
    assert mpt.publication_lag_months("2017-03") == 7
    assert E.LMAX == 9  # thru 2017-06 (March 2018) and thru 2025-03 (December 2025)
    assert mpt.public_date("2017-03") == dt.date(2017, 11, 1)
    assert mpt.vintage_as_of(dt.date(2017, 10, 31)) is None
    assert mpt.vintage_as_of(dt.date(2017, 11, 1)) == "2017-03"
    assert mpt.vintage_as_of(dt.date(2017, 11, 1), "county") is None  # 2017-03 county files incomplete
    for v, pub in mpt.VINTAGES.items():
        k = int(pub[:4]) * 12 + int(pub[5:7])  # month after publication (1-based month -> 0-based index + 1)
        assert mpt.public_date(v) == dt.date(k // 12, k % 12 + 1, 1)


def test_every_information_date_uses_only_what_was_public():
    for o in E.CYCLE_YEARS:
        d = E.info_date(o)
        v, last, standin = E.last_public_month(d)
        if standin:
            assert d < mpt.public_date(E.STANDIN) and v == E.STANDIN
            k = int(last[:4]) * 12 + int(last[5:7]) - 1 + E.LMAX + 1  # month index when `last` counts public
            assert dt.date(k // 12, k % 12 + 1, 1) <= d
        else:
            assert mpt.public_date(v) <= d and last == v
    # start years 2005-2007 see no 2008 data; 2008-2020 see August of the start year
    assert E.last_public_month(E.info_date(2007))[1] == "2007-08"
    assert E.last_public_month(E.info_date(2008))[1] == "2008-08"
    assert E.last_public_month(E.info_date(2017)) == ("2017-09", "2017-09", False)
    assert E.last_public_month(E.info_date(2019)) == ("2019-12", "2019-12", False)
    assert E.last_public_month(E.info_date(2020)) == ("2020-09", "2020-09", False)  # 2020-12 published June 2021: public 1 July


def test_rise_and_one_sided_signal():
    ser = {f"2009-{m:02d}": v for m, v in zip(range(1, 13), [3, 3, 3, 3, 4, 5, 5, 5, 5, 5, 5, 5])}
    assert E.rise_for(ser, 2009) == pytest.approx(2.0)
    tables = {"2017-03": {s: {f"{y}-{m:02d}": (2.0 if m <= 3 else 1.0) for y in range(2008, 2018) for m in range(1, 13)} for s in E.STATES}}
    rec = E.signal_at(E.info_date(2010), tables)
    assert rec["standin"] and rec["year"] == 2010
    assert all(v["x"] == 0.0 and v["rise"] == pytest.approx(-1.0) for v in rec["states"].values())  # falling: no drift
    rec = E.signal_at(E.info_date(2006), tables)
    assert rec["year"] is None and all(v["x"] == 0.0 for v in rec["states"].values())


def test_adapter_reads_state_rows_and_quoted_fips(tmp_path):
    head = "RegionType,Name,FIPSCode," + ",".join(f"2008-{m:02d}" for m in range(1, 13))
    for tag, val in (("30-89DaysLate", "1.5"), ("90-plusDaysLate", "0.5")):
        rows = [head, "National,United States,-----," + ",".join([val] * 12),
                "State,Alabama,'01'," + ",".join([val] * 11 + ["NA"])]
        (tmp_path / f"StateMortgagesPercent-{tag}-thru-2017-03.csv").write_text("\n".join(rows) + "\n")
    df = mpt.clean(tmp_path, "2017-03", "state")
    assert set(df["geoid"]) == {"01"} and df.height == 12
    s = E.state_series(df)
    assert s["01"]["2008-01"] == pytest.approx(2.0) and "2008-12" not in s["01"]


def test_adapter_refuses_an_html_page(tmp_path):
    for tag in ("30-89DaysLate", "90-plusDaysLate"):
        (tmp_path / f"StateMortgagesPercent-{tag}-thru-2017-03.csv").write_text("<!DOCTYPE html>\n<html></html>\n")
    with pytest.raises(ValueError, match="HTML"):
        mpt.clean(tmp_path, "2017-03", "state")


def test_march_vintage_uses_the_previous_august():
    # 2023-03 vintage public 1 Nov 2023: August 2023 not in it, so Y = 2022
    tables = {"2023-03": {s: {f"{y}-{m:02d}": 1.0 for y in range(2008, 2024) for m in range(1, 13) if (y, m) <= (2023, 3)} for s in E.STATES}}
    rec = E.signal_at(dt.date(2023, 12, 6), tables)
    assert rec["vintage"] == "2023-03" and not rec["standin"] and rec["year"] == 2022


def test_drift_sign_and_fit_leave_out():
    # actual below the production median: a rise must lower the median (beta > 0 fits better than 0)
    rows = [{"o": 2009, "s": "01", "g": "01001", "a": 50.0, "m": 100.0, "ym": [20.0] * 5},
            {"o": 2008, "s": "04", "g": "04001", "a": 1000.0, "m": 100.0, "ym": [20.0] * 5}]
    sig = {"start_years": {"2009": {"states": {"01": {"x": 1.0}, "04": {"x": 1.0}}}, "2008": {"states": {"01": {"x": 1.0}, "04": {"x": 1.0}}}}}
    cells = E.cell_sums(rows, sig)
    assert cells[(2009, "01")][E.BETA_GRID.index(0.1)] < cells[(2009, "01")][0]
    f = E.fit_beta(cells, [2009], None)
    assert f["national"] > 0
    # leaving out the only informative state (or its start year) gives beta 0, whatever the other cells say
    assert E.fit_beta(cells, [2009], "01")["national"] == 0.0
    assert E.fit_beta(cells, [2008], None)["national"] == 0.0  # 2008 cell wants a rise in the median: beta >= 0 floor


def test_adapter_refuses_non_numeric_values(tmp_path):
    head = "RegionType,Name,FIPSCode,2008-01"
    for tag in ("30-89DaysLate", "90-plusDaysLate"):
        (tmp_path / f"StateMortgagesPercent-{tag}-thru-2017-03.csv").write_text(f"{head}\nState,Alabama,'01',1.2x\n")
    with pytest.raises(ValueError, match="neither numeric"):
        mpt.clean(tmp_path, "2017-03", "state")
