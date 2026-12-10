"""Simplified county shapes for the per-state map files (D-460 (states lane); app/public/bundles/<st>/map.json).

What: reads the Census cartographic boundary county file already used by the hero map (data/raw/hero_cb_500k/
      cb_2024_us_county_500k.zip, public domain; fetched by pipeline/hero_geo.py's source guard, not here) and writes one
      file per state, outputs/app-maps/counties/<abbr>.json: {"geoid", "name", "polygons"} per county, rings simplified
      with Douglas-Peucker (pipeline/hero_geo.py) at TOL degrees and rounded to 3 decimals (about 100 m). Plain
      longitude and latitude: Alaska and Hawaii are not moved into insets here (the map applies hero/geo.json's insets).
Why:  the map shows Counties, House and Senate tabs for every covered state from one small file per state; app/scripts/
      build-maps.ts adds the figures. No fetching: the input is the committed pipeline's raw file.
Run:  uv run --frozen python -m pipeline.map_counties [AB,CD,...]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from pipeline.hero_geo import _area, _dp, _read, _rings

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "app-maps" / "counties"
TOL = 0.004  # degrees, about 400 m: a county is a few pixels wide at state zoom
DP = 3
MIN_AREA = 1e-6


def _ring(ring) -> list[list[float]] | None:
    pts = [(round(x, 5), round(y, 5)) for x, y in ring]
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
    out = _dp(pts[:far + 1], TOL)[:-1] + _dp(pts[far:], TOL)
    out = [[round(x, DP), round(y, DP)] for x, y in out]
    dedup = [p for i, p in enumerate(out) if i == 0 or p != out[i - 1]]
    if len(dedup) < 4 or abs(_area(dedup)) < MIN_AREA:
        return None
    return dedup


def build(only: set[str] | None = None) -> dict[str, list[dict]]:
    rows, _sha = _read("cb_2024_us_county_500k.zip")
    by: dict[str, list[dict]] = {}
    for rec, shape in rows:
        st = rec["STUSPS"]
        if only and st not in only:
            continue
        polys = []
        for ring in _rings(shape):
            r = _ring(ring)
            if r:
                polys.append([r])  # outer rings only; county holes (lakes) are not drawn
        if not polys:  # a tiny county keeps its largest ring unsimplified
            big = max(_rings(shape), key=lambda r: abs(_area(r)))
            polys = [[[[round(x, DP), round(y, DP)] for x, y in big]]]
        by.setdefault(st, []).append({"geoid": rec["GEOID"], "name": rec["NAMELSAD"], "polygons": polys})
    return by


def main() -> None:
    only = set(sys.argv[1].upper().split(",")) if len(sys.argv) > 1 else None
    OUT.mkdir(parents=True, exist_ok=True)
    for st, feats in sorted(build(only).items()):
        feats.sort(key=lambda f: f["geoid"])
        doc = {"source": "cb_2024_us_county_500k.zip (U.S. Census Bureau, public domain)", "tolerance_degrees": TOL, "decimals": DP, "counties": feats}
        (OUT / f"{st.lower()}.json").write_text(json.dumps(doc, separators=(",", ":")) + "\n")
        print(st, len(feats), (OUT / f"{st.lower()}.json").stat().st_size)


if __name__ == "__main__":
    main()
