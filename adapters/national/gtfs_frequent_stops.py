"""Frequent bus and BRT stops from the GTFS feeds NTD reporters submit to FTA (D-239, D-241; Paul 2026-10-20).

What:   Reads FTA's National Transit Database GTFS weblinks (data.transportation.gov dataset 2u7n-ub22, "General Transit
        Feed Specification Weblinks", licence Public Domain U.S. Government), keeps the bus modes (MB bus, RB bus rapid
        transit, CB commuter bus, TB trolleybus) with a weblink, downloads each distinct feed from the link FTA publishes
        (each host's robots.txt is checked by pipeline.source_access; the host is registered with the FTA basis below),
        and finds the stops a bus route serves every 15 minutes or better in both weekday peaks.
Basis:  Paul (2026-10-20): "use the FTA statement that GTFS data submitted to the NTD enters the public domain as the
        licence basis, only for feeds obtained from FTA/NTD's own distribution, with terms and robots checked and the
        basis recorded." FTA's dataset description (checked 2026-10-20): "As of Report Year (RY) 2023, FTA requires that
        reporters with fixed route modes create and maintain a public domain general transit feed specification (GTFS)
        dataset that reflects their fixed route service"; "FTA collects and publishes these links". Scope rule: only
        feeds at the weblinks FTA publishes in that dataset (FTA does not host the files; the links are its
        distribution); no other catalogue, mirror or agency portal; links that need a key are skipped.
        Provider terms (Paul 2026-10-21, D-241: "skip any feed that requires a login, API key, or click-through licence,
        and record the basis per feed"; disclosed bug fix D-272): the Mobility Database catalogue check alone kept feeds
        whose catalogue entry said nothing, so each provider's own terms are now read before its feed is fetched
        (adapters/national/gtfs_provider_terms.py). Paul's rule (2026-10-22, D-278): skip when the provider's terms
        require a login, API key, click-through or developer/licence agreement, or bar redistribution or derived use;
        otherwise keep on the provider's open statement or on the FTA public-domain basis (no terms found, or terms
        without such a bar), only for a provider on FTA's list of NTD reporters; the basis is recorded per feed.
Rule:   "Major stop" (D-239, approved by Paul 2026-10-20): a rail station (rail_stops, D-053), or a stop served by a
        bus route (GTFS route_type 3 or 700-799; bus rapid transit runs as bus in GTFS) with a headway of 15 minutes or
        less in the morning (07:00-09:00) and the afternoon (16:00-18:00) peak, in one direction, on the feed's busiest
        weekday (Tuesday to Thursday) in its calendar: at least 8 departures of that route and direction at the stop in
        each two-hour peak. Standard: the service interval of California Public Resources Code 21155(b) ("high-quality
        transit corridor": fixed-route bus service with service intervals no longer than 15 minutes during peak commute
        hours); D-053 uses PRC 21064.3 for stations.
Output: table `frequent_bus_stops`: feed id, agency, NTD id, state, stop id and name, lat, lon, the stop's best
        route's departures in each peak, the service date; one row per feed per ~50 m. Skipped feeds (key required,
        download refused or failed, unreadable) are listed in `skipped_feeds.json` beside the raw files.
Limits: Links FTA lists can be stale or refused (robots, redirects to hosts with unreadable robots); those feeds are
        skipped and listed, so frequent bus stops are understated there. Trips after midnight that belong to the
        previous service day are not counted (no peak is affected); the last stop of a trip (arrival only) is not a
        departure; frequency-based trips (frequencies.txt) are expanded; a trip passing a stop twice in a peak counts once.
        Feed files are recorded in selected_feeds.json (URL, bytes, SHA-256) beside the raw files, not in provenance.json.
        A transient download failure (5xx, 429, timeout, connection, robots unavailable) of a feed the terms keep uses
        the newest archived copy (release archive), recorded per feed as "archived copy, fetched <date>, sha256"; a
        refusal stays skipped (D-272).
Lever:  tod_frequency (D-373 register levers/f4/levers_f4.yaml; built under D-378). The peak headway that makes a bus
        stop count is a setting: 10, 15 (official, PRC 21155(b)), 20 or 30 minutes, i.e. at least ceil(120 / h)
        departures of one route and direction in each two-hour peak. rebuild() remakes the table at a headway from the
        feeds already cached in the release archive (the files the official table was built from, chosen by the
        committed feed record validation/gtfs_feed_basis.json and the fetch time pinned in
        validation/freeze3/freeze_manifest.json; no network). At 15 minutes it reproduces the pinned table byte for
        byte. "Rail only" is not a table: it is the separate labelled run setting RAIL_ONLY (no bus stops), never the
        D-247 fallback --allow-rail-only-tod.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import tempfile
import zipfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

import polars as pl

TABLE = "frequent_bus_stops"
WEBLINKS = "ntd_gtfs_weblinks.json"
BUS_MODES = {"MB", "RB", "CB", "TB"}
PEAKS = ((7 * 3600, 9 * 3600), (16 * 3600, 18 * 3600))
MIN_DEPARTURES = 8  # 2 hours / 15 minutes
# Lever tod_frequency (D-373, D-378): register input f4_headway_threshold, borrowed from PRC 21155(b), central 15,
# range 10 to 30; the settings are the register's ("rail only", 10, 15, 20, 30).
OFFICIAL_HEADWAY = 15
HEADWAYS = (10, 15, 20, 30)
RAIL_ONLY = "rail"
PENNSYLVANIA_NOTE = ("SEPTA and Pittsburgh Regional Transit bus feeds are excluded under their terms; in Pennsylvania rail only, "
                      "10 and 15 minutes give the same result, and looser settings add stops in smaller systems only.")
RAIL_ONLY_LABEL = ("TOD counts rail stations only (lever tod_frequency, setting 'rail only'): no bus stop counts. "
                   "A user setting, not the D-247 fallback for a missing bus table (--allow-rail-only-tod).")
BUS = lambda t: t == 3 or 700 <= t <= 799  # noqa: E731
KEY_IN_URL = re.compile(r"[?&][\w-]*(key|token)=|/(api[_-]?key|token)/", re.I)
BASIS = ("FTA NTD GTFS weblinks (data.transportation.gov 2u7n-ub22, Public Domain U.S. Government): FTA requires reporters "
         "to 'create and maintain a public domain general transit feed specification (GTFS) dataset' (checked 2026-10-20; D-241)")
# Fixtures: one synthetic feed (no agency data) whose frequent stop sits at 0 N 0 E, far from every tract, so the
# offline table has a row and offline TOD results stay rail only.
FIXTURE_FILES = ["selected_feeds.json", "gtfs_0.zip"]


def files(source: dict) -> list[tuple[str, str]]:
    """The interface every adapter has; the live file list comes from requests() (it reads the weblinks first)."""
    return [(source["url"], WEBLINKS)]


def feed_id(url: str) -> int:
    return int(hashlib.sha256(url.encode()).hexdigest()[:12], 16)


def select(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """One entry per distinct bus-mode weblink (agencies listed together when they share a feed)."""
    keep: dict[str, dict] = {}
    skip = []
    for r in rows:
        if r.get("mode") not in BUS_MODES:
            continue
        url = ((r.get("weblink") or {}).get("url") or "").strip()
        base = {"ntd_id": r.get("ntd_id"), "provider": r.get("agency_name"), "state": r.get("state"), "mode": r.get("mode"), "url": url or None}
        if not url:
            skip.append({**base, "skipped": "no weblink (alternate format: " + str(r.get("weblink_justification") or "none given")[:120] + ")"})
        elif KEY_IN_URL.search(url):
            skip.append({**base, "skipped": "the link carries a key or token"})
        elif url not in keep:
            keep[url] = {**base, "feed_id": feed_id(url), "licence": BASIS}
    return list(keep.values()), skip


CATALOGUE_URL = "https://codeload.github.com/MobilityData/mobility-database-catalogs/zip/refs/heads/main"
CATALOGUE = "mdb_catalogs.zip"
OPEN_LICENCE = re.compile(r"^https?://(www\.)?(creativecommons\.org/(licenses/by/|publicdomain/(zero|mark)/)|"
                          r"opendatacommons\.org/licenses/(by|pddl)(/|$)|opendefinition\.org/licenses/(odc-by|odc-pddl|cc-by|cc-zero)(/|$))", re.I)
REQUIRED = {"stops.txt", "routes.txt", "trips.txt", "stop_times.txt"}


def _norm(url: str) -> str:
    u = urlparse(url.strip())
    return f"{(u.hostname or '').lower()}{u.path.rstrip('/')}{'?' + u.query if u.query else ''}"


def provider_terms(raw_dir: Path) -> tuple[dict[str, dict], dict[str, dict]]:
    """D-241 (Paul 2026-10-21): what each provider records about access and licence, from the Mobility Database catalogue
    (CC0): by download URL, and by host where the host serves one provider only (a feed on a shared host such as S3 with
    no exact URL match gets no provider-terms check and keeps the FTA basis alone; recorded as such per feed). authentication_type 1 or 2 = an API key
    or login; a urls.license that is not an open licence = a provider licence or developer agreement."""
    import zipfile as _z
    z = _z.ZipFile(raw_dir / CATALOGUE)
    by_url: dict[str, dict] = {}
    by_host: dict[str, list[dict]] = defaultdict(list)
    for n in z.namelist():
        if "/catalogs/sources/gtfs/schedule/" not in n or not n.endswith(".json"):
            continue
        d = json.loads(z.read(n))
        if d.get("location", {}).get("country_code") != "US":
            continue
        u = d.get("urls") or {}
        rec = {"mdb_id": d.get("mdb_source_id"), "provider": d.get("provider"), "auth": u.get("authentication_type"), "licence": u.get("license")}
        if u.get("direct_download"):
            by_url[_norm(u["direct_download"])] = rec
            by_host[(urlparse(u["direct_download"]).hostname or "").lower()].append(rec)
    hosts = {h: rs[0] for h, rs in by_host.items() if len({r["provider"] for r in rs}) == 1}
    return by_url, hosts


def terms_verdict(url: str, by_url: dict, hosts: dict) -> tuple[str | None, str]:
    """(skip reason or None, terms result text)."""
    rec = by_url.get(_norm(url)) or hosts.get((urlparse(url).hostname or "").lower())
    if rec is None:
        return None, "no provider terms recorded in the Mobility Database catalogue; basis: FTA public-domain requirement"
    if rec.get("auth") in (1, 2):
        return "requires an API key or login (Mobility Database authentication_type)", f"catalogue mdb-{rec['mdb_id']}: authentication_type {rec['auth']}"
    lic = (rec.get("licence") or "").strip()
    if lic and not OPEN_LICENCE.match(lic):
        return ("provider licence or developer agreement recorded (" + lic[:120] + "): treated as a click-through licence",
                f"catalogue mdb-{rec['mdb_id']}: licence {lic[:160]}")
    return None, f"catalogue mdb-{rec['mdb_id']}: " + (f"open licence {lic}" if lic else "no licence recorded") + "; basis: FTA public-domain requirement"


def gtfs_ok(path: Path) -> str | None:
    """None if the file is a GTFS zip with the files the rule reads; else why (a login or terms page, or malformed)."""
    try:
        names = {n.split("/")[-1] for n in zipfile.ZipFile(path).namelist()}
    except zipfile.BadZipFile:
        return "not a zip file (likely a login or terms page)"
    miss = REQUIRED - names
    return f"not a valid GTFS zip (missing {', '.join(sorted(miss))})" if miss else None


def requests(source: dict, raw_dir: Path | None = None) -> list[tuple[str, str, None]]:
    """Fetch FTA's weblinks, then each selected feed from its link, one at a time: a feed whose host refuses (robots,
    no terms basis after a redirect) or whose download fails is skipped and listed, never stopping the others. The
    runner then re-checks the weblinks file only (a conditional request)."""
    if raw_dir is None:  # planning without a raw folder (offline checks): the weblinks only, no network
        return [(u, n, None) for u, n in files(source)]
    from pipeline import bandwidth, source_access
    from pipeline.http import download
    raw_dir.mkdir(parents=True, exist_ok=True)
    download(source["url"], raw_dir / WEBLINKS)
    links = json.loads((raw_dir / WEBLINKS).read_text())
    if len(links) >= 50000:
        raise ValueError("FTA weblinks reached the $limit=50000 page size: raise the limit in pipeline/sources.yaml so no link is cut")
    keep, skip = select(links)
    download(CATALOGUE_URL, raw_dir / CATALOGUE)
    by_url, hosts = provider_terms(raw_dir)
    kept = []
    for f in keep:  # D-241: login, API key and click-through licences are skipped before any feed is fetched
        why, terms = terms_verdict(f["url"], by_url, hosts)
        f["terms"] = terms
        (skip.append({**f, "skipped": why}) if why else kept.append(f))
    keep, kept = kept, []
    # D-272 (disclosed bug fix of D-241) with Paul's rule D-278: the provider's own terms are read and decide each feed
    # (gtfs_provider_terms); a provider not on FTA's list of NTD reporters (Reporter Agency Information) is skipped.
    from adapters.national import gtfs_provider_terms as PT
    from pipeline.http import fetch_bytes  # a query API whose ETag does not follow its bytes: no conditional GET
    (raw_dir / PT.AGENCY_INFO).write_bytes(fetch_bytes(PT.AGENCY_INFO_URL))
    site_of = {r["ntd_id"]: r.get("url") for r in json.loads((raw_dir / PT.AGENCY_INFO).read_text()) if r.get("ntd_id")}
    reporters, keep = [f for f in keep if f.get("ntd_id") and f["ntd_id"] in site_of], [f for f in keep if not (f.get("ntd_id") and f["ntd_id"] in site_of)]
    skip += [{**f, "skipped": "provider not on FTA's list of NTD reporters (Reporter Agency Information; D-278)"} for f in keep]
    keep = reporters
    agencies_on = defaultdict(set)
    for r in links:
        if (r.get("weblink") or {}).get("url"):
            agencies_on[urlparse(r["weblink"]["url"].strip()).hostname].add(r.get("ntd_id"))
    from pipeline import release_archive
    reader = PT.Reader(f"sources.yaml:{source['id']}: provider terms lookup (D-272), pages read under robots and the AI-agent rule",
                       PT.prior_pages(release_archive.archive_dir()))  # pages read and archived by earlier lookups: not fetched again

    label = bandwidth.current_source()  # pool threads do not inherit the source label (release archive, bandwidth report)

    def decide(f):
        with bandwidth.source(label):
            return _decide(f)

    def _decide(f):
        starts = PT.start_pages(site_of.get(f["ntd_id"]), f["url"], len(agencies_on[urlparse(f["url"]).hostname]) == 1)
        unread: list[str] = []
        v = PT.decide(PT.lookup(reader, starts, unread), unread)
        return {**v, "start_pages": starts, **({"unread_start_pages": {u: reader.errors[u] for u in starts if u in reader.errors}}
                                                if v["terms_url"] is None else {})}
    from concurrent.futures import ThreadPoolExecutor
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:  # pipeline.bandwidth caps open responses and spaces requests per host
            verdicts = list(pool.map(decide, keep))
    finally:
        reader.close()  # the lookup's terms basis ends here; feed hosts are registered below on the FTA basis
    # A bar read in an earlier run stands when this run could not read the page that carried it (an outage must not
    # turn a skip into a keep; D-279 review): the earlier reading is kept with its URL, hash and date.
    prev_path = raw_dir / "feed_basis.json"
    if not prev_path.exists():  # a fresh raw folder: the committed record of the last run
        prev_path = Path(__file__).resolve().parents[2] / "validation/gtfs_feed_basis.json"
    prev = {b["link"]: b for b in json.loads(prev_path.read_text()) if b.get("link")} if prev_path.exists() else {}
    for i, (f, v) in enumerate(zip(keep, verdicts)):
        old = (prev.get(f["url"]) or {}).get("provider_terms") or {}
        if v["result"] == "kept" and old.get("basis") == "provider terms bar" and old.get("terms_url") \
                and old["terms_url"] not in {p["url"] for p in v.get("pages_read", [])}:
            verdicts[i] = {**old, "result": "skipped", "carried": f"earlier reading stands: {old['terms_url']} not read in this run"}
    for f, v in zip(keep, verdicts):
        f["provider_terms"] = v
        (kept.append(f) if v["result"] == "kept" else skip.append({**f, "skipped": "provider terms (D-278): " + v["finding"]}))
    keep = kept
    print(f"  provider terms: {len(verdicts)} feeds decided, {reader.reused} pages reused from the release archive", flush=True)
    # D-279: a feed skipped on its provider's terms may be taken from another official channel that publishes the
    # same agency's GTFS under an explicit open licence (OFFICIAL_CHANNELS), read through the source guard.
    still = []
    for f in skip:
        ch = OFFICIAL_CHANNELS.get(f.get("ntd_id") or "")
        why = f.get("skipped") or ""
        terms_bar = why.startswith(("provider terms (D-278):", "provider licence or developer agreement recorded"))
        if f.get("ntd_id") in SEARCHED_NO_CHANNEL and terms_bar:
            still.append({**f, "official_channel": {"refused": SEARCHED_NO_CHANNEL[f["ntd_id"]]}})
            continue
        if ch is None or not terms_bar:
            still.append(f)
            continue
        got = official_copy(ch)
        if "download_url" in got:
            keep.append({**{k: v for k, v in f.items() if k != "skipped"}, "download_url": got["download_url"], "official_channel": got,
                         "licence": f"{got['licence']} ({got['channel']}; {got['dataset_page']}; D-279)"})
        else:
            still.append({**f, "official_channel": got})
    skip = still
    cap = int(source.get("fetch", {}).get("max_feeds", 2000))
    skip += [{**f, "skipped": f"over fetch.max_feeds ({cap})"} for f in keep[cap:]]
    keep = keep[:cap]
    for f in keep:
        if f.get("official_channel"):
            continue  # its host is registered on the channel's own basis (D-279)
        source_access.register_gated([urlparse(f["url"]).hostname], f"sources.yaml:{source['id']} NTD {f['ntd_id']}: {BASIS}")
    # Read each host's robots.txt once, one host at a time, before the downloads run in parallel (D-241; since D-272
    # the guard's cache holds only finished reads, so this only saves duplicate reads).
    for host in sorted({urlparse(f.get("download_url", f["url"])).scheme + "://" + urlparse(f.get("download_url", f["url"])).netloc for f in keep}):
        try:
            source_access.robots_allows(host + "/")
        except bandwidth.BandwidthStop:
            raise
        except Exception:  # noqa: BLE001 — a refusal is cached and reported per feed below
            pass

    def one(f):
        with bandwidth.source(label):
            return _one(f)

    copies = archived_copies({f.get("download_url", f["url"]) for f in keep})

    def _one(f):
        try:
            rec = download(f.get("download_url", f["url"]), raw_dir / f"gtfs_{f['feed_id']}.zip")
            return {**f, "bytes": rec.get("bytes"), "sha256": rec.get("sha256")}, None
        except bandwidth.BandwidthStop:  # a bandwidth cap, pause or schedule stop ends the acquisition, never a skip
            raise
        except Exception as exc:  # noqa: BLE001 — any refusal or failure skips this feed only
            if not transient(exc):  # a refusal (robots, the AI-agent rule, terms basis) or a lasting error stays skipped
                return None, {**f, "skipped": f"download refused or failed: {str(exc)[:200]}"}
            # A transient error (5xx, 429, timeout, connection) on a feed whose terms say keep (D-272): the latest copy
            # this pipeline archived, so the table does not depend on the day's outages.
            got = copies.get(f.get("download_url", f["url"]))
            if got is None:
                return None, {**f, "skipped": f"download failed (transient, no archived copy): {str(exc)[:200]}"}
            path, rel = got
            dest = raw_dir / f"gtfs_{f['feed_id']}.zip"
            dest.write_bytes(path.read_bytes())
            return {**f, "bytes": rel["bytes"], "sha256": rel["sha256"],
                    "copy": f"archived copy, fetched {rel['download_date']}, sha256 {rel['sha256']}", "transient_error": str(exc)[:200]}, None
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as pool:  # pipeline.bandwidth caps concurrent downloads (max_concurrent_downloads)
        results = list(pool.map(one, keep))
    fetched, skip = [], skip + [bad for _, bad in results if bad]
    for ok, _ in results:
        if ok:
            why = gtfs_ok(raw_dir / f"gtfs_{ok['feed_id']}.zip")
            (skip.append({**ok, "skipped": why}) if why else fetched.append(ok))
    robots = {}
    for f in keep:
        u = f.get("download_url", f["url"])
        host = urlparse(u).scheme + "://" + urlparse(u).netloc
        if host not in robots:
            try:
                robots[host] = "allowed" if source_access.robots_allows(u) else "disallowed"
            except Exception as exc:  # noqa: BLE001
                robots[host] = f"refused: {str(exc)[:120]}"
    basis = [{"ntd_id": f.get("ntd_id"), "agency": f.get("provider"), "link": f.get("url"), "host": urlparse(f["url"]).hostname if f.get("url") else None,
              "robots": robots.get(urlparse(f.get("download_url", f["url"])).scheme + "://" + urlparse(f.get("download_url", f["url"])).netloc) if f.get("url") else None,
              "terms": f.get("terms"), **({"provider_terms": {k: f["provider_terms"][k] for k in ("basis", "terms_url", "terms_sha256", "read_on", "finding", "pages_read", "start_pages", "unread_start_pages", "carried")
                                                             if k in f["provider_terms"]}}
                                          if f.get("provider_terms") else {}),
              **({"copy": f["copy"], "transient_error": f.get("transient_error")} if f.get("copy") else {}),
              **({"official_channel": {**f["official_channel"], **({"sha256": f["sha256"]} if f.get("sha256") else {})}} if f.get("official_channel") else {}),
              "result": "kept" if "skipped" not in f else "skipped", **({"reason": f["skipped"]} if "skipped" in f else {})}
             for f in fetched + skip]
    (raw_dir / "feed_basis.json").write_text(json.dumps(sorted(basis, key=lambda b: (b["result"], str(b["link"]))), indent=1) + "\n")
    (raw_dir / "selected_feeds.json").write_text(json.dumps(fetched, indent=1) + "\n")
    (raw_dir / "skipped_feeds.json").write_text(json.dumps(skip, indent=1) + "\n")
    return [(source["url"], WEBLINKS, None)]


# D-279 (Paul 2026-10-23): another official channel for an agency whose own terms bar the FTA link. Accepted only
# with an explicit open licence on the dataset page, read through the source guard (robots, the AI-agent rule,
# Crawl-delay); the newest bus feed file on the page is used. Searched and not found for SEPTA (NTD 30019): its
# developer page carries a licence agreement; OpenDataPhilly lists SEPTA GTFS with "License Not Specified"; DVRPC's
# catalogue has SEPTA routes and stops only, no schedules, "No License Provided"; data.pa.gov and PennDOT's PennShare
# hold no SEPTA or PRT GTFS.
# Agencies searched with no official open-licence channel found (recorded on the feed).
SEARCHED_NO_CHANNEL = {
    "30019": ("no official open-licence channel (D-279): SEPTA's developer page carries a licence agreement; OpenDataPhilly lists "
              "SEPTA GTFS with no licence; DVRPC holds routes and stops only, no licence; data.pa.gov and PennShare hold none"),
}
OFFICIAL_CHANNELS = {
    "30022": {  # Pittsburgh Regional Transit
        "channel": "Western Pennsylvania Regional Data Center (WPRDC), dataset 'GTFS Archive', published by Pittsburgh Regional Transit",
        "dataset_page": "https://data.wprdc.org/dataset/gtfs-archive",
        "licence": re.compile(r"\bLicense\s+(Creative Commons Attribution)(?![\s-]*(Share|Non|No))"),
        "file": re.compile(r"https://data\.wprdc\.org/dataset/[0-9a-f-]+/resource/[0-9a-f-]+/download/gtfs_\d{4}_(\d{8})_clever\.zip"),
    },
}


def official_copy(ch: dict, today: date | None = None) -> dict:
    """The channel's dataset page read through the guard: {'channel', 'dataset_page', 'licence', 'terms_sha256',
    'read_on', 'download_url', 'file_date'} when the page states an explicit open licence and lists a bus feed file
    dated on or before today; else the same record with 'refused' saying why."""
    from adapters.national.gtfs_provider_terms import visible_text
    from pipeline import source_access
    from pipeline.http import fetch_bytes
    today = today or date.today()
    rec = {"channel": ch["channel"], "dataset_page": ch["dataset_page"], "read_on": today.isoformat()}
    try:
        source_access.register_gated([urlparse(ch["dataset_page"]).hostname], f"official channel (D-279): {ch['channel']}; dataset page and files read under robots and the AI-agent rule")
        page = fetch_bytes(ch["dataset_page"], timeout=120).decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 — a refusal or failure leaves the feed skipped
        from pipeline import bandwidth
        if isinstance(exc, bandwidth.BandwidthStop):
            raise
        return {**rec, "refused": f"dataset page unread: {str(exc)[:160]}"}
    text = visible_text(page)
    rec["terms_sha256"] = hashlib.sha256(text.encode()).hexdigest()
    lic = ch["licence"].search(text)
    if not lic:
        return {**rec, "refused": "no explicit open licence on the dataset page"}
    # The channel must pass the same D-278 bars as the provider's own terms (a click-through or agreement, a key or
    # login, a bar on redistribution or derived use), read on the dataset page itself.
    from adapters.national.gtfs_provider_terms import findings
    bad, _ = findings(text, terms_page=True)
    if bad:
        return {**rec, "licence": lic.group(1), "refused": f"the dataset page also carries a D-278 bar: {bad[0][0]}: \"{bad[0][1]}\""}
    rec["licence"] = lic.group(1)
    files = sorted({(m.group(1), m.group(0)) for m in ch["file"].finditer(page) if m.group(1) <= today.strftime("%Y%m%d")})
    if not files:
        return {**rec, "refused": "no bus feed file listed"}
    return {**rec, "file_date": f"{files[-1][0][:4]}-{files[-1][0][4:6]}-{files[-1][0][6:]}", "download_url": files[-1][1]}


TRANSIENT = re.compile(r"HTTP (5\d\d|429)\b|timed out|robots unavailable|URLError|RemoteDisconnected|Connection|IncompleteRead|"
                       r"no complete download|temporarily", re.I)


def transient(exc: Exception) -> bool:
    """A failure that a later day would not repeat: 5xx or 429, a timeout, a dropped connection, robots.txt unavailable
    (pipeline.source_access.RobotsUnavailable). Refusals (AccessRefused: robots, the AI-agent rule, terms basis, https
    only, Crawl-delay) and other HTTP errors (404 and the rest of 4xx) are not transient."""
    from pipeline import source_access
    if isinstance(exc, source_access.RobotsUnavailable):
        return True
    if isinstance(exc, source_access.AccessRefused):
        return False
    cause = exc.__cause__
    if isinstance(cause, source_access.AccessRefused):
        return False
    return bool(TRANSIENT.search(str(exc)))


def archived_copies(urls: set[str]) -> dict[str, tuple[Path, dict]]:
    """url -> (file, release) of the newest copy of each feed in the release archive whose bytes still match their
    recorded SHA-256 (pipeline/release_archive.py)."""
    from pipeline import release_archive
    root, out = release_archive.archive_dir(), {}
    for r in release_archive.load().get("releases", []):
        if r.get("url") not in urls or not r.get("archive_path") or not r.get("sha256"):
            continue
        path = root / r["archive_path"]
        cur = out.get(r["url"])
        if path.is_file() and (cur is None or (r.get("downloaded_at") or "") > (cur[1].get("downloaded_at") or "")):
            out[r["url"]] = (path, r)
    return {u: (p, r) for u, (p, r) in out.items() if hashlib.sha256(p.read_bytes()).hexdigest() == r["sha256"]}


def provenance_extra(raw_dir: Path) -> dict:
    """Per-feed basis for the provenance record (D-241): link, host, robots result, terms result, kept or skipped and why."""
    p = raw_dir / "feed_basis.json"
    feeds = json.loads(p.read_text()) if p.exists() else []
    return {"feed_basis": feeds, "feeds_kept": sum(f["result"] == "kept" for f in feeds), "feeds_skipped": sum(f["result"] == "skipped" for f in feeds),
            "licence_basis": BASIS}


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


def min_departures(headway_minutes: int) -> int:
    """Departures per two-hour peak that a headway of at most `headway_minutes` means: ceil(120 / h) (15 gives 8)."""
    if isinstance(headway_minutes, bool) or not isinstance(headway_minutes, int) or headway_minutes <= 0:
        raise ValueError(f"headway must be a positive whole number of minutes, got {headway_minutes!r}")
    return math.ceil(120 / headway_minutes)


def frequent_stops(path: Path, headway_minutes: int = OFFICIAL_HEADWAY) -> tuple[list[dict], str | None]:
    """Frequent stops of one feed and its service date, or ([], reason). `headway_minutes` is the lever setting
    (tod_frequency); the default is the official 15-minute rule."""
    need = min_departures(headway_minutes)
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
        if am >= need and pm >= need:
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


def clean(raw_dir: Path, source: dict, headway_minutes: int = OFFICIAL_HEADWAY) -> pl.DataFrame:
    selected = json.loads((raw_dir / "selected_feeds.json").read_text()) if (raw_dir / "selected_feeds.json").exists() else []
    rows, notes = [], []
    for f in selected:
        p = raw_dir / f"gtfs_{f['feed_id']}.zip"
        if not p.exists():
            notes.append({**f, "skipped": "download missing"})
            continue
        stops, why = frequent_stops(p, headway_minutes)
        if why:
            notes.append({**f, "skipped": why})
        for s in stops:
            rows.append({"feed_id": f["feed_id"], "ntd_id": f.get("ntd_id"), "provider": f["provider"], "state": f.get("state"), "licence": f["licence"], **s})
    (raw_dir / "feed_results.json").write_text(json.dumps({"feeds": len(selected), "with_frequent_stops": len({r["feed_id"] for r in rows}),
                                                          "not_used": notes}, indent=1) + "\n")
    schema = {"feed_id": pl.Int64, "ntd_id": pl.Utf8, "provider": pl.Utf8, "state": pl.Utf8, "licence": pl.Utf8, "stop_id": pl.Utf8, "stop_name": pl.Utf8, "lat": pl.Float64,
              "lon": pl.Float64, "am_departures": pl.Int64, "pm_departures": pl.Int64, "service_date": pl.Utf8}
    df = pl.DataFrame(rows, schema=schema)
    if df.height == 0:
        return df
    return (df.with_columns(cell=(pl.col("lat") * 2000).round(0).cast(pl.Int64).cast(pl.Utf8) + "," + (pl.col("lon") * 2000).round(0).cast(pl.Int64).cast(pl.Utf8))
            .unique(["feed_id", "cell"], keep="first", maintain_order=True).drop("cell").sort("feed_id", "stop_id"))


# --- Lever tod_frequency: the table at another headway, from the cached feeds (D-373, D-378) -------------------------
ROOT = Path(__file__).resolve().parents[2]
FEED_BASIS = ROOT / "validation/gtfs_feed_basis.json"
FREEZE_MANIFEST = ROOT / "validation/freeze3/freeze_manifest.json"
OFFICIAL_TABLE = f"data/processed/{TABLE}.parquet"


def table_path(headway_minutes: int, processed: Path | None = None) -> Path:
    """Where the table for a setting lives: the official file at 15 minutes, a labelled sibling otherwise."""
    d = processed or ROOT / "data/processed"
    min_departures(headway_minutes)
    return d / (f"{TABLE}.parquet" if headway_minutes == OFFICIAL_HEADWAY else f"{TABLE}_h{headway_minutes}.parquet")


def official_pin() -> dict:
    """The pinned record of the official table (path, SHA-256, rows, provenance with its fetch time)."""
    pins = json.loads(FREEZE_MANIFEST.read_text())["pinned_inputs"]
    return next(p for p in pins if p["path"] == OFFICIAL_TABLE)


def _archived_releases(manifest: Path | None = None) -> list[dict]:
    """This source's release rows only (its own shards of the release archive index)."""
    from pipeline import release_archive
    m = manifest or release_archive.manifest_path()
    info = json.loads(m.read_text())["sources"]["gtfs_frequent_stops"]
    return [r for sh in info["shards"] for r in json.loads((m.parent / sh).read_text())["releases"]]


