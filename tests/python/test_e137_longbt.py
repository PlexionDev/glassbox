"""E-137 stage 1 parsers: BPS state files (sealed state-years dropped at parse), HVS text reports 1995-2004, April
file public rule. Offline (synthetic fixtures)."""

from __future__ import annotations

from pipeline import e137_longbt as m

HEAD = ("Survey,FIPS,Region,Division,State,,1-unit,,,2-units,,,3-4 units,,,5+ units,,,1-unit rep,,,2-units rep,,,3-4 units rep,,,5+ units rep\n"
        "Date,State,Code,Code,Name," + ",".join(["Bldgs,Units,Value"] * 8) + "\n\n")


def _row(date: str, fips: str, name: str, units: tuple[int, int, int, int]) -> str:
    vals = []
    for u in units:
        vals += [u, u, 999999]  # bldgs, units, value: value must never be read as units
    return f"{date},{fips},1,2,{name}," + ",".join(map(str, vals + [0] * 12)) + "\n"


def test_state_file_units_and_seal(tmp_path):
    p = tmp_path / "st2019a.txt"
    p.write_text(HEAD + _row("2019", "42", "Pennsylvania", (10, 2, 3, 40)) + _row("2019", "26", "Michigan", (5, 5, 5, 5)))
    out = m.parse_state_file(p, 2019)
    assert out == {"42": 55.0}  # Michigan 2019 holds a sealed county-year (Kent County from 2018): dropped at parse
    p2 = tmp_path / "st2017a.txt"
    p2.write_text(HEAD + _row("2017", "26", "Michigan", (5, 5, 5, 5)))
    assert m.parse_state_file(p2, 2017) == {"26": 20.0}


def test_state_year_sealed():
    assert m.state_year_sealed("30", 2024) and not m.state_year_sealed("30", 2023)
    assert m.state_year_sealed("37", 2021) and not m.state_year_sealed("37", 2020)
    assert not m.state_year_sealed("42", 2025)


def test_old_hvs_report(tmp_path):
    names = sorted(m.hvs.STATE_NAMES.items())
    lines = ["Table 3.  Rental Vacancy Rates, by State:  1986 to 1995", "",
             "                       1986    1987    1988    1989   1989/r   1990", "",
             "United States.......    7.3     7.7     7.7     7.1     7.4     7.2"]
    for _, n in names:
        lines.append(f"{n[:10]:.<20}    5.0     5.0     6.0     6.0     6.5     7.0")
    lines += ["", "                       1991    1992    1993   1993\\r    1994    1995", ""]
    for _, n in names:
        lines.append(f"{n:.<20}    8.0     8.0     9.0     9.5     7.0     6.0")
    p = tmp_path / "ann95t3.txt"
    p.write_text("\n".join(lines) + "\n")
    t = m.parse_old_hvs(p, 1995)
    assert len(t["rates"]) == 51 and t["revised_years"] == [1989, 1993]
    ct = t["rates"]["09"]  # "Connecticu" (cut short) matched by prefix
    assert ct[1989] == 6.5 and ct[1993] == 9.5 and ct[1995] == 6.0 and min(ct) == 1986
    assert t["rates"]["51"][1990] == 7.0 and t["rates"]["54"][1990] == 7.0  # Virginia and West Virginia kept apart


def test_april_public():
    assert m.april_public(2010, "2016-09-30 09:16")  # re-posted in the 2016 migration
    assert m.april_public(2024, "2024-05-20 16:34")
    assert not m.april_public(2025, "2025-06-25 16:30")
    assert not m.april_public(2025, None)
