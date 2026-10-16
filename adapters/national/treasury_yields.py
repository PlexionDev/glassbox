"""U.S. Treasury daily par yield curve rates — Treasury constant-maturity yields.

What:   Annual average market yields on 1-, 5-, 10- and 30-year Treasuries.
Why:    The risk-free rate in the investor logic: required return = 10-year
        Treasury + risk premium (CLAUDE.md §4.3). Treasury publishes the
        constant-maturity yields the Fed's H.15 release repeats; the Fed is
        retiring its Data Download Program (D-008 update), so the yields come
        from the primary publisher, one keyless CSV per year.
Input:  daily_treasury_yield_curve_<year>.csv, one per calendar year from FIRST_YEAR:
        "Date" (MM/DD/YYYY) then one column per maturity ("1 Yr", "5 Yr", "10 Yr",
        "30 Yr"; columns a year lacks are absent, e.g. 30 Yr in 2002–2005).
Output: table `treasury_yields_annual`, one row per year (percent per year), with
        `partial_year` true when the year has too few trading days to be a full average.
        Daily yields are not revised, so every year is also the as-of value (D-063).
Source: https://home.treasury.gov/resource-center/data-chart-center/interest-rates/
        (U.S. Government work, public domain).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import polars as pl

TABLE = "treasury_yields_annual"
FULL_YEAR_MIN_DAYS = 240
FIRST_YEAR = 1990  # first year Treasury publishes the par yield curve
URL = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
       "{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")
SERIES = {"1 Yr": "ust_1y_pct", "5 Yr": "ust_5y_pct", "10 Yr": "ust_10y_pct", "30 Yr": "ust_30y_pct"}


def name(year: int) -> str:
    return f"daily_treasury_yield_curve_{year}.csv"


def files(source: dict) -> list[tuple[str, str]]:
    last = source.get("fetch", {}).get("last_year") or dt.date.today().year
    first = source.get("fetch", {}).get("first_year", FIRST_YEAR)
    return [(URL.format(y=y), name(y)) for y in range(first, last + 1)]


def _year(path: Path) -> pl.DataFrame:
    d = pl.read_csv(path, infer_schema=False, null_values=["", "N/A"])
    return d.select(
        pl.col("Date").str.to_date("%m/%d/%Y").alias("date"),
        *[(pl.col(k).cast(pl.Float64) if k in d.columns else pl.lit(None, pl.Float64)).alias(v) for k, v in SERIES.items()],
    )


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    paths = sorted(raw_dir.glob("daily_treasury_yield_curve_*.csv"))
    if not paths:
        raise FileNotFoundError(f"no Treasury yield files in {raw_dir}")
    daily = pl.concat([_year(p) for p in paths]).unique("date").sort("date")
    return (
        daily.group_by(year=pl.col("date").dt.year().cast(pl.Int32))
        .agg(
            *[pl.col(v).mean() for v in SERIES.values()],
            trading_days=pl.col("ust_10y_pct").is_not_null().sum(),
            last_date=pl.col("date").max(),
        )
        # A full year has ~250 trading days; fewer means the year is still in
        # progress (or a series gap), so its average is not comparable.
        .with_columns(partial_year=pl.col("trading_days") < FULL_YEAR_MIN_DAYS)
        .sort("year")
    )
