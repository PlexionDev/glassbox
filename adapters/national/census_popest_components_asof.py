"""Census Population Estimates — state and county components of change (net migration), AS PUBLISHED in each vintage.

What:   July 1 resident population and the estimated components of change for every state (SUMLEV 040) and county
        (SUMLEV 050), from one archived county totals file per vintage (co-est{V}-alldata.csv): Vintages 2005-2009
        (2000-based), 2011-2020 (2010-based) and 2021-2025 (2020-based). Each vintage is kept exactly as released:
        later vintages revise earlier years, and nothing here mixes vintages. No Vintage 2010 county totals file was
        released (popest/datasets/2000-2010/ holds the intercensal series, published in 2012), so there is none.
Why:    E-122 (D-156): lagged net migration as a baseline cycle driver; each back-test start year may use only the
        vintage public on its information date, not today's revised series.
Input:  co-est{V}-alldata.csv (latin-1). Columns used: SUMLEV, STATE, COUNTY, POPESTIMATE{y}, INTERNATIONALMIG{y} and
        the domestic component, named INTERNALMIG{y} in Vintages 2005-2007 and DOMESTICMIG{y} from Vintage 2008 on.
        Net migration = domestic + international (the files' NETMIG where present equals that sum; checked).
Output: table `popest_components_asof` (never written to data/processed; E-122 writes it under outputs/e122/):
        vintage, level (state|county), geoid (2- or 5-digit), year (July 1 estimate year), population, domestic_mig,
        international_mig, net_mig. The first column year of each decade (2000, 2010, 2020) covers April-July only and
        is flagged partial (dropped by the E-122 signal).
Source: https://www2.census.gov/programs-surveys/popest/datasets/{2000-V|2010-V|2020-V}/counties/totals/ (U.S. Census
        Bureau, Population Estimates Program; public domain, 17 U.S.C. 105; keyless). Release months: the file layouts
        (technical-documentation/file-layouts/.../co-est{V}-alldata.pdf, "Release Date") for Vintages 2011-2022:
        V2011 April 2012, V2012-V2017 March, V2018 April 2019, V2019 March 2020, V2020 May 2021, V2021 March 2022,
        V2022 March 2023. The Vintage 2005-2009 layouts carry no date (the county releases were in March); a documented
        conservative date is used instead: 1 June of the following year (later than every one of those releases).
        V2023-V2025 (layouts: March 2024, March 2025, March 2026); V2025 is the vintage public today (headline runs).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import polars as pl

TABLE = "popest_components_asof"
BASE = "https://www2.census.gov/programs-surveys/popest/datasets/"
LAYOUTS = "https://www2.census.gov/programs-surveys/popest/technical-documentation/file-layouts/"
VINTAGES = (2005, 2006, 2007, 2008, 2009, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025)
# Release (year, month) from each layout's "Release Date"; None = no date in the layout (conservative date used).
RELEASE: dict[int, tuple[int, int] | None] = {
    2005: None, 2006: None, 2007: None, 2008: None, 2009: None,
    2011: (2012, 4), 2012: (2013, 3), 2013: (2014, 3), 2014: (2015, 3), 2015: (2016, 3), 2016: (2017, 3),
    2017: (2018, 3), 2018: (2019, 4), 2019: (2020, 3), 2020: (2021, 5), 2021: (2022, 3), 2022: (2023, 3), 2023: (2024, 3), 2024: (2025, 3), 2025: (2026, 3),
}
CONSERVATIVE_MONTH = 6  # undated layouts (V2005-V2009): public from 1 June of V + 1


def decade_base(v: int) -> int:
    return 2000 if v < 2010 else 2010 if v <= 2020 else 2020


def public_date(v: int) -> dt.date:
    """First day the vintage counts as public: the 1st of the month after its release month (E-067's margin), or the
    conservative 1 June of V + 1 where the layout gives no release date."""
    r = RELEASE[v]
    if r is None:
        return dt.date(v + 1, CONSERVATIVE_MONTH, 1)
    y, m = r
    return dt.date(y + (m == 12), m % 12 + 1, 1)


def vintage_as_of(d: dt.date) -> int:
    ok = [v for v in VINTAGES if public_date(v) <= d]
    if not ok:
        raise ValueError(f"no archived vintage public by {d}")
    return max(ok)


def files(v: int) -> list[tuple[str, str]]:
    if v not in VINTAGES:
        raise ValueError(f"Vintage {v}: no county totals file (archived: {VINTAGES})")
    b = decade_base(v)
    return [(f"{BASE}{b}-{v}/counties/totals/co-est{v}-alldata.csv", f"co-est{v}-alldata.csv")]


def layout_url(v: int) -> str:
    b = decade_base(v)
    if v <= 2007:
        return f"{LAYOUTS}{b}-{v}/co-est{v}-alldata.txt"
    if v >= 2021:
        return f"{LAYOUTS}{b}-{v}/CO-EST{v}-ALLDATA.pdf"
    return f"{LAYOUTS}{b}-{v}/co-est{v}-alldata.pdf"


def clean(raw_dir: Path, v: int) -> pl.DataFrame:
    (_, name), = files(v)
    df = pl.read_csv(raw_dir / name, infer_schema=False, encoding="utf8-lossy")
    df.columns = [c.upper() for c in df.columns]  # Vintage 2006 headers are lower case and its codes unpadded
    df = df.with_columns(pl.col("SUMLEV").str.zfill(3))
    dom = "DOMESTICMIG" if f"DOMESTICMIG{v}" in df.columns else "INTERNALMIG"
    b = decade_base(v)
    years = list(range(b, v + 1))
    need = [f"{p}{y}" for y in years for p in ("POPESTIMATE", "INTERNATIONALMIG", dom)]
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError(f"Vintage {v}: columns missing {missing[:5]}")
    df = df.filter(pl.col("SUMLEV").is_in(["040", "050"]))
    frames = []
    for y in years:
        f = df.select(
            pl.lit(v, dtype=pl.Int32).alias("vintage"),
            pl.when(pl.col("SUMLEV") == "040").then(pl.lit("state")).otherwise(pl.lit("county")).alias("level"),
            pl.when(pl.col("SUMLEV") == "040").then(pl.col("STATE").str.zfill(2))
              .otherwise(pl.col("STATE").str.zfill(2) + pl.col("COUNTY").str.zfill(3)).alias("geoid"),
            pl.lit(y, dtype=pl.Int32).alias("year"),
            pl.lit(y == b).alias("partial_year"),
            pl.col(f"POPESTIMATE{y}").cast(pl.Int64).alias("population"),
            pl.col(f"{dom}{y}").cast(pl.Int64).alias("domestic_mig"),
            pl.col(f"INTERNATIONALMIG{y}").cast(pl.Int64).alias("international_mig"),
        )
        if f"NETMIG{y}" in df.columns:
            chk = df.select((pl.col(f"NETMIG{y}").cast(pl.Int64) - pl.col(f"{dom}{y}").cast(pl.Int64)
                             - pl.col(f"INTERNATIONALMIG{y}").cast(pl.Int64)).abs().max()).item()
            if chk and chk > 0:
                raise ValueError(f"Vintage {v} {y}: NETMIG differs from domestic + international by {chk}")
        frames.append(f)
    out = pl.concat(frames).with_columns((pl.col("domestic_mig") + pl.col("international_mig")).alias("net_mig"))
    if out.filter(pl.col("level") == "state")["geoid"].n_unique() < 51:
        raise ValueError(f"Vintage {v}: fewer than 51 state rows")
    return out.sort("level", "geoid", "year")
