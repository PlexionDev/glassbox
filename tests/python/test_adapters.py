"""Pipeline adapters parse the committed fixtures (data/sample/) correctly.

Expected values are checked against the published source files.
"""

from pathlib import Path

import polars as pl
import pytest

from adapters.national import bls_ppi, census_acs, census_bps, fhfa_hpi, fhfa_land, ntd, treasury_yields
from pipeline.run import load_sources

SAMPLE = Path("data/sample")
SOURCES = {s["id"]: s for s in load_sources()}


def test_bps_pennsylvania_counts():
    df = census_bps.clean(SAMPLE / "census_bps_county", SOURCES["census_bps_county"])
    # Fixtures hold Pennsylvania plus 2021+ reference rows: California (ADU) and
    # Multnomah County, OR (missing middle) and Montgomery County, MD (TOD anchor).
    # and 2021+ Florida rows (the commercial-land anchor New Hampshire's ledger law reads).
    assert set(df["state_fips"].unique()) == {"42", "33", "44", "06", "41", "24", "09", "12"}
    ri = df.filter(pl.col("state_fips") == "44")
    assert ri.group_by("year").len()["len"].unique().to_list() == [5]  # Rhode Island's 5 counties every year
    assert df.filter(pl.col("state_fips") == "41")["geoid"].unique().to_list() == ["41051"]
    pa = df.filter(pl.col("state_fips") == "42")
    assert pa.group_by("year").len()["len"].unique().to_list() == [67]  # 67 PA counties every year
    alleg = df.filter(pl.col("geoid") == "42003", pl.col("year") == 2024).row(0, named=True)
    # Census BPS co2024a.txt, Allegheny County: 1,356 + 18 + 22 + 1,603 units.
    assert (alleg["units_1"], alleg["units_2"], alleg["units_34"], alleg["units_5p"]) == (1356, 18, 22, 1603)
    assert alleg["units_total"] == 2999


def test_bps_connecticut_planning_regions_continuous_2000_2025():
    df = census_bps.clean(SAMPLE / "census_bps_county", SOURCES["census_bps_county"])
    ct = df.filter(pl.col("state_fips") == "09")
    regions = [f"09{c}" for c in range(110, 200, 10)]
    assert sorted(ct["geoid"].unique().to_list()) == regions  # old counties (09001-09015) are gone
    for g in regions:
        assert ct.filter(pl.col("geoid") == g)["year"].sort().to_list() == list(range(2000, 2026))
    capitol = ct.filter(pl.col("geoid") == "09110", pl.col("year") == 2023).row(0, named=True)
    assert capitol["county_name"] == "Capitol Planning Region"
    assert capitol["units_total"] == 1843  # BPS co2023a.txt, published region row (kept as published)


def test_bps_connecticut_regions_sum_to_old_counties():
    """Town sums by planning region equal the BPS old-county totals in every pre-2023 year (no gap)."""
    raw = SAMPLE / "census_bps_county"
    source = SOURCES["census_bps_county"]
    df = census_bps.clean(raw, source).filter(pl.col("state_fips") == "09")
    measures = [f"{m}_{g}" for m in ("bldgs", "units", "value") for g in census_bps.GROUPS]
    for year in range(2000, 2023):
        old = pl.DataFrame(census_bps.parse_file(raw / f"co{year}a.txt")).filter(pl.col("state_fips") == "09")
        assert old["geoid"].max() < "09100"  # published under the 8 old counties
        assert df.filter(pl.col("year") == year).select(measures).sum().row(0) == old.select(measures).sum().row(0), year


def test_bps_connecticut_town_sums_match_published_regions():
    """The town-to-region rule reproduces the region rows BPS publishes for 2023-2025."""
    raw = SAMPLE / "census_bps_county"
    crosswalk = census_bps.parse_crosswalk(raw / census_bps.CROSSWALK)
    assert len(crosswalk) == 169  # 169 towns nest in 9 planning regions
    published = census_bps.clean(raw, SOURCES["census_bps_county"]).filter(pl.col("state_fips") == "09")
    for year in (2023, 2024, 2025):
        towns = pl.DataFrame(census_bps.ct_regions({year: census_bps.parse_place_file(raw / f"ne{year}a.txt")}, crosswalk))
        a = towns.sort("geoid").select("geoid", "units_1", "units_2", "units_34", "units_5p", "value_1", "value_5p")
        b = published.filter(pl.col("year") == year).sort("geoid").select(a.columns)
        assert a.equals(b), year


