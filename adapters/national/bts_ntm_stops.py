"""USDOT/BTS National Transit Map — rail stops (light rail/trolley, subway, commuter rail).

What:   Every stop whose GTFS route types include 0 (tram/light rail),
        1 (subway/metro) or 2 (commuter/intercity rail), nationwide, with the
        reporting agency's NTD id and location.
Why:    "Major transit stops" for the TOD benchmark (D-050). Rail stations
        count as major transit stops under every state law reviewed; frequent
        bus stops need service frequency, which this layer lacks (planned).
Input:  ArcGIS REST query pages (JSON, 2,000 rows each, keyless).
Output: table `rail_stops`, one row per stop (deduplicated by NTD id + location),
        with `street_running`: a light-rail/trolley stop whose nearest route
        line of the same agency is listed in `street_running_routes`
        (sources.yaml) — such stops are major transit stops only if they meet
        the frequent-bus test (D-053), which needs schedules not yet cleared.
Source: NTAD National Transit Map Stops, compiled from GTFS that NTD reporters
        submit (FTA: "All GTFS data submitted to the NTD will enter the public
        domain"); layer licensed CC-BY-3.0 US — attribute USDOT/BTS.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from urllib.parse import urlencode

import polars as pl

TABLE = "rail_stops"
LAYER = "https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/NTAD_National_Transit_Map_Stops/FeatureServer/0/query"
RAIL_TYPES = {"0": "light rail / trolley", "1": "subway / metro", "2": "commuter rail"}
WHERE = "stop_type LIKE '%0%' OR stop_type LIKE '%1%' OR stop_type LIKE '%2%'"
FIELDS = "OBJECTID,ntd_id,stop_id,stop_name,stop_type,location_type,stop_lat,stop_lon,download_date"
PAGE = 2000
ROUTES = LAYER.replace("NTAD_National_Transit_Map_Stops", "NTAD_National_Transit_Map_Routes")
ROUTES_FILE = "ntm_light_rail_routes.json"


def files(source: dict) -> list[tuple[str, str]]:
    pages = source["fetch"]["pages"]
    out = []
    for i in range(pages):
        q = urlencode({"where": WHERE, "outFields": FIELDS, "returnGeometry": "false", "orderByFields": "OBJECTID",
                       "resultOffset": i * PAGE, "resultRecordCount": PAGE, "f": "json"})
        out.append((f"{LAYER}?{q}", f"ntm_rail_stops_{i:02d}.json"))
    # Light-rail / trolley route lines (GTFS route type 0), simplified, to tell street-running stops apart.
    q = urlencode({"where": "route_type='0'", "outFields": "ntd_id,route_short_name", "returnGeometry": "true",
                   "maxAllowableOffset": 0.0003, "geometryPrecision": 5, "resultRecordCount": PAGE, "f": "json"})
    out.append((f"{ROUTES}?{q}", ROUTES_FILE))
    return out


def _segment_miles(lat: float, lon: float, a: list[float], b: list[float]) -> float:
    """Distance from a point to a segment, in miles (local flat approximation)."""
    kx = 69.17 * math.cos(math.radians(lat))
    ax, ay, bx, by = (a[0] - lon) * kx, (a[1] - lat) * 69.17, (b[0] - lon) * kx, (b[1] - lat) * 69.17
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
    return math.hypot(ax + t * dx, ay + t * dy)


def nearest_route(lat: float, lon: float, lines: list[tuple[str, list[list[float]]]]) -> str | None:
    best, name = float("inf"), None
    for route, path in lines:
        for a, b in zip(path, path[1:]):
            d = _segment_miles(lat, lon, a, b)
            if d < best:
                best, name = d, route
    return name


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    rows, last_full = [], True
    for _, name in files(source):
        path = raw_dir / name
        if not path.exists():
            continue
        feats = json.loads(path.read_text()).get("features", [])
        last_full = len(feats) == PAGE
        for f in feats:
            a = f["attributes"]
            # stop_type is a ";"-joined list of GTFS route types; "11" (trolleybus) is not rail.
            modes = {t for t in str(a.get("stop_type") or "").split(";") if t in RAIL_TYPES}
            if not modes or a.get("stop_lat") is None:
                continue
            rows.append({"ntd_id": a["ntd_id"], "stop_id": str(a["stop_id"]), "stop_name": a["stop_name"],
                         "modes": ";".join(sorted(modes)), "lat": float(a["stop_lat"]), "lon": float(a["stop_lon"]),
                         "download_date": str(a.get("download_date") or "")})
    if last_full:
        raise ValueError("last page was full — raise fetch.pages in pipeline/sources.yaml so no stops are missed")
    routes_path = raw_dir / ROUTES_FILE
    lines: dict[str, list[tuple[str, list[list[float]]]]] = {}
    if routes_path.exists():
        for f in json.loads(routes_path.read_text()).get("features", []):
            a = f["attributes"]
            for path in (f.get("geometry") or {}).get("paths", []):
                lines.setdefault(a["ntd_id"], []).append((str(a["route_short_name"]), path))
    street = {str(k): set(map(str, v)) for k, v in (source.get("street_running_routes") or {}).items()}
    for r in rows:
        listed = street.get(r["ntd_id"])
        r["street_running"] = bool(
            listed and r["modes"] == "0" and r["ntd_id"] in lines and nearest_route(r["lat"], r["lon"], lines[r["ntd_id"]]) in listed
        )
    df = pl.DataFrame(rows)
    # Platforms of one station appear as several stops: keep one per agency per ~50 m.
    return (
        df.with_columns(cell=(pl.col("lat") * 2000).round(0).cast(pl.Int64).cast(pl.Utf8) + "," + (pl.col("lon") * 2000).round(0).cast(pl.Int64).cast(pl.Utf8))
        .unique(["ntd_id", "cell"], keep="first", maintain_order=True)
        .drop("cell")
        .sort("ntd_id", "stop_id")
    )