def cached_feeds(fetched_at: str, basis: list[dict], releases: list[dict], archive: Path) -> tuple[list[dict], dict[int, Path]]:
    """The selected-feed records and archived files the official table was built from, with no network: the feeds
    `basis` (the committed feed record) keeps, their agency, NTD id and state from the weblinks file as archived, and
    for each feed the newest archived copy fetched at or before `fetched_at` (or the archived copy the record names)
    whose bytes still match their SHA-256. A kept feed with no such copy raises (the rebuild would not be the same
    feed set)."""
    def when(r: dict) -> str:
        """A copy's date: when it was downloaded, else (undated) when it was archived; a row with neither is refused."""
        d = r.get("downloaded_at") or r.get("archived_at")
        if not d:
            raise ValueError(f"archived copy {r.get('archive_path')} of {r.get('url')} has neither downloaded_at nor archived_at")
        return d

    def newest(url: str, sha: str | None = None) -> dict | None:
        rows = [r for r in releases if r.get("url") == url and r.get("archive_path") and r.get("sha256")
                and (sha is None or r["sha256"] == sha)]
        rows = [r for r in rows if when(r) <= fetched_at]
        if not rows:
            return None
        key = lambda r: (when(r), r.get("archived_at") or "", r["sha256"])  # noqa: E731
        best = max(rows, key=key)
        tie = {r["sha256"] for r in rows if key(r)[:2] == key(best)[:2]}
        if len(tie) > 1:
            raise ValueError(f"two archived copies of {url} share the newest date and archive time with different bytes: {sorted(tie)}")
        return best
    web = newest(next(r["url"] for r in releases if r.get("file") == WEBLINKS))
    if web is None:
        raise FileNotFoundError(f"no archived {WEBLINKS} fetched at or before {fetched_at}")
    chosen, _ = select(json.loads((archive / web["archive_path"]).read_text()))
    by_url = {f["url"]: f for f in chosen}
    selected, files = [], {}
    for b in basis:
        if b.get("result") != "kept":
            continue
        f = dict(by_url[b["link"]])
        ch = b.get("official_channel") or {}
        url = ch.get("download_url") or b["link"]
        copy = re.search(r"sha256 ([0-9a-f]{64})", b.get("copy") or "")
        rel = newest(url, copy.group(1) if copy else None)
        if rel is None:
            raise FileNotFoundError(f"no archived copy of kept feed {url} fetched at or before {fetched_at}")
        path = archive / rel["archive_path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != rel["sha256"]:
            raise ValueError(f"archived copy {path} does not match its recorded SHA-256")
        if ch.get("download_url"):
            f.update(download_url=url, licence=f"{ch['licence']} ({ch['channel']}; {ch['dataset_page']}; D-279)")
        selected.append({**f, "sha256": rel["sha256"], "bytes": rel.get("bytes")})
        files[f["feed_id"]] = path
    return selected, files


def rebuild(headway_minutes: int, out: Path, archive: Path | None = None, manifest: Path | None = None) -> dict:
    """Writes the frequent-stop table at `headway_minutes` to `out` from the cached feeds (no refetch) exactly as the
    pipeline writes it (clean, PII column drop, Snappy Parquet). Returns headway, departures per peak, rows, feeds and
    SHA-256. At 15 minutes, `matches_official` says whether the rows equal the official table's (sorted, every column,
    same schema) and `bytes_match_official` whether the file bytes equal the pin; the bytes depend on the polars version
    that writes them (uv.lock moved to polars 2.1.0 under D-376 after the pin was written), the rows do not."""
    from pipeline import release_archive
    from pipeline.pii import drop_pii_columns
    need = min_departures(headway_minutes)
    if out.resolve() == (ROOT / OFFICIAL_TABLE).resolve():
        raise ValueError(f"refusing to overwrite the official table {OFFICIAL_TABLE}")
    pin = official_pin()
    selected, files = cached_feeds(pin["provenance"]["fetched_at"], json.loads(FEED_BASIS.read_text()),
                                   _archived_releases(manifest), archive or release_archive.archive_dir())
    with tempfile.TemporaryDirectory() as tmp:  # a raw folder of links to the archived files, so clean() runs unchanged
        raw = Path(tmp)
        for fid, path in files.items():
            (raw / f"gtfs_{fid}.zip").symlink_to(path.resolve())
        (raw / "selected_feeds.json").write_text(json.dumps(selected, indent=1) + "\n")
        table = drop_pii_columns(clean(raw, {"id": "gtfs_frequent_stops"}, headway_minutes))
    out.parent.mkdir(parents=True, exist_ok=True)
    table.write_parquet(out, compression="snappy")
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    rec = {"headway_minutes": headway_minutes, "min_departures_per_peak": need, "rows": table.height,
           "feeds_read": len(selected), "feeds_with_stops": table["feed_id"].n_unique() if table.height else 0, "sha256": sha}
    if headway_minutes == OFFICIAL_HEADWAY:
        official = pl.read_parquet(ROOT / OFFICIAL_TABLE)
        cols = official.columns
        rec["matches_official"] = official.schema == table.schema and official.sort(cols).equals(table.sort(cols))
        rec["bytes_match_official"] = sha == pin["sha256"]
    return rec


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Rebuild the frequent-bus-stop table at a peak headway from the cached feeds (lever tod_frequency).")
    ap.add_argument("--headway", type=int, required=True, choices=HEADWAYS)
    ap.add_argument("--out", type=Path, help="output file (default: the setting's file under data/processed)")
    a = ap.parse_args(argv)
    if a.out is None and a.headway == OFFICIAL_HEADWAY:
        ap.error("the official table is not overwritten: give --out to check the 15-minute rebuild")
    if (a.out or table_path(a.headway)).resolve() == (ROOT / OFFICIAL_TABLE).resolve():
        ap.error(f"the official table is not overwritten: {OFFICIAL_TABLE}")
    rec = rebuild(a.headway, a.out or table_path(a.headway))
    print(json.dumps(rec, indent=1))
    return 0 if rec.get("matches_official", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
