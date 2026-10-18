"""E-122 lagged net migration: vintage choice by information date, adapters on synthetic files, rates (no network)."""

import datetime as dt
import zipfile

import pytest

from adapters.national import census_popest_components_asof as pep
from adapters.national import irs_soi_state_migration as irs
from pipeline import e122_migration as E


def test_vintage_public_before_each_information_date():
    got = {o: pep.vintage_as_of(E.info_date(o)) for o in E.START_YEARS}
    # no Vintage 2010 county totals: start year 2010 uses Vintage 2009
    assert got == {2005: 2005, 2006: 2006, 2007: 2007, 2008: 2008, 2009: 2009, 2010: 2009, **{o: o for o in range(2011, 2020)}}
    for o in E.START_YEARS:
        assert pep.public_date(got[o]) <= E.info_date(o)
        # the vintage is published before the first forecast year's permits (start year + 1) are known
        assert pep.public_date(got[o]) <= dt.date(o + 1, 12, 31)
    assert pep.vintage_as_of(dt.date(2013, 4, 23)) == 2012  # V2012 released March 2013, public 1 April
    assert pep.vintage_as_of(dt.date(2013, 3, 31)) == 2011
    assert pep.public_date(2020) == dt.date(2021, 6, 1)  # released May 2021
    assert pep.public_date(2007) == dt.date(2008, 6, 1)  # undated layout: conservative 1 June


def _co_csv(v: int, dom: str, lower: bool = False) -> str:
    b = pep.decade_base(v)
    years = range(b, v + 1)
    cols = ["SUMLEV", "STATE", "COUNTY"] + [f"POPESTIMATE{y}" for y in years] + [f"INTERNATIONALMIG{y}" for y in years] + [f"{dom}{y}" for y in years]
    rows = []
    for i in range(1, 57):
        if i in (3, 7, 14, 43, 52):
            continue
        st = f"{i:02d}"
        for lev, cty in (("040", "000"), ("050", "001")):
            rows.append([lev, st, cty] + [str(1000 + 10 * (y - b)) for y in years] + ["5"] * len(years) + ["-2"] * len(years))
    txt = "\n".join(",".join(r) for r in [cols, *rows]) + "\n"
    return txt.lower() if lower else txt


@pytest.mark.parametrize("v,dom,lower", [(2005, "INTERNALMIG", False), (2006, "INTERNALMIG", True), (2015, "DOMESTICMIG", False)])
def test_components_clean(tmp_path, v, dom, lower):
    txt = _co_csv(v, dom, lower)
    if lower:  # Vintage 2006 also drops the zero padding of its codes
        txt = "\n".join(r[1:] if r[:2] == "04" or r[:2] == "05" else r for r in txt.split("\n"))
    (tmp_path / f"co-est{v}-alldata.csv").write_text(txt)
    df = pep.clean(tmp_path, v)
    s = df.filter((df["level"] == "state") & (df["geoid"] == "06"))
    assert s.height == v - pep.decade_base(v) + 1
    assert set(s["net_mig"].to_list()) == {3} and s["partial_year"].to_list()[0] is True
    rates = E.state_rates(v, {v: df})
    yrs = [y for y in range(v - 2, v + 1) if y > pep.decade_base(v)]
    assert rates["06"]["years"] == yrs
    want = sum(3 / (1000 + 10 * (y - 1 - pep.decade_base(v))) for y in yrs) / len(yrs)
    assert abs(rates["06"]["m"] - round(want, 6)) < 1e-9


def test_components_netmig_check(tmp_path):
    txt = _co_csv(2015, "DOMESTICMIG").splitlines()
    head = txt[0] + ",NETMIG2015"
    body = [r + ",99" for r in txt[1:]]
    (tmp_path / "co-est2015-alldata.csv").write_text("\n".join([head, *body]) + "\n")
    with pytest.raises(ValueError, match="NETMIG differs"):
        pep.clean(tmp_path, 2015)


def test_irs_interstate_net_ignores_total_rows(tmp_path):
    inflow = "y2_statefips,y1_statefips,y1_state,y1_state_name,n1,n2,AGI\n"
    outflow = "y1_statefips,y2_statefips,y2_state,y2_state_name,n1,n2,AGI\n"
    states = [f"{i:02d}" for i in range(1, 57) if i not in (3, 7, 14, 43, 52)]
    for s in states:
        other = "02" if s == "01" else "01"
        # total, same-state and non-migrant rows must not count; only state-to-state rows do
        inflow += f"{s},97,XX,Total Migration-US,1,999,1\n{s},97,XX,Total Migration-Same State,1,777,1\n{s},{s},XX,Non-migrants,1,555,1\n"
        inflow += f"{s},{other},XX,Other,1,10,1\n{s},57,FR,Foreign,1,50,1\n"
        outflow += f"{s},97,XX,Total Migration-US,1,888,1\n{s},{other},XX,Other,1,4,1\n"
    inflow += "32,06,CA,California,1,100,1\n"
    outflow += "32,06,CA,California,1,40,1\n"
    buf = tmp_path / "1617migrationdata.zip"
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(zipfile.ZipInfo("x/stateinflow1617.csv", (2018, 9, 12, 0, 0, 0)), inflow)
        z.writestr(zipfile.ZipInfo("x/stateoutflow1617.csv", (2018, 10, 15, 0, 0, 0)), outflow)
    df = irs.clean(tmp_path, "1617")
    assert df.height == 51
    nv = df.filter(df["state"] == "32").row(0, named=True)
    assert (nv["inflow_exemptions"], nv["outflow_exemptions"], nv["net_domestic"]) == (110, 44, 66)
    assert irs.public_date(buf) == dt.date(2019, 5, 1)  # six months after the month after the latest member date


def test_irs_loose_member():
    assert irs.files("1718")[1] == (f"{irs.BASE}stateoutflow1718.csv", "stateoutflow1718.csv")
    with pytest.raises(ValueError):
        irs.files("1011")