def test_bps_totals_are_sum_of_structure_sizes():
    df = census_bps.clean(SAMPLE / "census_bps_county", SOURCES["census_bps_county"])
    total = df["units_1"] + df["units_2"] + df["units_34"] + df["units_5p"]
    assert (df["units_total"] == total).all()
    assert (df["units_total"] >= 0).all()


def test_acs_state_and_counties():
    df = census_acs.clean(SAMPLE / "census_acs5_county", SOURCES["census_acs5_county"])
    pa_counties = df.filter(pl.col("summary_level") == "050", pl.col("state_fips") == "42")
    assert pa_counties.height == 67
    assert df.filter(pl.col("geoid").is_in(["06", "41051"])).height == 2  # reference rows
    assert df.filter(pl.col("summary_level") == "050", pl.col("state_fips") == "44").height == 5  # Rhode Island
    pa = df.filter(pl.col("geoid") == "42").row(0, named=True)
    assert pa["housing_units"] == 5_806_452
    counties = pa_counties
    # County housing units sum to the state total (ACS is internally consistent).
    assert counties["housing_units"].sum() == pa["housing_units"]
    # Units-in-structure categories sum to the table total.
    parts = [c for c in df.columns if c.startswith("units_") and not c.endswith("_moe") and c != "units_in_structure_total"]
    assert (counties.select(pl.sum_horizontal(parts)).to_series() == counties["units_in_structure_total"]).all()


def test_acs_annotation_codes_become_null(tmp_path):
    (tmp_path / "acsdt5y2024-b25077.dat").write_text(
        "GEO_ID|B25077_E001|B25077_M001\n0500000US42999|-666666666|-222222222\n")
    df = census_acs.read_table(tmp_path / "acsdt5y2024-b25077.dat", "b25077")
    assert df["median_value_usd"].to_list() == [None]


def test_fhfa_reads_below_notes_block():
    df = fhfa_hpi.clean(SAMPLE / "fhfa_hpi_county", SOURCES["fhfa_hpi_county"])
    row = df.filter(pl.col("geoid") == "42003", pl.col("year") == 2024).row(0, named=True)
    assert row["hpi"] == pytest.approx(777.57)
    assert row["annual_change_pct"] == pytest.approx(5.25)
    assert df["geoid"].str.len_chars().unique().to_list() == [5]


def test_treasury_annual_means():
    df = treasury_yields.clean(SAMPLE / "treasury_daily_yields", SOURCES["treasury_daily_yields"])
    y2024 = df.filter(pl.col("year") == 2024).row(0, named=True)
    assert y2024["ust_10y_pct"] == pytest.approx(4.208, abs=0.001)
    assert y2024["trading_days"] == 250
    assert y2024["partial_year"] is False
    assert df.filter(pl.col("year") == 2026).row(0, named=True)["partial_year"] is True  # the 2026 file runs to Oct 2026
    # 30-year bond was not issued 2002–2006: those years are null or partial, never zero.
    assert (df["ust_30y_pct"].drop_nulls() > 0).all()


def test_ntd_pennsylvania_agencies():
    df = ntd.clean(SAMPLE / "dot_ntd_agency_service", SOURCES["dot_ntd_agency_service"])
    assert set(df["state_abbr"].unique()) == {"PA", "NH", "RI"}
    top = df.filter(pl.col("report_year") == 2025).sort("unlinked_passenger_trips", descending=True).row(0, named=True)
    assert "Southeastern Pennsylvania" in top["agency"]


def test_bls_ppi_annual_averages():
    df = bls_ppi.clean(SAMPLE / "bls_ppi_residential_inputs", SOURCES["bls_ppi_residential_inputs"])
    assert df["year"].min() == 2015
    y2025 = df.filter(pl.col("year") == 2025).row(0, named=True)
    assert y2025["months"] == 12 and y2025["partial_year"] is False
    # Single-family inputs, Dec 2014 = 100; 2025 average from the BLS API.
    assert 140 < y2025["ppi_res_inputs_single_family"] < 165
    assert df.filter(pl.col("partial_year"))["year"].to_list() in ([], [2026])


