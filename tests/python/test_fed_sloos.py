"""Fed SLOOS lending-standards adapter: splice and annual means from the committed extract."""

from pathlib import Path

import polars as pl

from adapters.national import fed_sloos as S

SAMPLE = Path("data/sample/fed_sloos_credit")


def test_spliced_series_covers_the_housing_bust():
    df = S.clean(SAMPLE, {"url": ""})
    years = df["year"].to_list()
    assert years[0] <= 1991 and 2025 in years
    row = lambda y: df.filter(pl.col("year") == y).row(0, named=True)
    assert row(2008)["tightening_net_pct"] > 50  # broad tightening in the bust
    assert row(2008)["series"] == S.OLD and row(2015)["series"] == S.NEW
    assert df.filter(~pl.col("partial_year"))["quarters"].min() == 4
