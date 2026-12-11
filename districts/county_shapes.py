"""County shapes for the app's maps, per covered state and DC (districts states lane, D-471 (districts states lane)).

What:   Reads the Census cartographic boundary file of counties at 1:500,000 (2024) already on disk
        (data/raw/hero_cb_500k/cb_2024_us_county_500k.zip, fetched through the source guard by pipeline/hero_sources.py;
        no new download) and writes outputs/app-districts/<abbr>/counties.json: a GeoJSON FeatureCollection, one
        feature per county (properties: geoid, the 5-digit county code the bundles use; name, e.g. "Allegheny County"),
        in true longitude and latitude (no Alaska or Hawaii inset). Borders are simplified with the same shared-border
        method as the district shapes (districts/app_shapes.py simplify_chamber), so neighbouring counties meet with no
        gaps, at the smallest tolerance whose file fits the budget (150 KB) with every county kept. Coordinates are
        rounded to 4 decimals (about 10 m). Display only. Writes meta_counties.json (tolerance, size, source SHA-256).
Why:    Paul: "also all states need counties/house/senate districts not just the states we have". The district shapes
        and these county shapes sit side by side in one folder per state for the core lane's map builder.
Usage:  uv run python -m districts.county_shapes --all | --state NJ [--budget 150000] | --fetch-2020 (Connecticut, once)
Source: U.S. Census Bureau cartographic boundary files, 2024, counties 1:500,000 (public domain, 17 U.S.C. 105).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

from districts.app_shapes import SEALED, masked_states, simplify_chamber

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "raw" / "hero_cb_500k" / "cb_2024_us_county_500k.zip"
# Connecticut: the runs and the D-081 crosswalk use its 8 former counties (09001 to 09015, 2020 blocks); the 2024 file
# has its 9 planning regions. Its shapes come from the 2020 cartographic boundary file instead (D-472 (districts states
# lane)), fetched once through pipeline/http.py (terms and robots guard) into this worktree's data folder.
CB2020_URL = "https://www2.census.gov/geo/tiger/GENZ2020/shp/cb_2020_us_county_500k.zip"
SRC_2020 = ROOT / "data" / "districts_cb2020" / "cb_2020_us_county_500k.zip"
FORMER_COUNTY_STATES = {"09"}
TOLERANCES = (0.0005, 0.001, 0.002, 0.004, 0.006, 0.01, 0.015, 0.02)
BUDGET_BYTES = 150_000

Pt = tuple[float, float]


def _signed_area(r: list[Pt]) -> float:
    return sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1)) / 2


def read_counties(src: Path = SRC) -> tuple[dict[str, list[tuple[str, str, list[list[list[Pt]]]]]], str]:
    """state FIPS -> [(county geoid, name, polygons of rings)], and the zip's SHA-256. Shapefile outer rings are
    clockwise (negative signed area); counter-clockwise rings are holes of the outer ring before them."""
    import shapefile  # pyshp (MIT)
    raw = src.read_bytes()
    z = zipfile.ZipFile(io.BytesIO(raw))
    stem = src.name[:-4]
    r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), dbf=io.BytesIO(z.read(stem + ".dbf")))
    fields = [f[0] for f in r.fields[1:]]
    out: dict[str, list] = {}
    for sr in r.iterShapeRecords():
        rec = dict(zip(fields, sr.record))
        pts, idx = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
        polys: list[list[list[Pt]]] = []
        for i in range(len(idx) - 1):
            ring = [(float(x), float(y)) for x, y in pts[idx[i]:idx[i + 1]]]
            if len(ring) < 4:
                continue
            if _signed_area(ring) > 0 and polys:
                polys[-1].append(ring)
            else:
                polys.append([ring])
        out.setdefault(rec["STATEFP"], []).append((rec["GEOID"], rec["NAMELSAD"], polys))
    return out, hashlib.sha256(raw).hexdigest()


def fetch_2020() -> dict:
    from pipeline import bandwidth, http
    with bandwidth.source("districts_cb2020_counties"):
        return http.download(CB2020_URL, SRC_2020)


def build(fips: str, abbr: str, counties: list, out_dir: Path, sha: str, budget: int = BUDGET_BYTES) -> dict:
    if abbr in SEALED or fips in SEALED or abbr in masked_states() or fips in masked_states():
        raise SystemExit(f"{abbr}: sealed or no-inspection state: refused")
    names = {g: n for g, n, _ in counties}
    geoms = [(g, p) for g, _, p in sorted(counties)]
    body, used = None, None
    for tol in TOLERANCES:
        simple = simplify_chamber(geoms, tol)
        if any(not simple[g] for g, _ in geoms):
            break  # a county collapsed: keep the last good tolerance
        fc = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"geoid": g, "name": names[g]},
             "geometry": {"type": "MultiPolygon", "coordinates": [[[list(p) for p in ring] for ring in poly] for poly in simple[g]]}}
            for g, _ in geoms]}
        body, used = json.dumps(fc, separators=(",", ":")) + "\n", tol
        if len(body.encode()) <= budget:
            break
    if body is None:
        raise SystemExit(f"{abbr}: a county collapsed at the finest tolerance")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "counties.json").write_text(body)
    meta = {"state": abbr, "counties": len(geoms), "tolerance_degrees": used, "decimals": 4,
            "counties_bytes": len(body.encode()), "budget_bytes": budget, "over_budget": len(body.encode()) > budget,
            "source": ("Census cartographic boundary file 2020, counties 1:500,000 (cb_2020_us_county_500k.zip): Connecticut's former counties, as the runs use"
                       if fips in FORMER_COUNTY_STATES else "Census cartographic boundary file 2024, counties 1:500,000 (cb_2024_us_county_500k.zip)"),
            "source_sha256": sha}
    (out_dir / "meta_counties.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


def main() -> int:
    from districts.district_index import load
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--state")
    g.add_argument("--all", action="store_true", help="every state and DC in districts/district_index.json (Montana sealed)")
    g.add_argument("--fetch-2020", action="store_true", help="download the 2020 county file (Connecticut's former counties)")
    ap.add_argument("--budget", type=int, default=BUDGET_BYTES)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "outputs" / "app-districts")
    a = ap.parse_args()
    if a.fetch_2020:
        info = fetch_2020()
        print(f"{info['bytes']:,} bytes, sha256 {info['sha256']}")
        return 0
    idx = load()["states"]
    states = sorted(idx) if a.all else [a.state.upper()]
    by_state, sha = read_counties()
    old = read_counties(SRC_2020) if SRC_2020.exists() and any(idx[st]["fips"] in FORMER_COUNTY_STATES for st in states) else None
    for st in states:
        fips = idx[st]["fips"]
        if fips in FORMER_COUNTY_STATES:
            if old is None or not SRC_2020.exists():
                raise SystemExit(f"{st}: run --fetch-2020 first (former counties)")
            m = build(fips, st, old[0][fips], a.out_dir / st.lower(), old[1], a.budget)
        else:
            m = build(fips, st, by_state[fips], a.out_dir / st.lower(), sha, a.budget)
        print(f"{st} {m['counties']:>3} counties tol {m['tolerance_degrees']} {m['counties_bytes']:>7} bytes{' OVER BUDGET' if m['over_budget'] else ''}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
