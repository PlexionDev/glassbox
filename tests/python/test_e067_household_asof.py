"""E-067 as-of household growth: vintage choice by information date, cohort change ratios, lookup parsing (no network)."""

import math

import polars as pl

from adapters.national import census_acs_seq_headship as acs
from pipeline import e067_household_asof as E


def test_vintage_public_on_information_date():
    got = {x["origin"]: (x["pep_vintage"], x["acs_vintage"]) for x in E.plan()}
    assert got == {2010: (2009, 2009), 2011: (2011, 2010), 2012: (2011, 2011), 2013: (2012, 2012), 2014: (2013, 2013),
                   2016: (2015, 2015), 2018: (2017, 2017), 2019: (2018, 2018)}
    for x in E.plan():  # nothing released after the information date
        assert x["pep_public_from"] <= x["info_date"]


def test_ratios_reproduce_the_last_estimate():
    p0 = [1000.0 + 37 * g for g in range(18)]
    true_r = [1.0 + 0.01 * ((g % 5) - 2) for g in range(18)]
    path = E.project(p0, true_r, 3)
    r = E.solve_ratios(p0, path[3], 3)
    assert all(abs(a - b) < 1e-6 for a, b in zip(r, true_r))


def test_ratios_clipped():
    p0 = [100.0] * 18
    p1 = [400.0] * 18
    r = E.solve_ratios(p0, p1, 1)
    assert max(r) == E.CLIP[1]


def test_household_growth_zero_for_a_stationary_county():
    # every group 1000 and ratios 1 except the 85+ inflow: build a county whose estimate does not change
    p = [1000.0] * 17 + [5000.0]
    rows = [{"geoid": "99001", "year": y, "agegrp": g + 1, "population": int(v)} for y in (2010, 2015) for g, v in enumerate(p)]
    rates = pl.DataFrame([{"geoid": "99001", "band": b, "rate": 0.5} for b in E.BAND_GROUPS])
    out = E.household_growth(pl.DataFrame(rows), rates, 2010, 2015)
    assert out.height == 1 and abs(out["H"][0]) < 1e-3


def test_headship_rates_fill_from_state():
    hs = pl.DataFrame({"geoid": ["01001", "01003"], "band": ["15_24", "15_24"], "householders": [10.0, None], "population": [100.0, 50.0]})
    r = E.headship_rates(hs).sort("geoid")
    assert r["rate"].to_list()[0] == 0.1 and r["filled"].to_list() == [False, True] and math.isclose(r["rate"][1], 10 / 150)


def test_lookup_parsing_checks_labels():
    head = "File ID,Table ID,Sequence Number,Line Number,Start Position,Total Cells in Table,Total Cells in Sequence,Table Title,Subject Area\n"
    pop = ["Total:", "Male:", "Under 5 years", "5 to 9 years", "10 to 14 years", "15 to 17 years", "18 and 19 years", "20 years",
           "21 years", "22 to 24 years", "25 to 29 years", "30 to 34 years", "35 to 39 years", "40 to 44 years", "45 to 49 years",
           "50 to 54 years", "55 to 59 years", "60 and 61 years", "62 to 64 years", "65 and 66 years", "67 to 69 years",
           "70 to 74 years", "75 to 79 years", "80 to 84 years", "85 years and over"]
    pop = pop + ["Female:"] + pop[2:]
    hh = ["Total:", "Owner occupied:"] + [f"Householder {x}" for x in acs.HH_LABELS] + ["Renter occupied:"] + [f"Householder {x}" for x in acs.HH_LABELS]
    lines = [head, "ACSSF,B01001,2,,7,49 CELLS,,SEX BY AGE,Age-Sex\n"] + [f"ACSSF,B01001,2,{i},,,,{t},\n" for i, t in enumerate(pop, 1)]
    lines += ["ACSSF,B25007,96,,62,21 CELLS,,TENURE BY AGE OF HOUSEHOLDER,Housing\n"] + [f"ACSSF,B25007,96,{i},,,,{t},\n" for i, t in enumerate(hh, 1)]
    cells = acs._cells("".join(lines), 2009)
    assert cells["B25007"]["_seq"] == 96 and cells["B25007"]["15_24"] == [62 - 1 + 3 - 1, 62 - 1 + 13 - 1]
    assert cells["B01001"]["85_plus"] == [6 + 25 - 1, 6 + 49 - 1]
