"""Treasury FIO homeowners-insurance metrics by ZIP code, rolled up to counties.

What:   For each county, the 2022 average homeowners (HO-3/HO-5, owner-occupied)
        premium per policy, the loss ratio and the nonrenewal rate, built from
        the ZIP-code table that Treasury's Federal Insurance Office published
        with "Analyses of U.S. Homeowners Insurance Markets, 2018-2022".
Why:    Property insurance is a recurring operating cost in a rental pro forma
        and rises with climate risk; counties are the model's geography.
Input:  (1) the FIO workbook (sheet "Supporting Underlying Metrics", one row per
        ZIP and year) — or, in its place, `fio_zip_2022.csv` with columns
        zip, year, policy_decile, loss_ratio, premium_per_policy,
        nonrenewal_rate (used for the committed fixtures);
        (2) the Census 2020 ZCTA-to-county relationship file
        (pipe-delimited; the fixture holds only the rows for fixture ZIPs);
        (3) ACS 2020–2024 5-year table B25003 (tenure) for ZCTAs: owner-occupied
        homes per ZCTA (table-based summary file; fixture = fixture ZCTAs only).
Method: weights = owner-occupied homes (homeowners policies cover owner-occupied
        homes). A ZCTA that spans counties is split by its land-area share in each
        county (the relationship file has no housing counts). County premium =
        sum(premium × owner homes × share) / sum(owner homes × share); loss ratio
        is premium-weighted (losses / premiums). Sanity check: the same mean with
        Treasury's "Policy Decile Group" (1–10, an ordinal stand-in for policy
        counts) as the weight — `premium_per_policy_2022_decile` (D-055).
        `median_zip_premium` and `n_zips` use only ZIPs whose largest land share
        lies in the county. Row geoid '00000' is the national owner-weighted mean.
Output: table `homeowners_insurance_county`: geoid, premium_per_policy_2022,
        premium_per_policy_2022_decile, owner_homes_weight, median_zip_premium,
        n_zips, mean_policy_decile, loss_ratio, nonrenewal_rate, n_zips_allocated.
Source: https://home.treasury.gov/news/press-releases/jy2791 (U.S. government work,
        public domain; the workbook carries a disclaimer only) and
        https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.html.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

import polars as pl

TABLE = "homeowners_insurance_county"
FIO_URL = ("https://home.treasury.gov/system/files/311/Supporting_Underlying_Metrics_and_Disclaimer_"
           "for_Analyses_of_US_Homeowners_Insurance_Markets_2018-2022.xlsx")
FIO_FILE = "fio_homeowners_2018_2022.xlsx"
FIO_CSV = "fio_zip_2022.csv"
REL_URL = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt"
REL_FILE = "tab20_zcta520_county20_natl.txt"
SHEET = "Supporting Underlying Metrics"
ACS_URL = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25003.dat"
ACS_FILE = "acsdt5y2024-b25003.dat"
FIO_COLUMNS = {"ZIP Code": "zip", "Year": "year", "Policy Decile Grouping": "policy_decile", "Loss Ratio": "loss_ratio",
               "Premiums Per Policy": "premium_per_policy", "Nonrenewal Rate": "nonrenewal_rate"}


# The committed fixture (pipeline/make_fixtures.py): every ZIP, with the two large files gzip-compressed to stay under the
# 1 MB fixture limit; read in place of the workbook and the ACS file when those are absent.
FIXTURE_FILES = [FIO_CSV + ".gz", ACS_FILE + ".gz"]


def _open_text(raw_dir: Path, name: str):
    """The raw file, or its gzip-compressed fixture when the raw file is absent."""
    p = raw_dir / name
    if p.exists() or not (raw_dir / f"{name}.gz").exists():
        return p.open(encoding="utf-8-sig", newline="")
    import gzip
    return gzip.open(raw_dir / f"{name}.gz", "rt", encoding="utf-8-sig", newline="")


def files(source: dict) -> list[tuple[str, str]]:
    return [(FIO_URL, FIO_FILE), (REL_URL, REL_FILE), (ACS_URL, ACS_FILE)]


def _read_owner_homes(raw_dir: Path) -> pl.DataFrame:
    """Owner-occupied homes per ZCTA (ACS B25003_E002), from the table-based summary file."""
    rows = []
    with _open_text(raw_dir, ACS_FILE) as f:
        header = f.readline().rstrip("\n").split("|")
        i_geo, i_own = header.index("GEO_ID"), header.index("B25003_E002")
        for line in f:
            if line.startswith("860Z200US"):
                parts = line.rstrip("\n").split("|")
                rows.append((parts[i_geo][-5:], float(parts[i_own] or 0)))
    return pl.DataFrame(rows, schema=["zip", "owner_homes"], orient="row")


def _read_fio(raw_dir: Path, year: int) -> pl.DataFrame:
    csv_path = raw_dir / FIO_CSV
    if csv_path.exists() or (not (raw_dir / FIO_FILE).exists() and (raw_dir / f"{FIO_CSV}.gz").exists()):
        with _open_text(raw_dir, FIO_CSV) as f:
            df = pl.read_csv(io.StringIO(f.read()), schema_overrides={"zip": pl.Utf8})
    else:
        import openpyxl  # already a project dependency (pyproject.toml)

        wb = openpyxl.load_workbook(raw_dir / FIO_FILE, read_only=True, data_only=True)
        rows = wb[SHEET].iter_rows(values_only=True)
        header = next(rows)
        idx = [header.index(h) for h in FIO_COLUMNS]
        df = pl.DataFrame([[r[i] for i in idx] for r in rows], schema=list(FIO_COLUMNS.values()), orient="row",
                          strict=False, infer_schema_length=None)
    return (
        df.with_columns(pl.col("zip").cast(pl.Utf8).str.strip_chars().str.zfill(5),
                        *[pl.col(c).cast(pl.Float64, strict=False) for c in list(FIO_COLUMNS.values())[2:]])
        .filter(pl.col("year").cast(pl.Int64, strict=False) == year, pl.col("premium_per_policy") > 0,
                pl.col("policy_decile").is_not_null())
    )


def _read_rel(raw_dir: Path) -> pl.DataFrame:
    with (raw_dir / REL_FILE).open(encoding="utf-8-sig", newline="") as f:
        rows = [(r["GEOID_ZCTA5_20"], r["GEOID_COUNTY_20"], float(r["AREALAND_PART"] or 0))
                for r in csv.DictReader(f, delimiter="|") if r["GEOID_ZCTA5_20"] and r["GEOID_COUNTY_20"]]
    rel = pl.DataFrame(rows, schema=["zip", "geoid", "land"], orient="row").filter(pl.col("land") > 0)
    return rel.with_columns(share=pl.col("land") / pl.col("land").sum().over("zip")).select("zip", "geoid", "share")


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    year = int(source.get("fetch", {}).get("year", 2022))
    fio, rel = _read_fio(raw_dir, year), _read_rel(raw_dir)
    owners = _read_owner_homes(raw_dir)
    fio = fio.join(owners, on="zip", how="inner").filter(pl.col("owner_homes") > 0)
    j = fio.join(rel, on="zip", how="inner").with_columns(
        w=pl.col("share") * pl.col("owner_homes"),
        wd=pl.col("share") * pl.col("policy_decile"),
        majority=pl.col("share") == pl.col("share").max().over("zip"),
    )
    j = j.with_columns(wp=pl.col("w") * pl.col("premium_per_policy"))
    county = j.group_by("geoid").agg(
        premium_per_policy_2022=(pl.col("wp").sum() / pl.col("w").sum()),
        premium_per_policy_2022_decile=((pl.col("wd") * pl.col("premium_per_policy")).sum() / pl.col("wd").sum()),
        owner_homes_weight=pl.col("w").sum(),
        median_zip_premium=pl.col("premium_per_policy").filter(pl.col("majority")).median(),
        n_zips=pl.col("majority").sum(),
        mean_policy_decile=(pl.col("wd").sum() / pl.col("share").sum()),
        loss_ratio=((pl.col("wp") * pl.col("loss_ratio")).sum() / pl.col("wp").sum()),
        nonrenewal_rate=((pl.col("w") * pl.col("nonrenewal_rate")).sum() / pl.col("w").sum()),
        n_zips_allocated=pl.col("zip").n_unique(),
    )
    # National row: each ZIP counted once (no county allocation), owner-weighted; decile-weighted as the check.
    f = fio.filter(pl.col("zip").is_in(rel["zip"].unique().implode()))
    w, wd = f["owner_homes"], f["policy_decile"]
    national = pl.DataFrame({
        "geoid": ["00000"],
        "premium_per_policy_2022": [(w * f["premium_per_policy"]).sum() / w.sum()],
        "premium_per_policy_2022_decile": [(wd * f["premium_per_policy"]).sum() / wd.sum()],
        "owner_homes_weight": [w.sum()],
        "median_zip_premium": [f["premium_per_policy"].median()],
        "n_zips": [f.height],
        "mean_policy_decile": [wd.mean()],
        "loss_ratio": [(w * f["premium_per_policy"] * f["loss_ratio"]).sum() / (w * f["premium_per_policy"]).sum()],
        "nonrenewal_rate": [(w * f["nonrenewal_rate"]).sum() / w.sum()],
        "n_zips_allocated": [f.height],
    })
    ints = pl.col("n_zips", "n_zips_allocated").cast(pl.Int64)
    out = pl.concat([county.select(national.columns).with_columns(ints), national.with_columns(ints)])
    return out.with_columns(
        pl.col("premium_per_policy_2022", "premium_per_policy_2022_decile", "median_zip_premium", "mean_policy_decile", "owner_homes_weight").round(2),
        pl.col("loss_ratio", "nonrenewal_rate").round(4),
    ).sort("geoid")
