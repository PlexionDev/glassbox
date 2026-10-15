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
import math
import zipfile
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


SQDEG_TO_SQMI = 69.17 * 69.17  # × cos(latitude): one square degree in square miles


def _county_land(raw_dir: Path, vintage: int = 2024) -> dict[str, tuple[float, float, float]]:
    """County land and water area (sq mi) and latitude from the Census Gazetteer cached by census_gazetteer_counties."""
    zip_path = raw_dir.parent / "census_gazetteer_counties" / f"{vintage}_Gaz_counties_national.zip"
    if not zip_path.exists():
        return {}
    with zipfile.ZipFile(zip_path) as z:
        text = z.read(next(n for n in z.namelist() if n.endswith(".txt"))).decode("utf-8-sig")
    lines = [ln.rstrip().split("\t") for ln in text.splitlines() if ln.strip()]
    head = [h.strip() for h in lines[0]]
    i_g, i_l, i_w, i_lat = head.index("GEOID"), head.index("ALAND_SQMI"), head.index("AWATER_SQMI"), head.index("INTPTLAT")
    return {r[i_g]: (float(r[i_l]), float(r[i_lat]), float(r[i_w])) for r in lines[1:]}


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    land_of = _county_land(raw_dir, int(source.get("fetch", {}).get("gazetteer_vintage", 2024)))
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
        v_area = sum(v for z, v in zones.items() if z in V_ZONES)
        a_area = sum(v for z, v in zones.items() if z in A_ZONES)
        clipped = False
        if geoid in land_of:
            # Clip to land (D-055): zones drawn over bays, rivers and ocean count mapped area beyond the county's
            # land. The excess (capped at the county's water area) is water inside flood zones, removed from V and A
            # zones in proportion to their areas; shares are over county land area. An approximation — a
            # polygon-level clip against Census water areas is the exact fix.
            land_sqmi, lat, water_sqmi = land_of[geoid]
            to_sqmi = SQDEG_TO_SQMI * math.cos(math.radians(lat))
            v_sqmi, a_sqmi, mapped_sqmi = v_area * to_sqmi, a_area * to_sqmi, land * to_sqmi
            # never remove more than the county's actual water area (guards against area-conversion error)
            water = min(max(0.0, mapped_sqmi - land_sqmi), water_sqmi)
            clipped = water > 0
            flood_sqmi = v_sqmi + a_sqmi
            if flood_sqmi > 0:
                keep = max(0.0, flood_sqmi - water) / flood_sqmi
                v_sqmi, a_sqmi = v_sqmi * keep, a_sqmi * keep
            denom = min(mapped_sqmi, land_sqmi) if land_sqmi > 0 else mapped_sqmi
            v_share, a_share = v_sqmi / denom, a_sqmi / denom
        else:
            v_share, a_share = v_area / land, a_area / land
        rows.append({
            "geoid": geoid,
            "mapped_area": total,
            "sfha_share_unclipped": min(1.0, (v_area + a_area) / land),
            "vzone_share_unclipped": min(1.0, v_area / land),
            "sfha_share": min(1.0, v_share + a_share),
            "vzone_share": min(1.0, v_share),
            "a_share": min(1.0, a_share),
            "n_dfirm": len(ids[geoid]),
            "basis": ("community rollup" if geoid in rollup else "countywide") + ("; clipped to land" if clipped else ""),
        })
    schema = {"geoid": pl.Utf8, "mapped_area": pl.Float64, "sfha_share_unclipped": pl.Float64, "vzone_share_unclipped": pl.Float64, "sfha_share": pl.Float64, "vzone_share": pl.Float64,
              "a_share": pl.Float64, "n_dfirm": pl.Int64, "basis": pl.Utf8}
    return pl.DataFrame(rows, schema=schema).sort("geoid")
