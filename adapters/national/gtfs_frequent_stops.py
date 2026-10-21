"""Frequent bus and BRT stops from public GTFS feeds with an open licence (D-239; Paul 2026-10-20).

What:   Reads the Mobility Database catalogue (MobilityData's catalogue repository, CC0), keeps the US GTFS schedule
        feeds that are not deprecated or inactive, need no key, have a direct download URL and whose catalogue entry
        records an open licence (OPEN_LICENCE below), downloads each from the provider's own URL (each host's
        robots.txt is checked by pipeline.source_access; the host is registered with the feed's licence as its terms
        basis), and finds the stops a bus route serves every 15 minutes or better in both weekday peaks.
Rule:   "Major stop" (D-239, approved by Paul 2026-10-20): a rail station (rail_stops, D-053), or a stop served by a
        bus route (GTFS route_type 3 or 700-799; bus rapid transit runs as bus in GTFS) with a headway of 15 minutes or
        less in the morning (07:00-09:00) and the afternoon (16:00-18:00) peak, in one direction, on the feed's busiest
        weekday (Tuesday to Thursday) in its calendar: at least 8 departures of that route and direction at the stop in
        each two-hour peak. Standard: the service interval of California Public Resources Code 21155(b) ("high-quality
        transit corridor": fixed-route bus service with service intervals no longer than 15 minutes during peak commute
        hours); D-053 uses PRC 21064.3 for stations.
Output: table `frequent_bus_stops`: feed id, provider, licence, stop id and name, lat, lon, the stop's best route's
        departures in each peak, the service date; one row per feed per ~50 m. Skipped feeds (no open licence, key
        required, download refused or failed, unreadable) are listed in `skipped_feeds.json` beside the raw files.
Limits: Most US agencies record no licence in the catalogue, or a developer agreement that needs acceptance; those
        feeds are skipped, so frequent bus stops are understated where they run. Trips after midnight that belong to the
        previous service day are not counted (no peak is affected); the last stop of a trip (arrival only) is not a
        departure; frequency-based trips (frequencies.txt) are expanded; a trip passing a stop twice in a peak counts once.
        Feed files are recorded in selected_feeds.json (URL, bytes, SHA-256) beside the raw files, not in provenance.json.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

import polars as pl

TABLE = "frequent_bus_stops"
# Fixtures: one synthetic feed (no agency data) whose frequent stop sits at 0 N 0 E, far from every tract, so the
# offline table has a row and offline TOD results stay rail only.
FIXTURE_FILES = ["selected_feeds.json", "gtfs_0.zip"]


def files(source: dict) -> list[tuple[str, str]]:
    """The interface every adapter has; the live file list comes from requests() (it reads the catalogue first)."""
    return [(source["url"], CATALOGUE)]
CATALOGUE = "mdb_catalogs.zip"
# Open licences only (standard public licences that allow reuse without signing an agreement).
# Share-alike licences (CC BY-SA, ODbL) are left out so the processed table can be bundled under the project's terms.
OPEN_LICENCE = re.compile(r"^https?://(www\.)?(creativecommons\.org/(licenses/by/|publicdomain/(zero|mark)/)|"
                          r"opendatacommons\.org/licenses/(by|pddl)(/|$)|opendefinition\.org/licenses/(odc-by|odc-pddl|cc-by|cc-zero)(/|$))", re.I)
PEAKS = ((7 * 3600, 9 * 3600), (16 * 3600, 18 * 3600))
MIN_DEPARTURES = 8  # 2 hours / 15 minutes
BUS = lambda t: t == 3 or 700 <= t <= 799  # noqa: E731


def _catalogue_feeds(raw_dir: Path) -> list[dict]:
    z = zipfile.ZipFile(raw_dir / CATALOGUE)
    out = []
    for n in sorted(z.namelist()):
        if "/catalogs/sources/gtfs/schedule/" in n and n.endswith(".json"):
            d = json.loads(z.read(n))
            if d.get("location", {}).get("country_code") == "US":
                out.append(d)
    return out


def select(feeds: list[dict]) -> tuple[list[dict], list[dict]]:
    keep, skip = [], []
    for d in feeds:
        u = d.get("urls") or {}
        why = ("status " + d["status"] if d.get("status") in ("deprecated", "inactive") else
               "key or login required" if u.get("authentication_type") not in (0, None) else
               "no direct download URL" if not u.get("direct_download") else
               "no open licence recorded in the catalogue" if not OPEN_LICENCE.search(u.get("license") or "") else None)
        (skip if why else keep).append({"mdb_id": d["mdb_source_id"], "provider": d.get("provider"), "state": d.get("location", {}).get("subdivision_name"),
                                        "url": u.get("direct_download"), "licence": u.get("license"), **({"skipped": why} if why else {})})
    return keep, skip


def requests(source: dict, raw_dir: Path | None = None) -> list[tuple[str, str, None]]:
    """Fetch the catalogue, then each selected feed from its own URL, one at a time: a feed whose host refuses (robots,
    no terms basis after a redirect) or whose download fails is skipped and listed, never stopping the others. The
    runner then re-checks the catalogue only (a conditional request)."""
    if raw_dir is None:  # planning without a raw folder (offline checks): the catalogue only, no network
        return [(u, n, None) for u, n in files(source)]
    from pipeline import source_access
    from pipeline.http import download
    raw_dir.mkdir(parents=True, exist_ok=True)
    download(source["url"], raw_dir / CATALOGUE)
    keep, skip = select(_catalogue_feeds(raw_dir))
    cap = int(source.get("fetch", {}).get("max_feeds", 400))
    skip += [{**f, "skipped": f"over fetch.max_feeds ({cap})"} for f in keep[cap:]]
    keep = keep[:cap]
    fetched = []
    for f in keep:
        source_access.register_gated([urlparse(f["url"]).hostname], f"sources.yaml:{source['id']} feed mdb-{f['mdb_id']} licence {f['licence']} (Mobility Database catalogue urls.license)")
        try:
            rec = download(f["url"], raw_dir / f"gtfs_{f['mdb_id']}.zip")
            fetched.append({**f, "bytes": rec.get("bytes"), "sha256": rec.get("sha256")})
        except Exception as exc:  # noqa: BLE001 — any refusal or failure skips this feed only
            skip.append({**f, "skipped": f"download refused or failed: {str(exc)[:200]}"})
    (raw_dir / "selected_feeds.json").write_text(json.dumps(fetched, indent=1) + "\n")
    (raw_dir / "skipped_feeds.json").write_text(json.dumps(skip, indent=1) + "\n")
    return [(source["url"], CATALOGUE, None)]


def _rows(z: zipfile.ZipFile, name: str):
    match = [n for n in z.namelist() if n.split("/")[-1] == name]
    if not match:
        return iter(())
    return csv.DictReader(io.TextIOWrapper(z.open(match[0]), encoding="utf-8-sig", newline=""))


def _secs(t: str) -> int | None:
    try:
        h, m, s = t.strip().split(":")
        return int(h) * 3600 + int(m) * 60 + int(s)
    except (ValueError, AttributeError):
        return None


def _service_by_date(z: zipfile.ZipFile) -> dict[date, set[str]]:
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    on: dict[date, set[str]] = defaultdict(set)
    for r in _rows(z, "calendar.txt"):
        try:
            d0, d1 = date.fromisoformat(f"{r['start_date'][:4]}-{r['start_date'][4:6]}-{r['start_date'][6:8]}"), \
                date.fromisoformat(f"{r['end_date'][:4]}-{r['end_date'][4:6]}-{r['end_date'][6:8]}")
        except (KeyError, ValueError):
            continue
        d1 = min(d1, d0 + timedelta(days=400))
        d = d0
        while d <= d1:
            if r.get(days[d.weekday()], "0").strip() == "1":
                on[d].add(r["service_id"])
            d += timedelta(days=1)
    for r in _rows(z, "calendar_dates.txt"):
        try:
            d = date.fromisoformat(f"{r['date'][:4]}-{r['date'][4:6]}-{r['date'][6:8]}")
        except (KeyError, ValueError):
            continue
        (on[d].add if r.get("exception_type", "").strip() == "1" else on[d].discard)(r["service_id"])
    return on


def frequent_stops(path: Path) -> tuple[list[dict], str | None]:
    """Frequent stops of one feed and its service date, or ([], reason)."""
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        return [], "not a zip file"
    route_type = {}
    for r in _rows(z, "routes.txt"):
        try:
            route_type[r["route_id"]] = int(r.get("route_type") or -1)
        except ValueError:
            continue
    trips_of_service: dict[str, list[str]] = defaultdict(list)
    trip_key = {}
    for r in _rows(z, "trips.txt"):
        if BUS(route_type.get(r.get("route_id"), -1)):
            trips_of_service[r["service_id"]].append(r["trip_id"])
            trip_key[r["trip_id"]] = (r["route_id"], (r.get("direction_id") or "0").strip() or "0")
    if not trip_key:
        return [], "no bus trips"
    on = _service_by_date(z)
    weekdays = [(sum(len(trips_of_service.get(s, ())) for s in sv), d) for d, sv in on.items() if d.weekday() in (1, 2, 3)]
    if not weekdays:
        return [], "no Tuesday-Thursday service in the calendar"
    n, day = max(weekdays)
    if n == 0:
        return [], "no bus trips on any weekday"
    active = {t for s in on[day] for t in trips_of_service.get(s, ())}
    # frequencies.txt (frequency-based trips): each trip's stop times are a template, repeated every headway_secs
    # from start_time to end_time (offsets from the trip's first departure).
    freq: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    for r in _rows(z, "frequencies.txt"):
        a, b = _secs(r.get("start_time") or ""), _secs(r.get("end_time") or "")
        try:
            h = int(r.get("headway_secs") or 0)
        except ValueError:
            h = 0
        if r.get("trip_id") in active and a is not None and b is not None and h > 0:
            freq[r["trip_id"]].append((a, b, h))
    # One pass over stop_times: per active trip, (sequence, stop, time); the last stop of a trip (arrival only) is dropped.
    per_trip: dict[str, list[tuple[int, str, int]]] = defaultdict(list)
    for r in _rows(z, "stop_times.txt"):
        t = r.get("trip_id")
        if t not in active:
            continue
        sec = _secs(r.get("departure_time") or r.get("arrival_time") or "")
        try:
            seq = int(r.get("stop_sequence") or "")
        except ValueError:
            seq = sec if sec is not None else 0  # no sequence: order the trip's stops by time
        if sec is not None:
            per_trip[t].append((seq, r["stop_id"], sec))
    # Distinct departures per (stop, route, direction) and peak: a loop trip passing a stop twice in a peak counts once.
    seen: dict[tuple, list[set]] = defaultdict(lambda: [set(), set()])
    for t, rows in per_trip.items():
        rows.sort()
        rows = rows[:-1] if len(rows) > 1 else rows
        if not rows:
            continue
        starts = [rows[0][2]] if t not in freq else [x for a, b, h in freq[t] for x in range(a, b, h)]
        for st0 in starts:
            shift = st0 - rows[0][2]
            for _seq, stop, sec in rows:
                for k, (a, b) in enumerate(PEAKS):
                    if a <= sec + shift < b:
                        seen[(stop,) + trip_key[t]][k].add((t, st0))
    counts = {key: [len(v[0]), len(v[1])] for key, v in seen.items()}
    best: dict[str, tuple[int, int]] = {}
    for (stop, _route, _dir), (am, pm) in counts.items():
        if am >= MIN_DEPARTURES and pm >= MIN_DEPARTURES:
            cur = best.get(stop)
            if cur is None or min(am, pm) > min(cur):
                best[stop] = (am, pm)
    if not best:
        return [], None
    out = []
    for r in _rows(z, "stops.txt"):
        if r.get("stop_id") in best:
            try:
                lat, lon = float(r["stop_lat"]), float(r["stop_lon"])
            except (KeyError, ValueError):
                continue
            am, pm = best[r["stop_id"]]
            out.append({"stop_id": r["stop_id"], "stop_name": r.get("stop_name") or "", "lat": lat, "lon": lon,
                        "am_departures": am, "pm_departures": pm, "service_date": day.isoformat()})
    return out, None


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    selected = json.loads((raw_dir / "selected_feeds.json").read_text()) if (raw_dir / "selected_feeds.json").exists() else []
    rows, notes = [], []
    for f in selected:
        p = raw_dir / f"gtfs_{f['mdb_id']}.zip"
        if not p.exists():
            notes.append({**f, "skipped": "download missing"})
            continue
        stops, why = frequent_stops(p)
        if why:
            notes.append({**f, "skipped": why})
        for s in stops:
            rows.append({"mdb_id": f["mdb_id"], "provider": f["provider"], "licence": f["licence"], **s})
    (raw_dir / "feed_results.json").write_text(json.dumps({"feeds": len(selected), "with_frequent_stops": len({r["mdb_id"] for r in rows}),
                                                          "not_used": notes}, indent=1) + "\n")
    schema = {"mdb_id": pl.Int64, "provider": pl.Utf8, "licence": pl.Utf8, "stop_id": pl.Utf8, "stop_name": pl.Utf8, "lat": pl.Float64,
              "lon": pl.Float64, "am_departures": pl.Int64, "pm_departures": pl.Int64, "service_date": pl.Utf8}
    df = pl.DataFrame(rows, schema=schema)
    if df.height == 0:
        return df
    return (df.with_columns(cell=(pl.col("lat") * 2000).round(0).cast(pl.Int64).cast(pl.Utf8) + "," + (pl.col("lon") * 2000).round(0).cast(pl.Int64).cast(pl.Utf8))
            .unique(["mdb_id", "cell"], keep="first", maintain_order=True).drop("cell").sort("mdb_id", "stop_id"))
