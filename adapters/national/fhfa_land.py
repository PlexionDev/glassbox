"""FHFA residential land prices — counties and census tracts (pooled cross-section, all single-family parcels).

What:   Land value of a standardized quarter-acre lot, as-is land value per acre, land share of property value, lot size
        and property value, per county (5-digit FIPS) and per census tract (11-digit GEOID), from the pooled
        cross-section tabs of FHFA's "The Price of Residential Land for Counties, ZIP Codes, and Census Tracts in the
        United States" (version 4.0, June 2024; method: FHFA Working Paper 19-01, Davis, Larson, Oliner and Shui).
Why:    E-104 (D-141): land price joins home value and density in the lot-split similarity measure.
Input:  land-prices_2024_20_june.xlsx; sheets "Cross-Section Counties " (trailing space in FHFA's file) and
        "Cross-Section Census Tracts"; one title row, then a header row starting "State | County | FIPS/Census Tract".
Output: table `fhfa_land_county` or `fhfa_land_tract` (the source's `table` key picks the sheet).
Terms:  No explicit terms of use are posted; treated as a U.S. federal agency publication (Paul, 2026-10-17).
"""

from __future__ import annotations

from pathlib import Path

import openpyxl
import polars as pl

TABLE = "fhfa_land_county"
URL = "https://www.fhfa.gov/document/land-prices_2024_20_june.xlsx"
FILENAME = "land-prices_2024_20_june.xlsx"
SHEETS = {"fhfa_land_county": ("Cross-Section Counties", 5), "fhfa_land_tract": ("Cross-Section Census Tracts", 11)}
COLUMNS = ["land_value_quarter_acre_std", "land_value_per_acre", "land_share", "lot_size_sqft", "interior_sqft", "property_value_std", "property_value"]


def files(source: dict) -> list[tuple[str, str]]:
    return [(URL, FILENAME)]


def _num(v):
    if v is None or (isinstance(v, str) and v.strip() in ("", ".", "NA")):
        return None
    return float(v)


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    table = source.get("table", TABLE)
    sheet, width = SHEETS[table]
    wb = openpyxl.load_workbook(raw_dir / FILENAME, read_only=True, data_only=True)
    ws = next((w for w in wb.worksheets if w.title.strip() == sheet), None)
    if ws is None:
        raise ValueError(f"{FILENAME}: sheet '{sheet}' not found — FHFA changed the layout")
    rows, in_table = [], False
    for rec in ws.iter_rows(values_only=True):
        if not in_table:
            in_table = rec[0] == "State" and rec[1] == "County"
            continue
        if rec[0] is None or rec[2] is None:
            continue
        geoid = str(int(rec[2])).zfill(width)
        rows.append({"geoid": geoid, "state_name": rec[0], "county_name": rec[1], **{c: _num(v) for c, v in zip(COLUMNS, rec[3:10])}})
    wb.close()
    if not rows:
        raise ValueError(f"{FILENAME}: header row not found in '{sheet}'")
    return pl.DataFrame(rows).with_columns(state_fips=pl.col("geoid").str.slice(0, 2)).sort("geoid")
