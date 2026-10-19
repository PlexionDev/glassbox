"""G1 transition dataset (pipeline/g1_data.py; D-209, E-155): sealing at parse with poison values, national
composition, availability dates and the year-to-date quarter differences. Synthetic fixture files only; offline."""

from __future__ import annotations

import polars as pl
import pytest

from pipeline import g1_data as G
from pipeline import sealed

POISON = 987654321


def _county_line(date: str, st: str, co: str, units: int) -> str:
    vals = [units, units, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    return ",".join([date, st, co, "2", "3", "Fixture County"] + [str(v) for v in vals + vals])


def _state_line(date: str, st: str, units: int) -> str:
    vals = [units, units, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    return ",".join([date, st, "2", "3", "Fixture State"] + [str(v) for v in vals + vals])


HEADER = "Survey,FIPS,...\nDate,State,...\n \n"


def test_sealed_county_years_dropped_at_parse(tmp_path):
    f = tmp_path / "co1901c.txt"
    f.write_text(HEADER + "\n".join([_county_line("201901", "26", "081", POISON), _county_line("201901", "26", "077", 5),
                                     _county_line("201901", "42", "003", 7)]) + "\n")
    rows = G.parse_county(f, 2019)
    assert {r["geoid"] for r in rows} == {"26077", "42003"}
    assert all(r["units"] != POISON for r in rows)
    assert sealed.is_sealed("26081", 2019) and not sealed.is_sealed("26081", 2017)
    f2 = tmp_path / "co1701c.txt"
    f2.write_text(HEADER + _county_line("201701", "26", "081", 4) + "\n")
    assert [r["geoid"] for r in G.parse_county(f2, 2017)] == ["26081"]  # before the seal year it is kept


def test_sealed_state_years_dropped_at_parse(tmp_path):
    f = tmp_path / "st1901c.txt"
    f.write_text(HEADER + "\n".join([_state_line("201901", "26", POISON), _state_line("201901", "42", 9)]) + "\n")
    rows = G.parse_state(f, 2019)
    assert [r["state"] for r in rows] == ["42"]
    f2 = tmp_path / "st1701c.txt"
    f2.write_text(HEADER + _state_line("201701", "26", 3) + "\n")
    assert [r["state"] for r in G.parse_state(f2, 2017)] == ["26"]
    df = pl.DataFrame({"state": ["26"], "year": [2019]})
    with pytest.raises(AssertionError):
        G.assert_unsealed_states(df, "fixture")


def test_national_series_uses_only_never_sealed_states():
    ev = G.ever_sealed_states()
    assert ev == {r["prefix"][:2] for r in sealed.sealed_rules()}
    nat = sorted(G.STATES - ev)
    assert len(nat) == len(G.STATES) - len(ev) and not (set(nat) & ev)
    sq = pl.DataFrame({"state": nat + ["26"], "year": [2000] * (len(nat) + 1), "quarter": [1] * (len(nat) + 1),
                       "units_cm": [1] * len(nat) + [POISON], "units_ytd_diff": [1] * len(nat) + [POISON],
                       "rep_units_cm": [1] * (len(nat) + 1), "available": ["2000-05-01"] * (len(nat) + 1)})
    out = G.national_frame(sq, nat)
    assert out["units_cm"].to_list() == [len(nat)]
    # A quarter missing one state's year-to-date difference keeps its current-month sum; the year-to-date sum is null.
    sq2 = sq.with_columns(units_ytd_diff=pl.when(pl.col("state") == nat[0]).then(None).otherwise(pl.col("units_ytd_diff")))
    out2 = G.national_frame(sq2, nat)
    assert out2["units_cm"].to_list() == [len(nat)] and out2["units_ytd_diff"].to_list() == [None]


def test_availability_dates():
    assert G.monthly_available(2010, 3, "2016-09-30 09:16") == "2010-06-01"  # bulk re-post: reference month + 3
    assert G.monthly_available(2010, 12, None) == "2011-03-01"
    assert G.monthly_available(2020, 3, "2020-04-29 08:00") == "2020-04-29"
    assert G.annual_available(2019) == "2020-06-01"
    assert G.monthly_available(2006, 9, "2018-05-23 15:24") == "2006-12-01"  # a late re-post is not the first release


def test_ytd_quarter_difference_never_crosses_a_gap():
    df = pl.DataFrame({"geoid": ["1"] * 3, "year": [2010] * 3, "quarter": [1, 2, 4], "ytd_units": [10, 25, 60]})
    out = G._with_prev_quarter(df, ["geoid"]).sort("quarter")
    assert out["units_ytd_diff"].to_list() == [10, 15, None]


def test_quarterly_frames_carry_no_annual_file_fields(tmp_path, monkeypatch):
    """No look-ahead: a bridge-year quarter row (public months before that year's annual file) carries no value from
    the annual file; annual totals and monthly coverage live only in the annual frames, dated 1 June of the next year."""
    monkeypatch.setattr(G, "RAW", tmp_path)
    (tmp_path / "State").mkdir()
    (tmp_path / "County").mkdir()
    files = []
    for m in (1, 2, 3):
        n = f"st100{m}c.txt"
        (tmp_path / "State" / n).write_text(HEADER + _state_line(f"20100{m}", "42", 10) + "\n")
        files.append({"group": "state_monthly_c", "file": n, "posted": "2016-09-30 09:16"})
        n = f"co100{m}c.txt"
        (tmp_path / "County" / n).write_text(HEADER + _county_line(f"20100{m}", "42", "003", 4) + "\n")
        files.append({"group": "county_monthly_c", "file": n, "posted": "2016-09-30 09:16"})
    for kind, n, line in (("state_monthly_y", "st1003y.txt", _state_line("201003", "42", 31)),
                          ("county_monthly_y", "co1003y.txt", _county_line("201003", "42", "003", 13)),
                          ("county_monthly_y", "co1012y.txt", _county_line("201012", "42", "003", 50))):
        (tmp_path / kind.split("_")[0].title() / n).write_text(HEADER + line + "\n")
        files.append({"group": kind, "file": n, "posted": "2016-09-30 09:16"})
    (tmp_path / "State" / "st2010a.txt").write_text(HEADER + _state_line("2010", "42", 120) + "\n")
    (tmp_path / "County" / "co2010a.txt").write_text(HEADER + _county_line("2010", "42", "003", 55) + "\n")
    files += [{"group": "state_annual", "file": "st2010a.txt"}, {"group": "county_annual", "file": "co2010a.txt"}]
    sq, sa = G.state_frames(files)
    cq, ca = G.county_frames(files)
    for df, what in ((sq, "state"), (cq, "county")):
        G.assert_no_annual_fields(df, what)
        assert df["available"].to_list() == ["2010-06-01"]  # Q1 2010: March files, reference month + 3
    assert sa["available"].to_list() == ["2011-06-01"] and ca["available"].to_list() == ["2011-06-01"]
    assert ca["monthly_coverage"].to_list() == [50 / 55]
    with pytest.raises(AssertionError):
        G.assert_no_annual_fields(sq.with_columns(annual_units=pl.lit(1)), "leak")


def test_locked_family_counties_never_reach_a_g1_fit_or_score():
    locked = sorted(G.locked_counties())
    assert locked  # county-keyed families exist
    lk = locked[0]
    df = pl.DataFrame({"geoid": [lk, "42003", "26081"], "year": [2015, 2015, 2019], "units": [POISON, 3, POISON],
                       "in_locked_family": ["demand", "", ""]})
    got = G.fit_rows(df, "fixture")
    assert got["geoid"].to_list() == ["42003"]  # locked county and sealed county-year both gone
    with pytest.raises(AssertionError):
        G.assert_no_locked(df.filter(pl.col("geoid") == lk), "fixture")
    # Refused by geoid even when the flag is missing or blank.
    with pytest.raises(AssertionError):
        G.assert_no_locked(pl.DataFrame({"geoid": [lk], "year": [2015]}), "fixture")
    with pytest.raises(AssertionError):
        G.assert_no_locked(pl.DataFrame({"geoid": ["42003"], "in_locked_family": ["lot_room"]}), "fixture")
