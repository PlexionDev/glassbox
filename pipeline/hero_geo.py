"""Boundaries for the home page hero prototype (docs/HERO-PROTOTYPE.md): state land, state outlines, Pennsylvania counties.

What:   Reads the Census cartographic boundary county file the pipeline already fetched through the source guard
        (data/raw/census_cb_counties/cb_2024_us_county_20m.zip, source census_cb_counties in pipeline/sources.yaml)
        and writes app/public/hero/geo.json: one land polygon set per state (counties merged by cancelling the edges
        two counties share), state outlines, Pennsylvania's 67 counties with their names, and Alaska and Hawaii moved
        into insets (scaled and shifted in longitude and latitude; insets are not to scale and are labelled so).
Why:    The hero draws counties and districts only, never parcels, from public-domain Census boundaries, with no
        tile server and no third-party map source. Pure Python (pyshp, MIT); no GEOS.
Input:  the cartographic boundary zip above (public domain, U.S. Government work, 17 U.S.C. 105).
Output: app/public/hero/geo.json (with the source zip's SHA-256, vintage and licence).
Run:    uv run --frozen python -m pipeline.hero_geo
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ZIP = ROOT / "data" / "raw" / "census_cb_counties" / "cb_2024_us_county_20m.zip"
OUT = ROOT / "app" / "public" / "hero" / "geo.json"
SKIP = {"60", "66", "69", "72", "78"}  # territories: not drawn
FOCUS = {"42"}  # states whose counties are written with names (Pennsylvania)
NAT_DP = 3  # ~100 m: enough at national zoom
COUNTY_DP = 4

# Insets: (anchor lon, anchor lat) of the source, (target lon, target lat), (scale lon, scale lat).
INSETS = {
    "02": ((-152.0, 63.0), (-104.5, 24.2), (0.21, 0.145)),  # Alaska
    "15": ((-157.4, 20.6), (-91.6, 24.0), (1.0, 1.0)),  # Hawaii
}


def _inset(fips: str, lon: float, lat: float) -> tuple[float, float]:
    if fips not in INSETS:
        return lon, lat
    if lon > 0:  # Aleutians across the antimeridian
        lon -= 360
    (ax, ay), (tx, ty), (sx, sy) = INSETS[fips]
    return tx + (lon - ax) * sx, ty + (lat - ay) * sy


def _rings(shape) -> list[list[tuple[float, float]]]:
    pts, idx = shape.points, list(shape.parts) + [len(shape.points)]
    return [pts[idx[i]:idx[i + 1]] for i in range(len(idx) - 1)]


def _clean(ring, dp: int) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for x, y in ring:
        p = (round(x, dp), round(y, dp))
        if not out or out[-1] != p:
            out.append(p)
    if len(out) > 1 and out[0] != out[-1]:
        out.append(out[0])
    return out


def _area(r) -> float:
    return sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1)) / 2


def _inside(p, ring) -> bool:
    x, y, c = p[0], p[1], False
    for i in range(len(ring) - 1):
        (x1, y1), (x2, y2) = ring[i], ring[i + 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _chain(segments: list[tuple[tuple[float, float], tuple[float, float]]]) -> list[list[tuple[float, float]]]:
    """Joins outline segments into closed loops (vertex adjacency; any choice at a shared vertex still closes)."""
    adj: dict[tuple[float, float], list[int]] = defaultdict(list)
    for i, (a, b) in enumerate(segments):
        adj[a].append(i)
        adj[b].append(i)
    used = [False] * len(segments)
    loops = []
    for i in range(len(segments)):
        if used[i]:
            continue
        used[i] = True
        a, b = segments[i]
        loop, cur = [a, b], b
        while cur != a:
            nxt = next((j for j in adj[cur] if not used[j]), None)
            if nxt is None:
                break
            used[nxt] = True
            s, e = segments[nxt]
            cur = e if s == cur else s
            loop.append(cur)
        if len(loop) >= 4 and loop[0] == loop[-1]:
            loops.append(loop)
    return loops


def _polygons(loops) -> list[list[list[tuple[float, float]]]]:
    """Outer loops with the loops inside them as holes (nesting depth by point-in-ring)."""
    loops = sorted(loops, key=lambda r: -abs(_area(r)))
    polys: list[list] = []
    for r in loops:
        depth = sum(1 for p in polys for ring in p[:1] if _inside(r[0], ring))
        if depth % 2 == 1:
            host = next(p for p in reversed(polys) if _inside(r[0], p[0]))
            host.append(r)
        else:
            polys.append([r])
    return polys


def _rnd(ring):
    return [[x, y] for x, y in ring]


def build() -> dict:
    import shapefile  # pyshp (MIT)

    raw = ZIP.read_bytes()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        r = shapefile.Reader(shp=io.BytesIO(z.read("cb_2024_us_county_20m.shp")), dbf=io.BytesIO(z.read("cb_2024_us_county_20m.dbf")))
        fields = [f[0] for f in r.fields[1:]]
        seg_count: dict[str, dict[frozenset, tuple]] = defaultdict(dict)
        names: dict[str, tuple[str, str]] = {}
        counties = []
        for sr in r.iterShapeRecords():
            rec = dict(zip(fields, sr.record))
            st = rec["STATEFP"]
            if st in SKIP:
                continue
            names[st] = (rec["STUSPS"], rec["STATE_NAME"])
            rings = [[_inset(st, x, y) for x, y in ring] for ring in _rings(sr.shape)]
            segs = seg_count[st]
            for ring in rings:
                c = _clean(ring, NAT_DP)
                for i in range(len(c) - 1):
                    k = frozenset((c[i], c[i + 1]))
                    if len(k) < 2:
                        continue
                    if k in segs:
                        del segs[k]  # shared by two counties of the state: internal
                    else:
                        segs[k] = (c[i], c[i + 1])
            if st in FOCUS:
                polys = [[_rnd(_clean(ring, COUNTY_DP))] for ring in rings]
                counties.append({"type": "Feature", "properties": {"geoid": rec["GEOID"], "name": rec["NAMELSAD"]},
                                 "geometry": {"type": "MultiPolygon", "coordinates": polys}})
    land, lines = [], []
    for st, segs in sorted(seg_count.items()):
        loops = _chain(list(segs.values()))
        polys = _polygons(loops)
        abbr, name = names[st]
        props = {"abbr": abbr, "name": name, "inset": st in INSETS}
        land.append({"type": "Feature", "properties": props, "geometry": {"type": "MultiPolygon", "coordinates": [[_rnd(rg) for rg in p] for p in polys]}})
        lines.append({"type": "Feature", "properties": props, "geometry": {"type": "MultiLineString", "coordinates": [_rnd(lp) for lp in loops]}})
    counties.sort(key=lambda f: f["properties"]["geoid"])
    return {
        "about": "Boundaries for the hero prototype (pipeline/hero_geo.py). Alaska and Hawaii are moved into insets, not to scale.",
        "source": {"id": "census_cb_counties", "file": ZIP.name, "sha256": hashlib.sha256(raw).hexdigest(),
                   "publisher": "U.S. Census Bureau", "version": "2024 cartographic boundary file, 1:20,000,000",
                   "license": "Public domain (U.S. Government work, 17 U.S.C. 105)"},
        "insets": {st: {"source_anchor": a, "target": t, "scale": s} for st, (a, t, s) in INSETS.items()},
        "land": {"type": "FeatureCollection", "features": land},
        "outlines": {"type": "FeatureCollection", "features": lines},
        "counties": {"type": "FeatureCollection", "features": counties},
    }


def main() -> None:
    doc = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size:,} bytes): {len(doc['land']['features'])} states, {len(doc['counties']['features'])} focus counties")


if __name__ == "__main__":
    main()
