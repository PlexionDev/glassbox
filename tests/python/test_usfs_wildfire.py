"""USFS Wildfire Risk to Communities county statistics: precomputed CSV path and the zonal-statistics code path.

The CSV fixture holds rows computed live from the Research Data Archive rasters. The raster fixture is a crop of
the four 30 m layers around Bristol County, RI (44001), so the zonal statistics can be re-run offline and must
reproduce the CSV row exactly.
"""

import json
from pathlib import Path

import polars as pl
import pytest

from adapters.national import usfs_wildfire

SAMPLE = Path("data/sample/usfs_wildfire_county")
SOURCE = {"id": "usfs_wildfire_county", "fetch": {"tiger_vintage": "2024"}}  # copy of the sources.yaml entry's fetch block


def test_requests_lists_catalogs_and_csv():
    planned = usfs_wildfire.requests(SOURCE)
    assert [n for _, n, _ in planned] == ["catalog_RDS-2020-0016-2.html", "catalog_RDS-2020-0060-2.html"]
    hosted = usfs_wildfire.requests({**SOURCE, "fetch": {**SOURCE.get("fetch", {}), "county_csv_url": "https://example.org/w.csv"}})
    assert hosted[-1][1] == "wildfire_county.csv"
    assert usfs_wildfire.FIXTURE_FILES == ["wildfire_county.csv"]  # offline runs use the committed extract
    assert planned[0][0] == "https://www.fs.usda.gov/rds/archive/catalog/RDS-2020-0016-2"


def test_catalog_pages_carry_terms_and_citation():
    for pub, doi in (("0016", "10.2737/RDS-2020-0016-2"), ("0060", "10.2737/RDS-2020-0060-2")):
        html = (SAMPLE / f"catalog_RDS-2020-{pub}-2.html").read_text(errors="ignore")
        assert "can be used without additional permissions or fees" in html
        assert doi in html
    links = usfs_wildfire.catalog_links((SAMPLE / "catalog_RDS-2020-0016-2.html").read_text(errors="ignore"))
    assert links["RDS-2020-0016-2_NewHampshire.zip"].startswith("https://usfs-public.box.com/shared/static/")
    assert len([n for n in links if n.endswith(tuple(f"_{s}.zip" for s in usfs_wildfire.STATE_ZIP_NAMES.values()))]) == 51


def test_clean_reads_precomputed_csv():
    df = usfs_wildfire.clean(SAMPLE, SOURCE)
    assert df.columns == [*usfs_wildfire.COLUMNS, "wildfire_tier"]
    assert df["geoid"].str.len_chars().unique().to_list() == [5]
    assert df.filter(pl.col("state_fips") == "42").height == 67  # Pennsylvania's counties
    assert df.filter(pl.col("state_fips") == "33").height == 10  # New Hampshire's
    assert df.filter(pl.col("geoid").is_in(["41051", "24031"])).height == 2
    shares = df.select(pl.sum_horizontal("hu_share_direct", "hu_share_indirect", "hu_share_nonexposed")).to_series().drop_nulls()
    assert shares.to_list() == pytest.approx([1.0] * len(shares))  # the three exposure classes partition the housing units
    assert (df["hu_weighted_rps"].drop_nulls() >= 0).all()


def test_wildfire_tiers():
    df = usfs_wildfire.clean(SAMPLE, SOURCE)
    tier = dict(zip(df["geoid"], df["wildfire_tier"]))
    # 0 none/low, 1 moderate WUI, 2 high/very high (cut points 0.006 and 0.030 on the housing-weighted RPS).
    assert tier["42101"] == 0  # Philadelphia
    assert tier["33015"] == 0  # Rockingham, NH
    assert tier["24031"] == 0 and tier["41051"] == 0  # Montgomery MD, Multnomah OR
    assert tier["06037"] == 1  # Los Angeles: RPS 0.0078 averaged over 3.6 million homes
    assert tier["42103"] == 1  # Pike, PA
    assert tier["06065"] == 2 and tier["06073"] == 2  # Riverside, San Diego
    assert tier["06007"] == 2 and tier["41029"] == 2  # Butte, Jackson OR
    assert set(df["wildfire_tier"].drop_nulls().unique()) == {0, 1, 2}


def test_clean_rejects_missing_or_bad_csv(tmp_path):
    no_cache = {**SOURCE, "id": "usfs_wildfire_county_test_no_cache"}  # a local cache must not hide the error
    with pytest.raises(FileNotFoundError, match="adapters.national.usfs_wildfire"):
        usfs_wildfire.clean(tmp_path, no_cache)
    (tmp_path / "wildfire_county.csv").write_text("geoid,x\n42003,1\n")
    with pytest.raises(ValueError, match="columns"):
        usfs_wildfire.clean(tmp_path, no_cache)


def test_zonal_statistics_reproduce_the_csv_row():
    pytest.importorskip("rasterio")
    pytest.importorskip("shapefile")
    raster = SAMPLE / "bristol_ri"
    if not raster.exists():
        pytest.skip("raster crop fixture not committed (binary); regenerate with --keep-rasters")
    tifs = {k: raster / f"{layer}_44001.tif" for k, (_, layer) in usfs_wildfire.LAYERS.items()}
    county = {"44001": json.loads((raster / "county_44001.geojson").read_text())}
    row = usfs_wildfire.zonal_stats(tifs, county)[0]
    expected = usfs_wildfire.clean(SAMPLE, SOURCE).filter(pl.col("geoid") == "44001").row(0, named=True)
    for col in usfs_wildfire.COLUMNS[2:]:
        assert row[col] == pytest.approx(expected[col], rel=1e-6, abs=1e-9), col
    assert 0 < row["hu_share_direct"] < 1 and row["housing_units"] > 10_000
