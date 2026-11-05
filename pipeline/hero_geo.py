"""Boundaries for the home page hero prototype (docs/HERO-PROTOTYPE.md): states, Pennsylvania counties and districts.

What:   Reads the Census cartographic boundary files at 1:500,000 (2024) that pipeline/hero_sources.py fetched through
        the source guard (data/raw/hero_cb_500k/): states, counties, and Pennsylvania's state legislative districts
        (upper = Senate, lower = House). Writes app/public/hero/geo.json with
          - land: one polygon set per state (50 states and DC; territories not drawn), Alaska and Hawaii moved into
            insets (scaled and shifted in longitude and latitude, labelled "not to scale" on screen);
          - mask: everything outside the states' land (the hero paints it as water, above the terrain images, so the
            land-cover and relief images show only inside the United States); the nation's outline is found by
            cancelling the edges two states share;
          - counties: Pennsylvania's 67 counties; districts.house (203) and districts.senate (50).
        Rings are simplified with Douglas-Peucker in degrees (states 0.004, counties 0.0008, districts 0.0007, about
        400, 80 and 70 m; islands under about 20 km2 dropped from the states), each ring on its own, so neighbouring lines may part by up to that distance.
Why:    The hero draws counties and districts only, never parcels, from public-domain Census boundaries, with no tile
        server and no third-party map source. Pure Python (pyshp, MIT); no GEOS.
Input:  cb_2024_us_state_500k.zip, cb_2024_us_county_500k.zip, cb_2024_42_sldu_500k.zip, cb_2024_42_sldl_500k.zip
        (public domain, U.S. Government work, 17 U.S.C. 105).
Output: app/public/hero/geo.json (with each source zip's SHA-256).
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
RAW = ROOT / "data" / "raw" / "hero_cb_500k"
OUT = ROOT / "app" / "public" / "hero" / "geo.json"
SKIP = {"60", "66", "69", "72", "78"}  # territories: not drawn
FOCUS = "42"  # Pennsylvania
TOL = {"state": 0.004, "county": 0.0008, "district": 0.0007}
MIN_AREA = {"state": 0.002}  # square degrees (about 20 km2): smaller islands are not drawn at the national scale
DP = 5
OUT_DP = 4  # about 10 m in the written file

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


def _dp(pts: list[tuple[float, float]], tol: float) -> list[tuple[float, float]]:
    """Douglas-Peucker on an open polyline (iterative)."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    t2 = tol * tol
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = pts[a], pts[b]
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        best, bi = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
            d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > best:
                best, bi = d, i
        if best > t2:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, k in zip(pts, keep) if k]


def _simplify_ring(ring, tol: float, kind: str = "") -> list[list[float]] | None:
    pts = [(round(x, DP), round(y, DP)) for x, y in ring]
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    # split the closed ring at its farthest point from the start so both halves keep their shape
    far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    out = _dp(pts[:far + 1], tol)[:-1] + _dp(pts[far:], tol)
    if len(out) < 4 or abs(_area(out)) < MIN_AREA.get(kind, 0):
        return None
    return [[round(x, OUT_DP), round(y, OUT_DP)] for x, y in out]


def _read(name: str):
    import shapefile  # pyshp (MIT)
    raw = (RAW / name).read_bytes()
    z = zipfile.ZipFile(io.BytesIO(raw))
    stem = name[:-4]
    r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), dbf=io.BytesIO(z.read(stem + ".dbf")))
    fields = [f[0] for f in r.fields[1:]]
    return [(dict(zip(fields, sr.record)), sr.shape) for sr in r.iterShapeRecords()], hashlib.sha256(raw).hexdigest()


def _area(r) -> float:
    return sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1)) / 2


