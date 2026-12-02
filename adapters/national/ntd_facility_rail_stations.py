"""National Transit Database Facility Inventory: rail passenger stations with map coordinates.

What:   Every facility the NTD Facility Inventory (data.transportation.gov dataset xne5-u6c5) lists as a passenger
        station (the five station facility types in sources.yaml fetch.facility_types) whose primary mode is a rail mode
        (fetch.rail_modes), nationwide. A station with a latitude and longitude becomes a rail stop, placed in the county
        of its nearest census tract (table tract_housing). A station the inventory gives by street address only stays
        missing: it is counted in the coverage table and never geocoded.
Why:    Rail stations are major transit stops for the transit benchmark (D-050, D-053). The National Transit Map layer
        that used to supply them is refused by the access gate (D-444); Paul approved this inventory on 2026-12-01.
        Agency rail schedule feeds with no stated license stay out (Paul's ruling, 2026-11-30).
Input:  xne5_rail_stations.json, a Socrata API query (no key) for those facility types and modes; xne5_view.json, the
        dataset's own description (name, license, attribution), read to record the license as the page states it.
Output: table `rail_stops` (one row per station location: platforms of one station within about 50 m are one stop, as
        before) and the extra table `rail_station_coverage` (one row per state: stations, with coordinates, address
        only). `street_running` is false for every row: the inventory lists station facilities, not curbside stops, and
        has no route lines to tell a street-running trolley stop apart (stated as a limit).
Source: https://data.transportation.gov/Public-Transportation/2024-NTD-Annual-Data-Facility-Inventory/xne5-u6c5
        (Federal Transit Administration; license "Public Domain U.S. Government").
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from urllib.parse import urlencode

import polars as pl

TABLE = "rail_stops"
COVERAGE_TABLE = "rail_station_coverage"
DATASET = "xne5-u6c5"
ROWS_FILE = "xne5_rail_stations.json"
VIEW_FILE = "xne5_view.json"
API = "https://data.transportation.gov/resource/xne5-u6c5.json"
VIEW = "https://data.transportation.gov/api/views/xne5-u6c5.json"
FIELDS = ["ntd_id", "agency_name", "report_year", "facility_id", "facility_type", "facility_name", "primary_mode_served",
          "street_address", "city", "state", "latitude", "longitude", "section_of_a_larger_facility"]
LIMIT = 50000
# A tract internal point farther than this from a station leaves the station's county unknown (four Alaska Railroad
# depots in the 2024 data).
MAX_TRACT_MILES = 15.0

STATE_FIPS = {
    "AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08", "CT": "09", "DE": "10", "DC": "11", "FL": "12",
    "GA": "13", "HI": "15", "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21", "LA": "22", "ME": "23",
    "MD": "24", "MA": "25", "MI": "26", "MN": "27", "MS": "28", "MO": "29", "MT": "30", "NE": "31", "NV": "32", "NH": "33",
    "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39", "OK": "40", "OR": "41", "PA": "42", "RI": "44",
    "SC": "45", "SD": "46", "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53", "WV": "54", "WI": "55",
    "WY": "56", "AS": "60", "GU": "66", "MP": "69", "PR": "72", "VI": "78",
}
STATE_ABBR = {v: k for k, v in STATE_FIPS.items()}


def _soql_list(xs: list[str]) -> str:
    return ",".join("'" + x.replace("'", "''") + "'" for x in xs)


def where(source: dict) -> str:
    f = source["fetch"]
    return (f"facility_type in({_soql_list(f['facility_types'])}) AND primary_mode_served in({_soql_list(list(f['rail_modes']))})")


def files(source: dict) -> list[tuple[str, str]]:
    q = urlencode({"$select": ",".join(FIELDS), "$where": where(source), "$order": "facility_id", "$limit": LIMIT})
    return [(f"{API}?{q}", ROWS_FILE), (VIEW, VIEW_FILE)]


def coordinates(row: dict) -> tuple[float, float] | None:
    """The station's latitude and longitude, or None when the inventory gives none (or a placeholder such as 0)."""
    try:
        lat, lon = float(row["latitude"]), float(row["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (17.0 <= lat <= 72.0 and -180.0 <= lon <= -60.0):
        return None
    return lat, lon


def check_view(raw_dir: Path, source: dict) -> dict:
    """The dataset's own page: its license must read as sources.yaml records it, its report year must be the one recorded."""
    view = json.loads((raw_dir / VIEW_FILE).read_text())
    lic = (view.get("license") or {}).get("name")
    if lic != source["license"]:
        raise ValueError(f"{VIEW_FILE}: the dataset page's license is {lic!r}, sources.yaml records {source['license']!r}")
    return view


class _Tracts:
    """Nearest census tract internal point, on a 0.25-degree grid."""

    CELL = 0.25

    def __init__(self, tracts: pl.DataFrame):
        self.grid: dict[tuple[int, int], list[tuple[float, float, str]]] = {}
        for lat, lon, geoid in tracts.select("lat", "lon", "geoid").iter_rows():
            if lat is None or lon is None:
                continue
            self.grid.setdefault((int(math.floor(lat / self.CELL)), int(math.floor(lon / self.CELL))), []).append((lat, lon, geoid))

    def county(self, lat: float, lon: float) -> tuple[str | None, float]:
        gy, gx = int(math.floor(lat / self.CELL)), int(math.floor(lon / self.CELL))
        best, geoid = float("inf"), None
        kx = 69.17 * math.cos(math.radians(lat))
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for tlat, tlon, g in self.grid.get((gy + dy, gx + dx), ()):
                    d = math.hypot((tlat - lat) * 69.17, (tlon - lon) * kx)
                    if d < best:
                        best, geoid = d, g
        return (geoid, best) if best <= MAX_TRACT_MILES else (None, best)


def _tract_table(raw_dir: Path) -> pl.DataFrame:
    path = raw_dir.parent.parent / "processed" / "tract_housing.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path}: build census_tract_housing first (stations are placed in counties by tract)")
    return pl.read_parquet(path, columns=["lat", "lon", "geoid"])


def stations(raw_dir: Path, source: dict) -> list[dict]:
    """Every rail station facility row, with its coordinates (or None), county and state."""
    check_view(raw_dir, source)
    rows = json.loads((raw_dir / ROWS_FILE).read_text())
    if len(rows) >= LIMIT:
        raise ValueError(f"{ROWS_FILE}: {len(rows)} rows, the query limit; raise LIMIT so no station is missed")
    types, modes = set(source["fetch"]["facility_types"]), set(source["fetch"]["rail_modes"])
    tracts = _Tracts(_tract_table(raw_dir))
    out = []
    for r in rows:
        if r.get("facility_type") not in types or r.get("primary_mode_served") not in modes:
            raise ValueError(f"{ROWS_FILE}: a row outside the query's facility types or modes: {r.get('facility_id')}")
        xy = coordinates(r)
        geoid, miles = tracts.county(*xy) if xy else (None, None)
        state_fips = geoid[:2] if geoid else STATE_FIPS.get(str(r.get("state") or "").strip().upper())
        out.append({"ntd_id": str(r.get("ntd_id") or ""), "facility_id": str(r.get("facility_id") or ""),
                    "agency": r.get("agency_name"), "stop_name": r.get("facility_name"), "facility_type": r["facility_type"],
                    "modes": r["primary_mode_served"], "report_year": int(r["report_year"]) if r.get("report_year") else None,
                    "lat": xy[0] if xy else None, "lon": xy[1] if xy else None, "county_geoid": geoid,
                    "state_fips": state_fips, "tract_miles": miles})
    return out


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    rows = [r for r in stations(raw_dir, source) if r["lat"] is not None]
    years = {r["report_year"] for r in rows}
    if years != {int(source["fetch"]["report_year"])}:
        raise ValueError(f"{ROWS_FILE}: report years {sorted(y for y in years if y)} (sources.yaml records {source['fetch']['report_year']})")
    df = pl.DataFrame(rows, schema={"ntd_id": pl.Utf8, "facility_id": pl.Utf8, "agency": pl.Utf8, "stop_name": pl.Utf8,
                                    "facility_type": pl.Utf8, "modes": pl.Utf8, "report_year": pl.Int32, "lat": pl.Float64,
                                    "lon": pl.Float64, "county_geoid": pl.Utf8, "state_fips": pl.Utf8, "tract_miles": pl.Float64})
    # Platforms or sections of one station appear as several facilities: keep one per agency per ~50 m (as before).
    return (
        df.with_columns(stop_id=pl.col("facility_id"), street_running=pl.lit(False))
        .with_columns(cell=(pl.col("lat") * 2000).round(0).cast(pl.Int64).cast(pl.Utf8) + "," + (pl.col("lon") * 2000).round(0).cast(pl.Int64).cast(pl.Utf8))
        .sort("ntd_id", "facility_id")
        .unique(["ntd_id", "cell"], keep="first", maintain_order=True)
        .drop("cell", "tract_miles")
        .select("ntd_id", "stop_id", "stop_name", "agency", "facility_type", "modes", "lat", "lon", "street_running",
                "county_geoid", "state_fips", "report_year")
    )


def extra_tables(raw_dir: Path, source: dict) -> dict[str, pl.DataFrame]:
    """rail_station_coverage: per state, the rail station facilities the inventory lists, those with coordinates (used)
    and those by street address only (left missing, never geocoded)."""
    rows = stations(raw_dir, source)
    per: dict[str, list[int]] = {}
    for r in rows:
        k = r["state_fips"] or ""
        n = per.setdefault(k, [0, 0])
        n[0] += 1
        n[1] += r["lat"] is not None
    return {COVERAGE_TABLE: pl.DataFrame(
        [{"state_fips": k or None, "state_abbr": STATE_ABBR.get(k), "stations": n[0], "with_coordinates": n[1], "address_only": n[0] - n[1]}
         for k, n in sorted(per.items())],
        schema={"state_fips": pl.Utf8, "state_abbr": pl.Utf8, "stations": pl.Int64, "with_coordinates": pl.Int64, "address_only": pl.Int64})}


def provenance_extra(raw_dir: Path) -> dict:
    view = json.loads((raw_dir / VIEW_FILE).read_text())
    return {"dataset_page": f"https://data.transportation.gov/d/{DATASET}", "dataset_name": view.get("name"),
            "license_as_stated": (view.get("license") or {}).get("name"), "attribution": view.get("attribution"),
            "rows_updated_at": view.get("rowsUpdatedAt")}
