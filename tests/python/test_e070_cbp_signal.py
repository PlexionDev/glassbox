"""E-070 CBP builder signal: CBP year by information date, publication threshold, growth signal (no network)."""

import io
import math
import zipfile

import polars as pl

from adapters.national import census_cbp_county as cbp
from pipeline import e070_cbp_signal as E


def test_cbp_year_public_on_information_date():
    got = {x["origin"]: (x["cbp_year"], x["base_year"]) for x in E.plan()}
    assert got == {2010: (2008, 2005), 2011: (2009, 2006), 2012: (2010, 2007), 2013: (2011, 2008), 2014: (2012, 2009),
                   2016: (2014, 2011), 2018: (2016, 2013), 2019: (2017, 2014)}
    for x in E.plan():  # nothing released after the information date
        assert x["cbp_public_from"] <= x["info_date"]


def test_lag_one_would_leak():
    # CBP origin-1 is not yet public on the information date for these origins, so a uniform one-year lag is not used
    leaks = [o for o in E.ORIGINS if (o - 1) in cbp.RELEASE and E.cbp_public(o - 1) > E.info_date(o)]
    # 2014 also appears because CBP 2013 carries only an upper-bound date (CBP 2014's April 2016 release)
    assert {2010, 2011, 2013, 2018, 2019} <= set(leaks)


def _zip(tmp_path, rows: list[str]) -> None:
    head = '"fipstate","fipscty","naics","empflag","emp","est"\n'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("cbp17co.txt", head + "".join(r + "\n" for r in rows))
    (tmp_path / "cbp17co.zip").write_bytes(buf.getvalue())


def test_clean_applies_threshold_and_drops_statewide(tmp_path):
    _zip(tmp_path, ['"01","001","236115",,10,5', '"01","001","236116",,1,2', '"01","001","236118",,9,9',
                    '"01","999","236115",,50,40', '"01","003","236117",,7,3'])
    out = cbp.clean(tmp_path, {"fetch": {"year": 2017}})
    assert out.select("geoid", "naics", "est").rows() == [("01001", "236115", 5), ("01003", "236117", 3)]


def test_signal_growth_and_clip():
    est = pl.DataFrame({"year": [2017, 2014, 2017, 2014], "geoid": ["01001", "01001", "01003", "01005"],
                        "naics": ["236115"] * 4, "est": [9, 4, 50, 3]})
    s = {g: v for g, v in E.signal(est, 2017, 2014).select("geoid", "S").iter_rows()}
    assert math.isclose(s["01001"], math.log(10 / 5))
    assert s["01003"] == 1.0 and s["01005"] == -1.0  # 0 -> 50 and 3 -> 0 clipped at +/-1
