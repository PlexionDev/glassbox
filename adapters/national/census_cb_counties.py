"""Census cartographic boundary file — county outlines as simplified map paths.

What:   One row per county with its outline as an SVG path in an Albers equal-area
        projection (kilometres), for static maps (validation maps of misses, D-057)
        and later the app's maps.
Why:    Maps must show where estimates miss; boundaries are public domain.
Input:  cb_{vintage}_us_county_20m.zip (shapefile, 1:20,000,000) — or, for the
        offline fixtures, county_shapes_extract.json with the same output columns.
Output: table `county_shapes`: geoid, state_fips, name, path, cx, cy.
Source: https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html
        (public domain, U.S. Government work).
Note:   Lower 48 + DC only (Alaska, Hawaii and territories need inset maps; not yet drawn).
"""

from __future__ import annotations

import io
import json
import math
import zipfile
from pathlib import Path

import polars as pl

TABLE = "county_shapes"
EXTRACT = "county_shapes_extract.json"
FIXTURE_FILES = [EXTRACT]
SKIP_STATES = {"02", "15", "60", "66", "69", "72", "78"}

# Albers equal-area conic, USGS standard parallels for the conterminous U.S.
_R, _LAT1, _LAT2, _LAT0, _LON0 = 6371.0, 29.5, 45.5, 37.5, -96.0
_n = (math.sin(math.radians(_LAT1)) + math.sin(math.radians(_LAT2))) / 2
_C = math.cos(math.radians(_LAT1)) ** 2 + 2 * _n * math.sin(math.radians(_LAT1))
_rho0 = _R * math.sqrt(_C - 2 * _n * math.sin(math.radians(_LAT0))) / _n


def albers(lon: float, lat: float) -> tuple[float, float]:
    rho = _R * math.sqrt(_C - 2 * _n * math.sin(math.radians(lat))) / _n
    theta = _n * math.radians(lon - _LON0)
    return rho * math.sin(theta), -(_rho0 - rho * math.cos(theta))  # y grows downward (SVG)


def _name(source: dict) -> str:
    return f"cb_{source['fetch']['vintage']}_us_county_20m.zip"


def files(source: dict) -> list[tuple[str, str]]:
    v = source["fetch"]["vintage"]
    return [(f"https://www2.census.gov/geo/tiger/GENZ{v}/shp/{_name(source)}", _name(source))]


def _path(parts: list[list[tuple[float, float]]]) -> tuple[str, float, float]:
    out, xs, ys = [], [], []
    for ring in parts:
        pts, last = [], None
        for lon, lat in ring:
            x, y = albers(lon, lat)
            p = (round(x, 1), round(y, 1))
            if p != last:
                pts.append(p)
                last = p
        if len(pts) >= 3:
            out.append("M" + "L".join(f"{x:g},{y:g}" for x, y in pts) + "Z")
            xs += [p[0] for p in pts]
            ys += [p[1] for p in pts]
    return "".join(out), (sum(xs) / len(xs) if xs else 0.0), (sum(ys) / len(ys) if ys else 0.0)


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    extract = raw_dir / EXTRACT
    if extract.exists():
        return pl.DataFrame(json.loads(extract.read_text())["rows"]).sort("geoid")
    import shapefile  # pyshp (MIT)

    with zipfile.ZipFile(raw_dir / _name(source)) as z:
        stem = _name(source)[:-4]
        r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), dbf=io.BytesIO(z.read(stem + ".dbf")))
        fields = [f[0] for f in r.fields[1:]]
        rows = []
        for sr in r.iterShapeRecords():
            rec = dict(zip(fields, sr.record))
            if rec["STATEFP"] in SKIP_STATES:
                continue
            pts, idx = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
            path, cx, cy = _path([pts[idx[i]:idx[i + 1]] for i in range(len(idx) - 1)])
            rows.append({"geoid": rec["GEOID"], "state_fips": rec["STATEFP"], "name": rec["NAME"], "path": path,
                         "cx": round(cx, 1), "cy": round(cy, 1)})
    return pl.DataFrame(rows).sort("geoid")
