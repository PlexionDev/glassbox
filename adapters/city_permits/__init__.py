"""City building-permit portals: a second, permit-level truth source (W2, D-107).

What:   One adapter per city whose official open-data portal carries an open licence (public domain, PDDL, CC0-style
        waiver, CC-BY or ODC-BY). Each module exposes CITY (identity, source id in pipeline/sources.yaml), `fetch(raw_dir,
        y0, y1)` (download the issue years asked for, through the polite downloader, into a git-ignored folder) and
        `clean(raw_dir, y0, y1) -> canonical table`. Every adapter keeps only non-personal fields: no names, addresses,
        parcel numbers, coordinates or free-text descriptions leave `clean` (descriptions are read only to set flags).
Why:    Census BPS counts miss conversions, junior ADUs and units created inside existing buildings, and do not
        separate ADUs (docs/WEAKNESSES.md W2). City permit records see them.
Use:    never call an adapter directly for outcome years: `pipeline.city_permits.load` applies the sealing, D-082 and
        outcome-gate guards first.
Output: the canonical table, one row per permit (or per month for a summary-only source):
        city, state, place_fips, issue_date, year, permit_type (the source's own label), work_class (new_building /
        conversion / addition / alteration / other), structure (1 / 2 / 3-4 / 5+ / adu / unknown), adu_type (detached /
        attached / jadu / conversion / unspecified / none), units_added (net new homes on the permit, never negative),
        permits (1 per permit row; the count for a summary row), status (issued / finaled / other), granularity
        (permit / monthly_summary).
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.parse
from pathlib import Path

import polars as pl

SCHEMA = {
    "city": pl.Utf8, "state": pl.Utf8, "place_fips": pl.Utf8, "issue_date": pl.Date, "year": pl.Int32,
    "permit_type": pl.Utf8, "work_class": pl.Utf8, "structure": pl.Utf8, "adu_type": pl.Utf8,
    "units_added": pl.Int64, "permits": pl.Int64, "status": pl.Utf8, "granularity": pl.Utf8,
}
WORK_CLASSES = ("new_building", "conversion", "addition", "alteration", "other")
STRUCTURES = ("1", "2", "3-4", "5+", "adu", "unknown")
ADU_TYPES = ("detached", "attached", "jadu", "conversion", "unspecified", "none")
STATUSES = ("issued", "finaled", "other")


def canonical(rows: list[dict], city: dict) -> pl.DataFrame:
    """Rows (dicts with the canonical fields except the city identity) → the canonical table, checked."""
    out = []
    for r in rows:
        d = r["issue_date"]
        d = d if isinstance(d, dt.date) else dt.date.fromisoformat(str(d)[:10])
        rec = {"city": city["id"], "state": city["state"], "place_fips": city["place_fips"], "issue_date": d, "year": d.year,
               "permit_type": str(r.get("permit_type") or ""), "work_class": r["work_class"], "structure": r["structure"],
               "adu_type": r["adu_type"], "units_added": max(0, int(r.get("units_added") or 0)), "permits": int(r.get("permits", 1)),
               "status": r["status"], "granularity": r.get("granularity", "permit")}
        for k, allowed in (("work_class", WORK_CLASSES), ("structure", STRUCTURES), ("adu_type", ADU_TYPES), ("status", STATUSES)):
            if rec[k] not in allowed:
                raise ValueError(f"{city['id']}: {k}={rec[k]!r} not in {allowed}")
        out.append(rec)
    return pl.DataFrame(out, schema=SCHEMA).sort("issue_date", "permit_type")


def year_bounds(y0: int, y1: int) -> tuple[str, str]:
    return f"{y0}-01-01T00:00:00", f"{y1}-12-31T23:59:59"


def socrata_url(domain: str, dataset: str, params: dict) -> str:
    return f"https://{domain}/resource/{dataset}.json?" + urllib.parse.urlencode(params)


def socrata_pages(domain: str, dataset: str, select: str, where: str, order: str, raw_dir: Path, stem: str,
                  page: int = 50000) -> list[Path]:
    """Download every page of a SoQL query (only the columns in `select`) to raw_dir/stem_<n>.json."""
    from pipeline.http import download
    _clear(raw_dir, stem)
    paths, offset = [], 0
    while True:
        p = raw_dir / f"{stem}_{offset // page:03d}.json"
        download(socrata_url(domain, dataset, {"$select": select, "$where": where, "$order": order, "$limit": page, "$offset": offset}), p)
        paths.append(p)
        if len(json.loads(p.read_text())) < page:
            return paths
        offset += page


def arcgis_pages(layer_url: str, where: str, out_fields: list[str], raw_dir: Path, stem: str, page: int = 2000,
                 order: str = "OBJECTID") -> list[Path]:
    """Download every page of an ArcGIS feature-layer query (attributes only, no geometry) to raw_dir/stem_<n>.json."""
    from pipeline.http import download
    _clear(raw_dir, stem)
    paths, offset, n = [], 0, 0
    while True:
        p = raw_dir / f"{stem}_{n:03d}.json"
        n += 1
        q = {"where": where, "outFields": ",".join(out_fields), "returnGeometry": "false", "orderByFields": order,
             "resultOffset": offset, "resultRecordCount": page, "f": "json"}
        download(f"{layer_url}/query?" + urllib.parse.urlencode(q), p)
        d = json.loads(p.read_text())
        if "error" in d:
            raise RuntimeError(f"{layer_url}: {d['error']}")
        paths.append(p)
        got = len(d.get("features", []))
        if got == 0 or (not d.get("exceededTransferLimit") and got < page):
            return paths
        offset += got  # the layer may cap a page below `page` (maxRecordCount): advance by what came back


def _clear(raw_dir: Path, stem: str) -> None:
    """Drop earlier pages of the same query, so a shorter refetch never leaves stale pages to be read twice."""
    for old in raw_dir.glob(f"{stem}_*.json"):
        old.unlink()


def read_json_pages(paths: list[Path]) -> list:
    out: list = []
    for p in paths:
        d = json.loads(p.read_text())
        out.extend(d if isinstance(d, list) else [f["attributes"] for f in d.get("features", [])])
    return out


def polite_sleep(seconds: float) -> None:
    """Extra wait for hosts whose robots.txt asks for a crawl delay above the downloader's 1 s."""
    time.sleep(seconds)
