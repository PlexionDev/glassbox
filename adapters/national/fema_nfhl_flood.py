"""FEMA National Flood Hazard Layer (NFHL) — share of each county's mapped area in the flood hazard area.

What:   For every county with a digital flood map, the mapped area (square
        degrees), the share of it inside the Special Flood Hazard Area (zones
        A, AE, AH, AO, AR, A99, V, VE), the share in coastal high-hazard V
        zones (V, VE), and the share in A-type zones.
Why:    Flood-zone construction rules (elevation, flood-resistant materials,
        breakaway walls in V zones) raise the cost of building in some counties;
        the hazard-cost tiers need a county-level flood exposure measure.
Input:  Two kinds of ArcGIS REST statistics responses (JSON, keyless), no
        geometry is downloaded:
        - one file per state: sum of polygon area grouped by DFIRM_ID and
          FLD_ZONE over layer 28 "Flood Hazard Zones" (about 80-170 s each, the
          server does the work; the host resets connections, so retry);
        - one national file: layer 22 "Political Jurisdictions", grouped by
          DFIRM_ID and county FIPS, for the community-based DFIRM_IDs only.
Output: table `hazard_flood_county`, one row per county: geoid, mapped_area,
        sfha_share, vzone_share, a_share, n_dfirm, basis. Counties without a
        digital map are absent (the model treats them as unknown).
Method: Countywide DFIRM_IDs look like "42003C": the county is the first five
        characters. Community-based DFIRM_IDs (a six-digit community id such
        as "420757", Philadelphia) are assigned to the county that holds most
        of the jurisdiction's area in layer 22 and rolled up with that county's
        other IDs (basis "community rollup"). Shares divide by mapped area
        without OPEN WATER, so lakes and coast do not dilute them.
Source: FEMA NFHL MapServer, https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer
        (U.S. Government work, public domain; the service publishes no terms).
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlencode

import polars as pl

TABLE = "hazard_flood_county"
SERVICE = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
# 50 states + DC (+ Puerto Rico, which has digital maps in the layer).
STATE_FIPS = [
    "01", "02", "04", "05", "06", "08", "09", "10", "11", "12", "13", "15", "16", "17", "18", "19", "20", "21",
    "22", "23", "24", "25", "26", "27", "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39",
    "40", "41", "42", "44", "45", "46", "47", "48", "49", "50", "51", "53", "54", "55", "56", "72",
]
SFHA_ZONES = {"A", "AE", "AH", "AO", "AR", "A99", "V", "VE"}
A_ZONES = SFHA_ZONES - {"V", "VE"}
V_ZONES = {"V", "VE"}
NOT_LAND = {"OPEN WATER"}
MAPPING_FILE = "nfhl_community_to_county.json"


def _state_file(fips: str) -> str:
    return f"nfhl_zone_area_{fips}.json"


def _query(layer: int, where: str, stats: list[dict], group: str) -> str:
    q = urlencode({"where": where, "outStatistics": json.dumps(stats, separators=(",", ":")),
                   "groupByFieldsForStatistics": group, "f": "json"})
    return f"{SERVICE}/{layer}/query?{q}"


def files(source: dict) -> list[tuple[str, str]]:
    area = [{"statisticType": "sum", "onStatisticField": "SHAPE.STArea()", "outStatisticFieldName": "area"}]
    out = [(_query(28, f"DFIRM_ID LIKE '{fips}%'", area, "DFIRM_ID,FLD_ZONE"), _state_file(fips)) for fips in STATE_FIPS]
    both = [{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}, *area]
    # Community-based ids only: the sixth character of a countywide id is "C".
    out.append((_query(22, "DFIRM_ID NOT LIKE '_____C'", both, "DFIRM_ID,ST_FIPS,CO_FIPS"), MAPPING_FILE))
    return out


def _features(path: Path) -> list[dict]:
    data = json.loads(path.read_text())
    if "error" in data:
        raise ValueError(f"{path.name}: server error {data['error']}")
    if data.get("exceededTransferLimit"):
        raise ValueError(f"{path.name}: result truncated by the server's record limit")
    return [f["attributes"] for f in data.get("features", [])]


def community_counties(path: Path) -> dict[str, str]:
    """Community-based DFIRM_ID -> 5-digit county geoid holding most of its area."""
    best: dict[str, tuple[float, str]] = {}
    for a in _features(path):
        geoid = f"{a['ST_FIPS']}{a['CO_FIPS']}"
        area = float(a["area"] or 0.0)
        if a["DFIRM_ID"] not in best or area > best[a["DFIRM_ID"]][0]:
            best[a["DFIRM_ID"]] = (area, geoid)
    return {k: v[1] for k, v in best.items()}


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    mapping_path = raw_dir / MAPPING_FILE
    community = community_counties(mapping_path) if mapping_path.exists() else {}
    zone_area: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    ids: dict[str, set[str]] = defaultdict(set)
    rollup: set[str] = set()
    for fips in STATE_FIPS:
        path = raw_dir / _state_file(fips)
        if not path.exists():
            continue
        for a in _features(path):
            dfirm, zone = a["DFIRM_ID"], (a["FLD_ZONE"] or "").strip().upper()
            if dfirm.endswith("C"):
                geoid = dfirm[:5]
            elif dfirm in community:
                geoid = community[dfirm]
            else:
                continue  # community id with no county in layer 22: cannot be placed, left out
            if not dfirm.endswith("C"):
                rollup.add(geoid)
            ids[geoid].add(dfirm)
            zone_area[geoid][zone] += float(a["area"] or 0.0)
    rows = []
    for geoid, zones in zone_area.items():
        total = sum(zones.values())
        land = sum(v for z, v in zones.items() if z not in NOT_LAND)
        if land <= 0:
            continue
        sfha = sum(v for z, v in zones.items() if z in SFHA_ZONES)
        rows.append({
            "geoid": geoid,
            "mapped_area": total,
            "sfha_share": sfha / land,
            "vzone_share": sum(v for z, v in zones.items() if z in V_ZONES) / land,
            "a_share": sum(v for z, v in zones.items() if z in A_ZONES) / land,
            "n_dfirm": len(ids[geoid]),
            "basis": "community rollup" if geoid in rollup else "countywide",
        })
    schema = {"geoid": pl.Utf8, "mapped_area": pl.Float64, "sfha_share": pl.Float64, "vzone_share": pl.Float64,
              "a_share": pl.Float64, "n_dfirm": pl.Int64, "basis": pl.Utf8}
    return pl.DataFrame(rows, schema=schema).sort("geoid")
