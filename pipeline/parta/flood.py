"""Part A step 4 flood overlay: FEMA NFHL Special Flood Hazard Area polygons for Pennsylvania (E-185; D-319).

What:   For each PA county, the SFHA polygons (layer 28, SFHA_TF = 'T') that intersect the county's block envelope,
        paged through the NFHL map service with generalized geometry (maxAllowableOffset about 10 m), through
        pipeline.http (guard, robots, bandwidth, release archive). Polygons are kept local and never committed.
Output: data/raw/parta_nfhl_sfha/<county>.json (git-ignored): {"county", "features": [{"zone", "rings"}], "pages"}.
Usage:  uv run --frozen python -m pipeline.parta.flood [--county 42001]
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from urllib.parse import urlencode

from pipeline import bandwidth
from pipeline.http import fetch_bytes

ROOT = Path(__file__).resolve().parents[2]
BLOCKS = ROOT / "outputs/parta/blocks_pa.csv"
OUT = ROOT / "data/raw/parta_nfhl_sfha"
LAYER = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query"
PAGE = 1000


def envelopes() -> dict[str, list[float]]:
    env: dict[str, list[float]] = {}
    with BLOCKS.open() as f:
        for r in csv.DictReader(f):
            x, y = float(r["lon"]), float(r["lat"])
            e = env.setdefault(r["county"], [x, y, x, y])
            e[0], e[1], e[2], e[3] = min(e[0], x), min(e[1], y), max(e[2], x), max(e[3], y)
    return {k: [v[0] - 0.01, v[1] - 0.01, v[2] + 0.01, v[3] + 0.01] for k, v in env.items()}


def fetch_county(county: str, env: list[float]) -> dict:
    feats, offset, pages = [], 0, 0
    while True:
        q = {"where": "SFHA_TF='T'", "geometry": ",".join(f"{v:.5f}" for v in env), "geometryType": "esriGeometryEnvelope",
             "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": "FLD_ZONE", "returnGeometry": "true",
             "outSR": 4326, "maxAllowableOffset": 0.0001, "geometryPrecision": 5, "orderByFields": "OBJECTID",
             "resultOffset": offset, "resultRecordCount": PAGE, "f": "json"}
        with bandwidth.source("parta_nfhl_sfha"):
            d = json.loads(fetch_bytes(f"{LAYER}?{urlencode(q)}", timeout=600))
        if "error" in d:
            raise RuntimeError(f"{county}: NFHL error {d['error']}")
        got = d.get("features", [])
        feats += [{"zone": g["attributes"].get("FLD_ZONE"), "rings": g["geometry"]["rings"]} for g in got if g.get("geometry")]
        pages += 1
        if not d.get("exceededTransferLimit") and len(got) < PAGE:
            break
        offset += len(got)
    return {"county": county, "envelope": env, "pages": pages, "features": feats}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", default=None)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    bad = 0
    for county, env in sorted(envelopes().items()):
        if a.county and county != a.county:
            continue
        dest = OUT / f"{county}.json"
        if dest.exists():
            continue
        try:
            rec = fetch_county(county, env)
            dest.write_text(json.dumps(rec))
            print(f"{county}: {len(rec['features'])} SFHA polygons, {rec['pages']} pages", flush=True)
        except Exception as e:  # recorded and skipped; no workaround
            bad += 1
            print(f"{county}: NOT FETCHED: {e}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