def test_bls_requests_respect_the_ten_year_window():
    reqs = bls_ppi.requests(SOURCES["bls_ppi_residential_inputs"])
    for _, _, body in reqs:
        assert int(body["endyear"]) - int(body["startyear"]) <= 9
        assert set(body["seriesid"]) == set(bls_ppi.SERIES)


def test_gazetteer_land_area():
    from adapters.national import census_gazetteer
    df = census_gazetteer.clean(SAMPLE / "census_gazetteer_counties", SOURCES["census_gazetteer_counties"])
    assert df.height > 3000 and df["geoid"].str.len_chars().unique().to_list() == [5]
    phila = df.filter(pl.col("geoid") == "42101").row(0, named=True)
    assert 130 < phila["land_sqmi"] < 140  # Philadelphia ≈ 134 sq mi of land
    assert df.filter(pl.col("geoid").str.starts_with("091")).height == 9  # CT planning regions


def test_new_hampshire_demo_state_in_fixtures():
    df = census_bps.clean(SAMPLE / "census_bps_county", SOURCES["census_bps_county"])
    nh = df.filter(pl.col("state_fips") == "33")
    assert nh.group_by("year").len()["len"].unique().to_list() == [10]  # NH's 10 counties every year


def test_qcew_county_jobs():
    from adapters.national import bls_qcew
    df = bls_qcew.clean(SAMPLE / "bls_qcew_county", SOURCES["bls_qcew_county"])
    alle = df.filter(pl.col("geoid") == "42003", pl.col("year") == 2024).row(0, named=True)
    assert 600_000 < alle["employment"] < 750_000  # Allegheny ≈ 671k jobs (2024)
    assert set(df["year"].unique()) >= {2019, 2024}


def test_hcd_adu_aggregates_only():
    from adapters.national import hcd_apr_adu
    df = hcd_apr_adu.clean(SAMPLE / "hcd_apr_adu_county", SOURCES["hcd_apr_adu_county"])
    assert df.columns == ["county_name", "year", "adu_permits"]  # no record-level fields
    assert df["county_name"].n_unique() == 58
    # Tuning counties only (D-082): the hold-out counties' 2020-2023 rows are the ADU final test set and stay unread.
    from pipeline import crossval
    tun = df.filter((pl.col("year") == 2023) & ~pl.col("county_name").is_in(sorted(crossval.locked("adu_uptake"))))
    crossval.assert_adu_tuning_rows(tun, "adapter test")
    assert 12_000 < tun["adu_permits"].sum() < 35_000
    assert "GROUP BY" in hcd_apr_adu.SQL and "APN" not in hcd_apr_adu.SQL.upper()


def test_fhfa_land_county_and_tract_tables():
    c = fhfa_land.clean(SAMPLE / "fhfa_land_county", SOURCES["fhfa_land_county"])
    assert c.height == 74 and set(c["state_fips"].unique()) == {"42", "33"}
    assert c["geoid"].str.len_chars().unique().to_list() == [5]
    assert (c.drop_nulls("land_value_quarter_acre_std")["land_value_quarter_acre_std"] > 0).all()
    t = fhfa_land.clean(SAMPLE / "fhfa_land_tract", SOURCES["fhfa_land_tract"])
    assert t.height == 40 and t["geoid"].str.starts_with("48201").all() and t["geoid"].str.len_chars().unique().to_list() == [11]


def test_fhfa_land_pads_fips_and_reads_missing_values(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cross-Section Counties "
    ws.append([None, None, None, "All Single-Family Parcels"])
    ws.append(["State", "County", "FIPS", "Land Value", "Per Acre", "Share", "Lot", "Sqft", "Std", "As-is"])
    ws.append(["Alabama", "Autauga County", 1001, 23400, ".", 0.163, 24560, 1770, 150300, 150300])
    wb.save(tmp_path / fhfa_land.FILENAME)
    df = fhfa_land.clean(tmp_path, {"table": "fhfa_land_county"})
    row = df.row(0, named=True)
    assert row["geoid"] == "01001" and row["state_fips"] == "01"
    assert row["land_value_per_acre"] is None and row["land_value_quarter_acre_std"] == 23400
