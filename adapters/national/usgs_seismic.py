"""USGS Seismic Design Maps (ASCE 7-16) — design ground motion at each county's population center.

What:   For every county (and Puerto Rico municipio) in the Census 2020 list of
        population-weighted centers, the short-period design spectral
        acceleration SDS, the one-second SD1, and the ASCE 7 Seismic Design
        Category, plus the Seismic Design Category the International
        Residential Code assigns to that SDS (A through E).
Why:    Seismic design category sets braced-wall, anchorage and foundation
        requirements for new homes; the hazard-cost tiers need one value per
        county.
Input:  CenPop2020_Mean_CO.txt (the query points), then one JSON response per
        county from the USGS web service, each kept as its own raw file
        (asce7_16_<geoid>.json). riskCategory=II, siteClass=D.
        About 3,220 requests, one per second: roughly an hour live.
Output: table `hazard_seismic_county`, one row per county: geoid, lat, lon,
        sds, sd1, asce_sdc, irc_sdc. Counties whose request returned no value
        are absent.
Method: irc_sdc applies the IRC residential thresholds to SDS: A at or below
        0.17, B to 0.33, C to 0.50, D0 to 0.67, D1 to 0.83, D2 to 1.25, E above.
        These are the 2018/2021 IRC thresholds (Table R301.2.2.1.1, verified 2026-10-15).
        Ground motion: ASCE 7-16 at Site Class D, the basis of the 2018/2021 IRC maps
        (Site Class D default, via IBC Section 1613). Where ASCE 7-16 requires a
        site-specific study (high S1 on Site Class D) the service returns no SD1;
        sd1 is null there and irc_sdc still follows SDS.
Source: USGS Seismic Design Web Services, ASCE7-16
        (https://earthquake.usgs.gov/ws/designmaps/asce7-16.json; U.S. Government
        work, public domain, credit requested); Census 2020 mean centers of
        population (public domain).
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from urllib.parse import urlencode

import polars as pl

TABLE = "hazard_seismic_county"
CENTERS_URL = "https://www2.census.gov/geo/docs/reference/cenpop2020/county/CenPop2020_Mean_CO.txt"
CENTERS_FILE = "CenPop2020_Mean_CO.txt"
SERVICE = "https://earthquake.usgs.gov/ws/designmaps/asce7-16.json"
ROOT = Path(__file__).resolve().parents[2]
# IRC residential Seismic Design Category by SDS: (upper bound inclusive, category). Verified 2026-10-15 against
# Table R301.2.2.1.1 of the 2018 and 2021 IRC (ICC public read-only copies); identical in both editions.
IRC_SDC = [(0.17, "A"), (0.33, "B"), (0.50, "C"), (0.67, "D0"), (0.83, "D1"), (1.25, "D2")]


def irc_sdc(sds: float) -> str:
    return next((cat for top, cat in IRC_SDC if sds <= top), "E")


def parse_centers(text: str) -> list[dict]:
    """One dict per county: geoid, lat, lon. Header and BOM tolerated."""
    rows = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    return [{"geoid": f"{r['STATEFP']}{r['COUNTYFP']}", "lat": float(r["LATITUDE"]), "lon": float(r["LONGITUDE"])}
            for r in rows]


def _centers_text(source: dict) -> str:
    """The query points: the full national file, cached outside data/raw (offline fixture runs overwrite
    data/raw with a trimmed copy). Offline (`make data`, tests), the committed sample stands in and nothing is
    fetched: `make data` once downloaded this file when the cache was empty (replication review, finding 4)."""
    from pipeline import http

    sample = ROOT / "data/sample" / source["id"] / CENTERS_FILE
    if http.offline():
        return sample.read_text(encoding="utf-8")
    cache = ROOT / "data/cache" / source["id"] / CENTERS_FILE
    if not cache.exists():
        from pipeline.http import download  # the same polite downloader the pipeline uses

        try:
            download(CENTERS_URL, cache)
        except Exception:  # no network (tests, offline fixture runs): fixture counties only
            return sample.read_text(encoding="utf-8")
    return cache.read_text(encoding="utf-8")


def _name(geoid: str) -> str:
    return f"asce7_16_{geoid}.json"


def files(source: dict) -> list[tuple[str, str]]:
    out = [(CENTERS_URL, CENTERS_FILE)]
    for c in parse_centers(_centers_text(source)):
        q = urlencode({"latitude": f"{c['lat']:.6f}", "longitude": f"{c['lon']:.6f}", "riskCategory": "II",
                       "siteClass": "D", "title": "glassbox"})
        out.append((f"{SERVICE}?{q}", _name(c["geoid"])))
    return out


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    rows = []
    for c in parse_centers((raw_dir / CENTERS_FILE).read_text(encoding="utf-8")):
        path = raw_dir / _name(c["geoid"])
        if not path.exists():
            continue
        body = json.loads(path.read_text())
        data = (body.get("response") or {}).get("data") or {}
        if (body.get("request") or {}).get("status") != "success" or data.get("sds") is None:
            continue
        sds = float(data["sds"])
        rows.append({**c, "sds": sds, "sd1": None if data.get("sd1") is None else float(data["sd1"]), "asce_sdc": data["sdc"], "irc_sdc": irc_sdc(sds)})
    schema = {"geoid": pl.Utf8, "lat": pl.Float64, "lon": pl.Float64, "sds": pl.Float64, "sd1": pl.Float64,
              "asce_sdc": pl.Utf8, "irc_sdc": pl.Utf8}
    return pl.DataFrame(rows, schema=schema).sort("geoid")
