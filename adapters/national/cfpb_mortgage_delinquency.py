"""CFPB Mortgage Performance Trends — state and county mortgage delinquency rates by month, AS PUBLISHED (each vintage).

What:   For each archived release ("vintage", named by its last data month, e.g. thru 2019-12), the monthly share of
        mortgages 30-89 days delinquent and 90 or more days delinquent, in percent (one decimal), for each state and
        each published county, January 2008 through the vintage's last month. Read from the release's four CSVs
        (State/County x 30-89/90-plus) on files.consumerfinance.gov.
Why:    E-126 (D-161): rising delinquency as a downturn signal for the baseline (Paul, 2026-10-17).
As-of:  CFPB first published the series in October 2017 (data through March 2017); every release since is archived
        ("archived versions do not include later revisions"). Each vintage's publication month is from the
        download page (VINTAGES below); a vintage counts as public from the 1st of the month AFTER its publication
        month (the page gives only the month). There is NO vintage before October 2017: data for 2008-2016 exists only
        as published later (see pipeline/e126_delinquency.py for how E-126 treats earlier information dates).
        Every state file is served; 28 of the 62 county files are not (404/403, or an HTML page), so
        those vintages are incomplete at county level (INCOMPLETE) and county rows are not used by E-126.
Source: https://www.consumerfinance.gov/data-research/mortgage-performance-trends/download-the-data/ (CFPB, from the
        National Mortgage Database, a joint FHFA-CFPB project). Terms: "Information created by the CFPB is in the
        public domain and you may reproduce, publish, or otherwise use it without the Bureau's permission"
        (consumerfinance.gov website policy, legal notices; checked 2026-10-17). Keyless.
Output: clean(raw_dir, vintage) -> polars frame: vintage, level ("state" | "county"), geoid (2- or 5-digit FIPS),
        month ("YYYY-MM"), d30_89, d90 (percent; null where CFPB does not publish the value).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import polars as pl

BASE = "https://files.consumerfinance.gov/data/mortgage-performance/downloads/"
# vintage (last data month) -> publication month, as listed on the download page (fetched 2026-10-17).
VINTAGES: dict[str, str] = {
    "2017-03": "2017-10", "2017-06": "2018-03", "2017-09": "2018-05", "2017-12": "2018-08", "2018-03": "2018-11",
    "2018-06": "2019-01", "2018-09": "2019-03", "2018-12": "2019-06", "2019-03": "2019-09", "2019-06": "2019-12",
    "2019-09": "2020-03", "2019-12": "2020-05", "2020-03": "2020-10", "2020-06": "2020-12", "2020-09": "2021-03",
    "2020-12": "2021-06", "2021-03": "2021-09", "2021-06": "2021-12", "2021-09": "2022-03", "2021-12": "2022-06",
    "2022-06": "2022-12", "2022-12": "2023-06", "2023-03": "2023-10", "2023-06": "2023-12", "2023-09": "2024-04",
    "2024-03": "2024-10", "2024-06": "2024-12", "2024-12": "2025-07", "2025-03": "2025-12", "2025-09": "2026-04",
    "2025-12": "2026-08",
}
# County files no longer served (404/403 or an HTML page; checked 2026-10-17): those vintages are incomplete at county
# level. Every state file is served. E-126 uses state rows only.
INCOMPLETE = {"2017-03", "2017-06", "2018-09", "2018-12", "2019-03", "2019-06", "2019-09", "2019-12", "2020-03", "2020-06",
              "2020-09", "2020-12", "2021-03", "2021-06", "2021-09", "2022-06", "2022-12", "2023-03", "2023-06", "2023-09"}
MEASURES = {"d30_89": "30-89DaysLate", "d90": "90-plusDaysLate"}
LEVELS = {"state": "State", "county": "County"}


def files(vintage: str) -> list[tuple[str, str]]:
    """(url, local file name) for the vintage's four CSVs (state and county, both measures); some county files are
    no longer served (INCOMPLETE), which the fetch records as missing."""
    if vintage not in VINTAGES:
        raise ValueError(f"vintage {vintage}: not listed")
    return [(BASE + f"{lv}MortgagesPercent-{m}-thru-{vintage}.csv", f"{lv}MortgagesPercent-{m}-thru-{vintage}.csv")
            for lv in LEVELS.values() for m in MEASURES.values()]


def _month_add(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    t = y * 12 + (m - 1) + k
    return f"{t // 12:04d}-{t % 12 + 1:02d}"


def public_date(vintage: str) -> dt.date:
    """The 1st of the month after the vintage's publication month."""
    ym = _month_add(VINTAGES[vintage], 1)
    return dt.date(int(ym[:4]), int(ym[5:7]), 1)


def publication_lag_months(vintage: str) -> int:
    """Months from the vintage's last data month to its publication month."""
    a, b = vintage, VINTAGES[vintage]
    return (int(b[:4]) * 12 + int(b[5:7])) - (int(a[:4]) * 12 + int(a[5:7]))


def vintage_as_of(d: dt.date, level: str = "state") -> str | None:
    """The latest vintage public on date d with the level's files complete, or None before the first."""
    ok = [v for v in VINTAGES if (level == "state" or v not in INCOMPLETE) and public_date(v) <= d]
    return max(ok) if ok else None


def _read(path: Path, level: str, measure: str) -> pl.DataFrame:
    head = path.read_bytes()[:64].removeprefix(b"\xef\xbb\xbf").lstrip().lower()
    if head.startswith(b"<!doctype") or head.startswith(b"<html"):
        raise ValueError(f"{path.name}: an HTML page, not a CSV")
    df = pl.read_csv(path, infer_schema_length=0)  # all columns as strings
    months = [c for c in df.columns if len(c) == 7 and c[4] == "-"]
    want = LEVELS[level]
    df = df.filter(pl.col("RegionType") == want)
    df = df.with_columns(pl.col("FIPSCode").str.replace_all("'", "").str.strip_chars().alias("geoid"))
    width = 2 if level == "state" else 5
    df = df.with_columns(pl.col("geoid").str.zfill(width))
    long = df.select(["geoid", *months]).unpivot(index="geoid", variable_name="month", value_name=measure)
    long = long.with_columns(pl.col(measure).str.strip_chars())
    blank = pl.col(measure).is_null() | pl.col(measure).is_in(["", "NA"])
    bad = long.filter(~blank & pl.col(measure).cast(pl.Float64, strict=False).is_null())
    if bad.height:
        raise ValueError(f"{path.name}: values neither numeric nor NA: {bad[measure].unique().to_list()[:5]}")
    return long.with_columns(pl.when(blank).then(None).otherwise(pl.col(measure)).cast(pl.Float64).alias(measure))


def clean(raw: Path, vintage: str, level: str) -> pl.DataFrame:
    """Both measures for one vintage and level (state | county), long by geoid and month."""
    parts = []
    for measure, tag in MEASURES.items():
        name = f"{LEVELS[level]}MortgagesPercent-{tag}-thru-{vintage}.csv"
        if not (raw / name).exists():
            raise FileNotFoundError(f"{name}: not fetched or not served")
        parts.append(_read(raw / name, level, measure))
    out = parts[0].join(parts[1], on=["geoid", "month"], how="full", coalesce=True)
    return out.with_columns(pl.lit(vintage).alias("vintage"), pl.lit(level).alias("level")).sort(["geoid", "month"])