def _inside(p, ring) -> bool:
    x, y, c = p[0], p[1], False
    for i in range(len(ring) - 1):
        (x1, y1), (x2, y2) = ring[i], ring[i + 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _chain(segments) -> list[list[tuple[float, float]]]:
    """Joins outline segments into closed loops (vertex adjacency)."""
    adj: dict = defaultdict(list)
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


def _polys(shape, fips: str, tol: float, kind: str = "") -> list:
    """MultiPolygon coordinates: shapefile outer rings are clockwise, holes counter-clockwise and follow their outer ring."""
    polys: list = []
    for ring in _rings(shape):
        s = _simplify_ring([_inset(fips, x, y) for x, y in ring], tol, kind)
        if not s:
            continue
        if _area(s) > 0 and polys:  # counter-clockwise: a hole of the last outer ring
            polys[-1].append(s)
        else:
            polys.append([s])
    return polys


def _features(rows, key: str, tol: float) -> dict:
    out = [{"type": "Feature", "properties": {"id": rec[key], "name": rec["NAMELSAD"]},
            "geometry": {"type": "MultiPolygon", "coordinates": _polys(shape, FOCUS, tol)}}
           for rec, shape in rows if rec["STATEFP"] == FOCUS]
    return {"type": "FeatureCollection", "features": sorted(out, key=lambda f: f["properties"]["id"])}


def build() -> dict:
    states, sha_state = _read("cb_2024_us_state_500k.zip")
    counties, sha_county = _read("cb_2024_us_county_500k.zip")
    upper, sha_u = _read("cb_2024_42_sldu_500k.zip")
    lower, sha_l = _read("cb_2024_42_sldl_500k.zip")
    land = []
    nation_segs: dict = {}
    for rec, shape in sorted(states, key=lambda t: t[0]["STATEFP"]):
        st = rec["STATEFP"]
        if st in SKIP:
            continue
        polys = _polys(shape, st, TOL["state"], "state")
        props = {"abbr": rec["STUSPS"], "name": rec["NAME"], "inset": st in INSETS}
        land.append({"type": "Feature", "properties": props, "geometry": {"type": "MultiPolygon", "coordinates": polys}})
        for ring in _rings(shape):  # unsimplified, rounded: shared state borders cancel exactly
            c = [(round(x, DP), round(y, DP)) for x, y in (_inset(st, x, y) for x, y in ring)]
            for i in range(len(c) - 1):
                k = frozenset((c[i], c[i + 1]))
                if len(k) < 2:
                    continue
                if k in nation_segs:
                    del nation_segs[k]
                else:
                    nation_segs[k] = (c[i], c[i + 1])
    holes: list = []
    for lp in sorted(_chain(list(nation_segs.values())), key=lambda r: -abs(_area(r))):
        if any(_inside(lp[0], h) for h in holes):  # a lake inside the land stays land
            continue
        s = _simplify_ring(lp, TOL["state"], "state")
        if s:
            holes.append(s)
    mask = {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[[-179, -80], [179, -80], [179, 84], [-179, 84], [-179, -80]], *holes]}}
    county_fc = _features(counties, "GEOID", TOL["county"])
    for f in county_fc["features"]:
        f["properties"] = {"geoid": f["properties"]["id"], "name": f["properties"]["name"]}
    src = lambda name, sha, what: {"file": name, "sha256": sha, "what": what}
    return {
        "about": "Boundaries for the hero prototype (pipeline/hero_geo.py), Census cartographic boundary files 1:500,000 (2024). Alaska and Hawaii are moved into insets, not to scale.",
        "sources": [src("cb_2024_us_state_500k.zip", sha_state, "states"), src("cb_2024_us_county_500k.zip", sha_county, "counties"),
                    src("cb_2024_42_sldu_500k.zip", sha_u, "Pennsylvania Senate districts"), src("cb_2024_42_sldl_500k.zip", sha_l, "Pennsylvania House districts")],
        "publisher": "U.S. Census Bureau", "license": "Public domain (U.S. Government work, 17 U.S.C. 105)",
        "simplification_degrees": TOL,
        "insets": {st: {"source_anchor": a, "target": t, "scale": s} for st, (a, t, s) in INSETS.items()},
        "land": {"type": "FeatureCollection", "features": land},
        "mask": {"type": "FeatureCollection", "features": [mask]},
        "counties": county_fc,
        "districts": {"house": _features(lower, "SLDLST", TOL["district"]), "senate": _features(upper, "SLDUST", TOL["district"])},
    }


def main() -> None:
    doc = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, separators=(",", ":")) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size:,} bytes): {len(doc['land']['features'])} states, "
          f"{len(doc['counties']['features'])} counties, {len(doc['districts']['house']['features'])} House and "
          f"{len(doc['districts']['senate']['features'])} Senate districts, mask holes {len(doc['mask']['features'][0]['geometry']['coordinates']) - 1}")


if __name__ == "__main__":
    main()
