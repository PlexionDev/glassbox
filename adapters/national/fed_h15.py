"""Federal Reserve H.15 — Treasury constant-maturity yields.

What:   Annual average market yields on 1-, 5-, 10- and 30-year Treasuries.
Why:    The risk-free rate in the investor logic: required return = 10-year
        Treasury + risk premium (CLAUDE.md §4.3). Primary publisher, no key
        (docs/DECISIONS.md D-008).
Input:  CSV from the Fed's Data Download Program: five metadata rows
        ("Series Description", "Unit:", ...), a "Time Period" header row, then
        one row per business day; "ND" = no data.
Output: table `treasury_yields_annual`, one row per year (percent per year), with
        `partial_year` true when the year has too few trading days to be a full average.
Source: https://www.federalreserve.gov/releases/h15/ (public domain).
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

TABLE = "treasury_yields_annual"
FULL_YEAR_MIN_DAYS = 240
FILENAME = "h15_treasury_daily.csv"
SERIES = {
    "RIFLGFCY01_N.B": "ust_1y_pct",
    "RIFLGFCY05_N.B": "ust_5y_pct",
    "RIFLGFCY10_N.B": "ust_10y_pct",
    "RIFLGFCY30_N.B": "ust_30y_pct",
}


def files(source: dict) -> list[tuple[str, str]]:
    return [(source["url"], FILENAME)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    text = (raw_dir / FILENAME).read_text(encoding="utf-8")
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith('"Time Period"'))
    daily = pl.read_csv(
        "\n".join(lines[start:]).encode(), infer_schema=False, null_values=["ND", ""]
    ).rename({"Time Period": "date"})
    daily = daily.select(
        pl.col("date").str.to_date("%Y-%m-%d"),
        *[pl.col(k).cast(pl.Float64).alias(v) for k, v in SERIES.items()],
    )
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
