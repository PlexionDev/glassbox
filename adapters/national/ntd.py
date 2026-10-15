"""National Transit Database — annual service by agency.

What:   Each transit agency's location, urbanized area, service supplied
        (vehicle revenue miles/hours) and ridership (unlinked trips).
Why:    First layer of the transit-oriented-density scenario: which places
        have meaningful transit service. Stop locations come later from GTFS.
Input:  CSV export of data.transportation.gov dataset 6y83-7vuw (Socrata,
        no key; columns are snake_case text).
Output: table `ntd_agency_service`, one row per agency and report year.
Source: https://www.transit.dot.gov/ntd (public domain).
"""

from __future__ import annotations

from pathlib import Path

import polars as pl

TABLE = "ntd_agency_service"
FILENAME = "ntd_agency_service.csv"

TEXT = {
    "_5_digit_ntd_id": "ntd_id",
    "agency": "agency",
    "max_reporter_type": "reporter_type",
    "max_city": "city",
    "max_state": "state_abbr",
    "max_primary_uza_code": "uza_code",
    "max_primary_uza_name": "uza_name",
}
NUMBERS = {
    "report_year": "report_year",
    "max_primary_uza_population": "uza_population",
    "max_service_area_population": "service_area_population",
    "sum_actual_vehicles_passenger_car_revenue_miles": "vehicle_revenue_miles",
    "sum_actual_vehicles_passenger_car_revenue_hours": "vehicle_revenue_hours",
    "sum_unlinked_passenger_trips_upt": "unlinked_passenger_trips",
    "sum_passenger_miles": "passenger_miles",
}


def files(source: dict) -> list[tuple[str, str]]:
    return [(source["url"], FILENAME)]


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    raw = pl.read_csv(raw_dir / FILENAME, infer_schema=False)
    missing = [c for c in [*TEXT, *NUMBERS] if c not in raw.columns]
    if missing:
        raise ValueError(f"{FILENAME}: expected columns missing {missing} — NTD changed the export")
    return (
        raw.select(
            *[pl.col(k).alias(v) for k, v in TEXT.items()],
            *[pl.col(k).str.replace_all(",", "").cast(pl.Float64, strict=False).alias(v) for k, v in NUMBERS.items()],
        )
        .with_columns(pl.col("report_year").cast(pl.Int32))
        .sort("state_abbr", "ntd_id", "report_year")
    )
