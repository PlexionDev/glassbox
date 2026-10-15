"""Treasury FIO homeowners insurance: ZIP to county allocation and the committed fixture."""

from pathlib import Path

import polars as pl

from adapters.national import treasury_fio_homeowners as m

SAMPLE = Path("data/sample/treasury_fio_homeowners_zip")
SOURCE = {"id": "treasury_fio_homeowners_zip", "fetch": {"year": 2022}}


def test_allocation_and_weights_from_csv_inputs(tmp_path):
    (tmp_path / m.FIO_CSV).write_text(
        "zip,year,policy_decile,loss_ratio,premium_per_policy,nonrenewal_rate\n"
        "1001,2022,2,0.5,1000,0.01\n1002,2022,8,1.0,2000,0.03\n1003,2018,5,0.1,9999,0.5\n")
    (tmp_path / m.REL_FILE).write_text(
        "GEOID_ZCTA5_20|GEOID_COUNTY_20|AREALAND_PART\n"
        "01001|25015|100\n01002|25015|75\n01002|25011|25\n01003|25015|10\n")
    (tmp_path / m.ACS_FILE).write_text(
        "GEO_ID|B25003_E001|B25003_M001|B25003_E002|B25003_M002\n"
        "860Z200US01001|500|1|300|1\n860Z200US01002|900|1|400|1\n860Z200US01003|10|1|5|1\n")
    df = m.clean(tmp_path, SOURCE)
    c = df.filter(pl.col("geoid") == "25015").row(0, named=True)
    # Owner homes × land share: ZIP 01001 300 × 1 = 300 (premium 1000); ZIP 01002 400 × 0.75 = 300 (premium 2000). 2018 row ignored.
    assert c["premium_per_policy_2022"] == round((300 * 1000 + 300 * 2000) / 600, 2)
    # Sanity check column, Treasury's size decile × share: 2 and 6.
    assert c["premium_per_policy_2022_decile"] == round((2 * 1000 + 6 * 2000) / 8, 2)
    assert c["n_zips"] == 2 and c["median_zip_premium"] == 1500.0
    assert c["loss_ratio"] == round((300 * 1000 * 0.5 + 300 * 2000 * 1.0) / (300 * 1000 + 300 * 2000), 4)
    other = df.filter(pl.col("geoid") == "25011").row(0, named=True)
    assert other["n_zips"] == 0 and other["median_zip_premium"] is None  # minority share: allocated, not counted
    nat = df.filter(pl.col("geoid") == "00000").row(0, named=True)
    assert nat["premium_per_policy_2022"] == round((300 * 1000 + 400 * 2000) / 700, 2) and nat["n_zips"] == 2


def test_fixture_counties():
    df = m.clean(SAMPLE, SOURCE)
    assert df["geoid"].is_unique().all() and df.filter(pl.col("geoid") == "00000").height == 1
    nh = df.filter(pl.col("geoid").str.starts_with("33"))
    assert nh.height == 10  # all 10 NH counties
    pa = df.filter(pl.col("geoid") == "42003").row(0, named=True)
    fl = df.filter(pl.col("geoid") == "12071").row(0, named=True)
    # Allegheny (Pittsburgh) vs Lee County FL (Cape Coral, Ian): ZIP-level 2022 premiums rolled to counties.
    assert pa["premium_per_policy_2022"] == 1077.53 and pa["median_zip_premium"] == 989.95  # owner-weighted
    assert pa["premium_per_policy_2022_decile"] == 1089.87  # decile-weighted check
    assert fl["loss_ratio"] > 3  # Hurricane Ian paid losses
    assert fl["premium_per_policy_2022"] > 3 * pa["premium_per_policy_2022"]
    assert df.filter(pl.col("geoid") == "12011")["premium_per_policy_2022"][0] > 6000  # Broward
    assert (df["premium_per_policy_2022"] > 0).all() and (df["nonrenewal_rate"].drop_nulls() >= 0).all()
