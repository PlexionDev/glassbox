"""PUMS bedrooms x household size adapter: committed county cross-tab, plus the aggregation steps on synthetic records."""

import zipfile
from pathlib import Path

import polars as pl

from adapters.national import census_pums_mismatch as pums

SAMPLE = Path("data/sample/census_pums_bedrooms")
SOURCE = {"id": "census_pums_bedrooms", "fetch": {"vintage": 2024, "states": ["pa", "nh"]}}


def test_fixture_schema_and_coverage():
    df = pums.clean(SAMPLE, SOURCE)
    assert df.columns == ["geoid", "tenure", "age_band", "bedrooms", "persons", "households"]
    assert set(df["geoid"].str.slice(0, 2).unique()) == {"42", "33"}
    assert df["geoid"].n_unique() == 77  # 67 PA + 10 NH counties
    assert set(df["tenure"].unique()) == {"owner_occupied", "renter_occupied"}
    assert set(df["age_band"].unique()) == set(pums.AGE_BANDS)
    assert df["bedrooms"].min() == 0 and df["bedrooms"].max() == 5
    assert df["persons"].min() == 1 and df["persons"].max() == 5
    assert (df["households"] > 0).all()


def test_totals_match_published_tenure_counts():
    df = pums.clean(SAMPLE, SOURCE)
    # ACS 2020-2024 B25003: Pennsylvania 5,274,853 occupied homes, New Hampshire 555,822.
    pa = df.filter(pl.col("geoid").str.starts_with("42"))["households"].sum()
    nh = df.filter(pl.col("geoid").str.starts_with("33"))["households"].sum()
    assert abs(pa / 5_274_853 - 1) < 0.01 and abs(nh / 555_822 - 1) < 0.01


def test_allegheny_older_owners_by_bedrooms_and_size():
    df = pums.clean(SAMPLE, SOURCE).filter(
        pl.col("geoid") == "42003", pl.col("tenure") == "owner_occupied", pl.col("age_band") == "75_84")
    assert df["households"].sum() > 30_000
    three_bed = df.filter(pl.col("bedrooms") == 3)
    one_person = three_bed.filter(pl.col("persons") == 1)["households"].sum()
    two_person = three_bed.filter(pl.col("persons") == 2)["households"].sum()
    assert one_person > 0 and two_person > one_person * 0.5  # many small households in 3-bedroom homes


def _write_zip(path: Path, rows: list[str]) -> None:
    header = "RT,SERIALNO,DIVISION,PUMA,REGION,STATE,ADJHSG,ADJINC,WGTP,NP,TYPEHUGQ,BDSP,TEN,HHLDRAGEP"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("psam_h99.csv", "\n".join([header, *rows]) + "\n")


def test_aggregation_on_synthetic_records(tmp_path):
    # PUMA 00100 covers county 99001 (tract 000100) and county 99002 (tract 000200); homes split 3:1 for owners.
    _write_zip(tmp_path / "csv_hzz.zip", [
        "H,1,1,00100,1,99,1,1,10,2,1,3,1,78",   # owner, 75-84, 3 bedrooms, 2 persons, weight 10
        "H,2,1,00100,1,99,1,1,4,1,1,0,3,30",    # renter, under 35, studio, 1 person, weight 4
        "H,3,1,00100,1,99,1,1,5,7,1,9,2,90",    # owner, 85+, bedrooms top-coded to 5, size to 5+
        "H,4,1,00100,1,99,1,1,0,3,1,2,1,50",    # zero weight: dropped
        "H,5,1,00100,1,99,1,1,6,0,1,2,,50",     # vacant: dropped
        "H,6,1,00100,1,99,1,1,7,1,3,,,",        # group quarters: dropped
    ])
    (tmp_path / pums.REL_NAME).write_text("STATEFP,COUNTYFP,TRACTCE,PUMA5CE\n99,001,000100,00100\n99,002,000200,00100\n")
    (tmp_path / "acsdt5y2024-b25003.dat").write_text(
        "GEO_ID|B25003_E001|B25003_M001|B25003_E002|B25003_M002|B25003_E003|B25003_M003\n"
        "1400000US99001000100|100|5|75|5|25|5\n1400000US99002000200|100|5|25|5|75|5\n")
    src = {"fetch": {"vintage": 2024, "states": ["zz"]}}
    df = pums.aggregate(tmp_path, src)  # internal labels; clean() renames them owner_occupied / renter_occupied
    owners = df.filter(pl.col("tenure") == "owner")
    assert owners["households"].sum() == 15  # 10 + 5, split 3:1 between the counties
    c1 = owners.filter(pl.col("geoid") == "99001", pl.col("age_band") == "75_84").row(0, named=True)
    assert (c1["bedrooms"], c1["persons"], c1["households"]) == (3, 2, 7.5)
    top = owners.filter(pl.col("geoid") == "99002", pl.col("age_band") == "85_plus").row(0, named=True)
    assert (top["bedrooms"], top["persons"], top["households"]) == (5, 5, 1.25)
    renters = df.filter(pl.col("tenure") == "renter")
    assert renters["households"].sum() == 4
    assert renters.filter(pl.col("geoid") == "99002")["households"].sum() == 3  # renters split 1:3
