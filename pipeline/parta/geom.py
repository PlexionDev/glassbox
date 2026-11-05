"""Part A overlay helpers (E-185; D-317): pure-Python point-in-polygon with a grid index, and the Lambert conformal
conic forward projection for the PA state plane polygons. No GEOS (CLAUDE.md §1d: GEOS tools only in the pipeline;
none is needed here).
"""

from __future__ import annotations

import io
import math
import zipfile
from pathlib import Path


def point_in_ring(x: float, y: float, ring) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class PolygonIndex:
    """Polygons as lists of rings (even-odd across rings, so holes count out), bucketed on a grid of cell size `cell`."""

    def __init__(self, polygons: list[list[list[tuple[float, float]]]], cell: float):
        self.polys, self.cell, self.grid = [], cell, {}
        for rings in polygons:
            rings = [r for r in rings if len(r) >= 3]
            if not rings:
                continue
            xs = [p[0] for r in rings for p in r]
            ys = [p[1] for r in rings for p in r]
            bb = (min(xs), min(ys), max(xs), max(ys))
            k = len(self.polys)
            self.polys.append((bb, rings))
            for gx in range(int(math.floor(bb[0] / cell)), int(math.floor(bb[2] / cell)) + 1):
                for gy in range(int(math.floor(bb[1] / cell)), int(math.floor(bb[3] / cell)) + 1):
                    self.grid.setdefault((gx, gy), []).append(k)

    def contains(self, x: float, y: float) -> bool:
        for k in self.grid.get((int(math.floor(x / self.cell)), int(math.floor(y / self.cell))), ()):
            bb, rings = self.polys[k]
            if bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3] and sum(point_in_ring(x, y, r) for r in rings) % 2 == 1:
                return True
        return False


def read_shapefile_zip(path: Path, stem: str) -> list[tuple[dict, list[list[tuple[float, float]]]]]:
    import shapefile  # pyshp (MIT)

    with zipfile.ZipFile(path) as z:
        r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), dbf=io.BytesIO(z.read(stem + ".dbf")))
        fields = [f[0] for f in r.fields[1:]]
        out = []
        for sr in r.iterShapeRecords():
            pts, idx = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
            rings = [[(float(x), float(y)) for x, y in pts[idx[i]:idx[i + 1]]] for i in range(len(idx) - 1)]
            out.append((dict(zip(fields, sr.record)), rings))
    return out


class LambertConformalConic:
    """Forward LCC (2 standard parallels) on an ellipsoid, EPSG guidance note 7-2 formulas; output in the false
    easting/northing units given by `unit_m` (metres per output unit)."""

    def __init__(self, a: float, inv_f: float, lat0: float, lon0: float, lat1: float, lat2: float, fe: float, fn: float, unit_m: float):
        f = 1 / inv_f
        self.e = math.sqrt(2 * f - f * f)
        self.a, self.lon0, self.fe, self.fn, self.unit = a, math.radians(lon0), fe, fn, unit_m
        m = lambda p: math.cos(p) / math.sqrt(1 - (self.e * math.sin(p)) ** 2)
        t = lambda p: math.tan(math.pi / 4 - p / 2) / ((1 - self.e * math.sin(p)) / (1 + self.e * math.sin(p))) ** (self.e / 2)
        p0, p1, p2 = map(math.radians, (lat0, lat1, lat2))
        self.n = (math.log(m(p1)) - math.log(m(p2))) / (math.log(t(p1)) - math.log(t(p2)))
        self.F = m(p1) / (self.n * t(p1) ** self.n)
        self._t = t
        self.r0 = a * self.F * t(p0) ** self.n

    def forward(self, lon: float, lat: float) -> tuple[float, float]:
        p = math.radians(lat)
        r = self.a * self.F * self._t(p) ** self.n
        th = self.n * (math.radians(lon) - self.lon0)
        x = r * math.sin(th) / self.unit + self.fe
        y = (self.r0 - r * math.cos(th)) / self.unit + self.fn
        return x, y


# NAD83(2011) / Pennsylvania South (US survey feet), from the easement file's .prj.
PA_SOUTH_FTUS = LambertConformalConic(6378137.0, 298.257222101, 39.333333333333336, -77.75, 39.93333333333333, 40.966666666666669,
                                       1968500.0, 0.0, 0.30480060960121924)
