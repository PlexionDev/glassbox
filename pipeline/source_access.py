"""Terms and robots guard for every data download (D-217; Paul 2026-10-19).

What:   pipeline.http.open_url() calls check(url) before every request (robots.txt fetches excepted), so no fetch in
        the pipeline can skip it:
          1. Terms basis. The URL's host must be recorded with a terms basis: a source in pipeline/sources.yaml (its
             license, license_status and terms_url), pipeline/access_extra.yaml (fetchers outside the data registry,
             each with its terms basis), or a source gated by its own terms-and-robots gate (the law corpus and the
             sentiment track register their hosts through register_gated() when their check starts).
             Hosts under the reserved .test top-level domain (RFC 2606) and localhost (tests only) are exempt.
          2. BLS (D-217). On any bls.gov host only BLS's documented data products may be fetched: the QCEW open-data
             CSV slices and the QCEW annual and quarterly zip files on data.bls.gov. Every other bls.gov URL, and any
             HTML page, is refused. LAUS stays limited: BLS documents no programmatic access to the county files.
             One named exception (D-296, Paul 2026-10-25): the exact CPI and PPI time-series flat files listed in
             BLS_SNAPSHOT_FILES on download.bls.gov, for a single frozen snapshot. They pass robots, the AI-agent rule
             and Crawl-delay like any other host (no D-217 robots exemption), and only once: a file already archived
             with its SHA-256 (validation/release_archive_manifest.json, source BLS_SNAPSHOT_SOURCE) is refused, so
             no fetch can replace or differ from the archived snapshot. Nothing else from bls.gov.
          3. Robots. The host's robots.txt is read once per process (a 404 means no rules; any other failure or an HTML
             answer means unreadable and refused: stricter than RFC 9309, which treats every 4xx as no rules) and the URL must be allowed for the project User-Agent. D-310: a robots.txt that redirects is followed by
             hand for up to 5 hops within the same organisation's domain (registrable domain), each hop logged to
             outputs/logs/robots_redirects.jsonl; a hop that leaves the domain or is not https, or a longer chain, is refused. The one exception
             is rule 2's documented BLS data products, which BLS's open-data page invites programs to retrieve while
             data.bls.gov/robots.txt disallows every path: allowed by Paul's ruling (D-217), recorded in provenance.
          4. AI-agent rule and Crawl-delay (H24, D-272). The rule the law corpus and the citation check apply (D-198,
             D-201) holds for every fetch: a URL is refused when the host's robots.txt disallows it for any AI agent or
             AI crawler named in pipeline/citation_access.py, or carries a content signal ai-train=no or ai-input=no.
             A Crawl-delay the robots rules give the project User-Agent (or every agent) is the minimum gap between
             requests to that host (pipeline/bandwidth.py acquire()), never shortened by a per-host override; a host
             asking for more than MAX_CRAWL_DELAY_S is refused, unless the caller waits inside honour_long_crawl_delay()
             (up to MAX_HONOURED_CRAWL_DELAY_S; D-444). BLS's documented products (rule 2) keep D-217's
             exemption from robots, the AI-agent rule included.
          5. Named exception (D-442, Paul 2026-11-27): api.legiscan.com's API endpoint only (ROBOTS_EXEMPT_API): its
             robots file (HTTP 403) is not read; every other rule above still applies.
Why:    Automated acquisition only, from sources whose terms allow it, never crawling.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.robotparser
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent

# D-217: BLS's documented data products (QCEW open data: https://www.bls.gov/cew/additional-resources/open-data/,
# "designed to allow third party programmers, developers, and organizations to retrieve published QCEW data").
BLS_ALLOWED = [
    re.compile(r"https://data\.bls\.gov/cew/data/api/\d{4}/(a|[1-4])/(industry|area|size)/[A-Za-z0-9_]+\.csv"),
    re.compile(r"https://data\.bls\.gov/cew/data/files/\d{4}/csv/\d{4}_(annual|qtrly)_(singlefile|by_industry|by_area|by_size)\.zip"),
]


# D-296 (Paul, 2026-10-25): "a single frozen CPI and PPI snapshot from BLS's download files, saved with SHA-256, nothing
# else from bls.gov". Exact files only (no directory, no pattern); each may be fetched once (bls_snapshot_archived()).
BLS_SNAPSHOT_SOURCE = "bls_cpi_ppi_snapshot"
BLS_SNAPSHOT_FILES = frozenset({
    "https://download.bls.gov/pub/time.series/cu/cu.txt",  # file list (which data file holds which series)
    "https://download.bls.gov/pub/time.series/cu/cu.series",  # series metadata: CUUR0000SA0, CUUR0000SEHA
    "https://download.bls.gov/pub/time.series/cu/cu.data.1.AllItems",  # CUUR0000SA0
    "https://download.bls.gov/pub/time.series/cu/cu.data.12.USHousing",  # CUUR0000SEHA
    "https://download.bls.gov/pub/time.series/wp/wp.txt",  # file list
    "https://download.bls.gov/pub/time.series/wp/wp.series",  # series metadata: WPUSI012011, WPUIP231100
    "https://download.bls.gov/pub/time.series/wp/wp.data.18.SpecialIndexes",  # WPUSI012011 (group SI)
})


# D-250 (Paul, 2026-10-21; terms read D-249): Freddie Mac is stated in our own words, not quoted, and never fetched by
# script. Its website terms bar automated access; no script, gate or archive reads any of its hosts, robots.txt included.
DENIED_HOST_SUFFIXES = {
    "freddiemac.com": "Freddie Mac: terms bar automated access (www.freddiemac.com/terms, read 2026-10-21, D-249); stated, not quoted, never fetched by script (D-250)",
}


def denied_reason(host: str) -> str | None:
    host = (host or "").lower()
    for suffix, why in DENIED_HOST_SUFFIXES.items():
        if host == suffix or host.endswith("." + suffix):
            return why
    return None


class AccessRefused(RuntimeError):
    """A definitive refusal: no terms basis, the BLS rule, a robots disallow, or robots rules that are not rules
    (an HTML page, an HTTP 4xx other than 404). make data marks such a source limited and keeps its table."""


class RobotsUnavailable(RuntimeError):
    """A transient failure reading robots.txt (network error, HTTP 5xx): not cached, never a 'limited' source; the
    run fails, so a later run can read the rules."""


def is_bls(host: str) -> bool:
    return host == "bls.gov" or host.endswith(".bls.gov")


def bls_documented_product(url: str) -> bool:
    return any(p.fullmatch(url) for p in BLS_ALLOWED)


def bls_snapshot_file(url: str) -> bool:
    return url in BLS_SNAPSHOT_FILES


def bls_snapshot_archived(url: str) -> str | None:
    """The SHA-256 under which a D-296 snapshot file is already archived (None = not fetched yet). Read fresh on every
    call from the committed release archive manifest, so the one fetch the exception allows cannot be repeated."""
    from pipeline import release_archive
    for r in release_archive.load()["releases"]:
        if r.get("source_id") == BLS_SNAPSHOT_SOURCE and r.get("url") == url and r.get("sha256"):
            return r["sha256"]
    return None


def _hosts_in(obj) -> set[str]:
    txt = json.dumps(obj, default=str)
    return {h for u in re.findall(r"https?://[^\s\"'<>)\\]+", txt) if (h := urlparse(u).hostname)}


@lru_cache(maxsize=1)
def _recorded() -> dict[str, list[str]]:
    """host -> the terms bases recorded in pipeline/sources.yaml and pipeline/access_extra.yaml (read once)."""
    import yaml
    out: dict[str, list[str]] = {}

    def add(hosts, basis):
        for h in hosts:
            out.setdefault(h, []).append(basis)
    for s in yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())["sources"]:
        if s.get("license_status") in ("ok", "conditional-documented") and s.get("license"):
            hosts = {h for h in _hosts_in({k: s.get(k) for k in ("url", "files", "fetch", "terms_url")}) if not is_bls(h)}  # BLS only through rule 2
            add(hosts, f"sources.yaml:{s['id']} ({s['license']}; {s['license_status']}; terms {s.get('terms_url', 'license')})")
    for e in yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["hosts"]:
        add([e["host"]], f"access_extra.yaml:{e['used_by']} ({e['terms_basis']})")
    return out


def registry() -> dict[str, list[str]]:
    """host -> the terms bases recorded for it: the files above, then the gated hosts registered now (read under a
    lock, so threads registering hosts never leave a stale or half-built result; D-272)."""
    out = {h: list(b) for h, b in _recorded().items()}
    with _GATED_LOCK:
        gated = list(_GATED.items())
    for h, basis in gated:
        out.setdefault(h, []).append(basis)
    return out


registry.cache_clear = _recorded.cache_clear  # type: ignore[attr-defined]  # tests and callers re-read the files

_GATED: dict[str, str] = {}
_GATED_LOCK = __import__("threading").Lock()


def unregister_gated(hosts) -> None:
    with _GATED_LOCK:
        for h in hosts:
            _GATED.pop(h, None)


def register_gated(hosts, basis: str) -> None:
    """A gate with its own terms-and-robots check (the law corpus, the sentiment track) registers a source's hosts here
    after its check has started, so this guard knows the terms basis; robots are still checked here as well."""
    hosts = list(hosts)
    for h in hosts:
        if why := denied_reason(h):
            raise AccessRefused(f"{h}: denied: {why}")
    with _GATED_LOCK:
        for h in hosts:
            _GATED[h] = basis


# D-310 (Paul, 2026-10-26): "Redirects: (b), follow up to 5 redirects within the same organisation's domain, log every
# hop, refuse any that leave it; this only lets the survey read terms, not admit states." The organisation's domain is
# the registrable domain (eTLD+1). No public-suffix library is in the dependencies, so the rule is: the last two labels
# of the host (in.gov, iowa.gov, ne.gov), or the last three when the host ends in a two-letter country code whose
# second-level label is a generic one (co.uk, gov.au), or in a US locality suffix (state.mn.us, k12.pa.us: four labels).
MAX_REDIRECTS = 5
REDIRECT_LOG = ROOT / "outputs/logs/robots_redirects.jsonl"
_GENERIC_SLD = {"co", "com", "org", "net", "gov", "edu", "ac", "mil", "nic", "ltd", "plc", "sch", "or", "ne", "go"}
_APPROVED_HOPS: set[str] = set()
_HOPS_LOCK = __import__("threading").Lock()


def registrable_domain(host: str) -> str:
    """The organisation's domain of a host under the rule above (lowercase, no port)."""
    labels = (host or "").lower().rstrip(".").split(".")
    if len(labels) >= 4 and labels[-1] == "us" and len(labels[-2]) == 2:
        return ".".join(labels[-4:])  # state.mn.us style: agency.state.mn.us
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _GENERIC_SLD:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def same_organisation(a: str, b: str) -> bool:
    return registrable_domain(a) == registrable_domain(b)


def _log_hop(start: str, frm: str, to: str, n: int, verdict: str) -> None:
    """Every hop of a robots.txt redirect chain, allowed or refused (D-310): outputs/logs/robots_redirects.jsonl."""
    import datetime as dt
    REDIRECT_LOG.parent.mkdir(parents=True, exist_ok=True)
    rec = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "start": start, "hop": n, "from": frm, "to": to,
           "verdict": verdict}
    with REDIRECT_LOG.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def _robots_text(robots_url: str) -> str | None:
    """robots.txt body; None = 404 (no rules). Raises AccessRefused when unreadable. A redirect is followed by hand, up
    to MAX_REDIRECTS hops, each to an https URL of the same organisation's domain, each hop logged; a hop that leaves
    the domain, a downgrade to http or a longer chain is refused (D-310)."""
    from urllib.parse import urljoin
    from pipeline.http import open_url
    origin = urlparse(robots_url).hostname or ""
    url, hop, approved = robots_url, 0, []
    try:
        while True:
            try:
                with open_url(url, timeout=30, follow_redirects=False) as r:
                    body = r.read()
                break
            except urllib.error.HTTPError as e:
                loc = e.headers.get("Location") if e.headers else None
                if e.code not in (301, 302, 303, 307, 308) or not loc:
                    raise
                nxt = urljoin(url, loc)
                hop += 1
                p = urlparse(nxt)
                why = (f"more than {MAX_REDIRECTS} redirects" if hop > MAX_REDIRECTS else
                       "leaves the organisation's domain" if not same_organisation(origin, p.hostname or "") else
                       "not https" if p.scheme != "https" else None)
                _log_hop(robots_url, url, nxt, hop, f"refused: {why}" if why else "followed")
                if why:
                    raise AccessRefused(f"{robots_url}: robots redirect refused ({why}: {nxt})") from e
                with _HOPS_LOCK:
                    _APPROVED_HOPS.add(nxt)
                approved.append(nxt)
                url = nxt
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if e.code >= 500:
            raise RobotsUnavailable(f"{robots_url}: robots unavailable (HTTP {e.code}); try again later") from e
        raise AccessRefused(f"{robots_url}: robots unreadable (HTTP {e.code})") from e
    except AccessRefused:
        raise
    except Exception as e:  # a bandwidth stop or a network failure: not a refusal; never cached, the run fails
        from pipeline import bandwidth
        if isinstance(e, bandwidth.BandwidthStop):
            raise
        raise RobotsUnavailable(f"{robots_url}: robots unavailable ({type(e).__name__}); try again later") from e
    finally:
        with _HOPS_LOCK:
            _APPROVED_HOPS.difference_update(approved)
    text = body.decode("utf-8", errors="replace")
    if re.search(r"(?i)<html|<!doctype", text[:500]):
        raise AccessRefused(f"{robots_url}: robots unreadable (an HTML page)")
    return text


_ROBOTS: dict[str, urllib.robotparser.RobotFileParser | Exception] = {}
_ROBOTS_TEXT: dict[str, str] = {}  # the rules as read, by scheme://host (the AI-agent rule reads them; H24)


_ROBOTS_LOCK = __import__("threading").Lock()
_READING = __import__("threading").local()  # hosts whose robots.txt this thread is reading (a redirect back to one is refused)


def robots_allows(url: str) -> bool:
    from pipeline.http import user_agent
    p = urlparse(url)
    key = f"{p.scheme}://{p.netloc}"
    # D-241: the cache only ever holds finished reads, so no thread sees another's half-read host. D-272: the lock is
    # not held while robots.txt is fetched: a thread holding a download slot whose redirect needs another host's rules
    # would otherwise wait on a thread that holds the lock and waits for that slot (a deadlock seen with 6 threads).
    with _ROBOTS_LOCK:
        rp = _ROBOTS.get(key)
    if rp is None:
        reading = _READING.__dict__.setdefault("keys", set())
        if key in reading:  # no recursion through a redirect
            raise AccessRefused(f"{key}/robots.txt: redirected while being read")
        reading.add(key)
        try:
            text = _robots_text(f"{key}/robots.txt")
            rp = urllib.robotparser.RobotFileParser()
            rp.parse((text or "").splitlines())
            with _ROBOTS_LOCK:
                _ROBOTS_TEXT[key] = text or ""
                _ROBOTS[key] = rp
        except AccessRefused as e:  # transient failures (RobotsUnavailable, a bandwidth stop) propagate, not cached
            rp = e
            with _ROBOTS_LOCK:
                _ROBOTS[key] = e
        finally:
            reading.discard(key)
    if isinstance(rp, Exception):
        raise AccessRefused(str(rp))
    return rp.can_fetch(user_agent(), url)


def ai_agent_reasons(url: str) -> list[str]:
    """Why the AI-agent rule refuses this URL (empty = allowed), from the host's robots rules read by robots_allows()
    (H24, D-272; the rule of D-198 applied by the general guard, not only by the law package)."""
    from pipeline.citation_access import ai_agent_block
    p = urlparse(url)
    return ai_agent_block(_ROBOTS_TEXT.get(f"{p.scheme}://{p.netloc}", ""), [url])


MAX_CRAWL_DELAY_S = 60  # a host asking for a longer gap is refused, not waited on for hours (H24, D-272)
# D-444: a long Crawl-delay is the host's rate, not a refusal. A caller that can wait (a handful of statute pages, not a
# data run) opens honour_long_crawl_delay(); inside it check() allows delays up to MAX_HONOURED_CRAWL_DELAY_S and
# pipeline/bandwidth.py acquire() spaces every request to the host by the full delay, as for any other Crawl-delay.
MAX_HONOURED_CRAWL_DELAY_S = 600
_LONG_DELAY = __import__("threading").local()


class honour_long_crawl_delay:  # noqa: N801 (a context manager used as a statement)
    """Within the block, this thread's check() accepts a Crawl-delay up to `max_s` seconds and waits it out."""

    def __init__(self, max_s: float = MAX_HONOURED_CRAWL_DELAY_S):
        if not 0 < max_s <= MAX_HONOURED_CRAWL_DELAY_S:
            raise ValueError(f"max_s must lie in (0, {MAX_HONOURED_CRAWL_DELAY_S}]")
        self.max_s = max_s

    def __enter__(self):
        self.prev = getattr(_LONG_DELAY, "max_s", None)
        _LONG_DELAY.max_s = self.max_s
        return self

    def __exit__(self, *exc):
        _LONG_DELAY.max_s = self.prev
        return False


def max_crawl_delay() -> float:
    """The longest Crawl-delay this thread's check() honours now (MAX_CRAWL_DELAY_S unless honour_long_crawl_delay)."""
    return float(getattr(_LONG_DELAY, "max_s", None) or MAX_CRAWL_DELAY_S)


def crawl_delay(url: str) -> float:
    """The Crawl-delay (seconds) the host's robots rules, already read, give the project User-Agent or every agent;
    0 when none or not yet read (H24, D-272)."""
    from pipeline.http import user_agent
    p = urlparse(url)
    rp = _ROBOTS.get(f"{p.scheme}://{p.netloc}")
    if not isinstance(rp, urllib.robotparser.RobotFileParser):
        return 0.0
    try:
        return max(0.0, float(rp.crawl_delay(user_agent()) or 0))
    except (TypeError, ValueError):
        return 0.0


# D-442 (Paul, 2026-11-27), a named exception to "a robots refusal is final", for one official API only: "Robots rules
# govern crawlers; this is LegiScan's official API, and they issued our key after we described automated use."
# api.legiscan.com answers its robots file with HTTP 403; for that host and its API endpoint path "/" only, the robots
# file is not read. Every other check stands (https, the recorded terms basis, the bandwidth caps), and nothing else on
# legiscan.com or any other host is covered (tests/python/test_source_access_legiscan.py).
ROBOTS_EXEMPT_API = {
    "api.legiscan.com": "D-442 named exception (Paul, 2026-11-27): LegiScan's official API; the key was issued for automated use",
}


def robots_exempt_api(url: str) -> bool:
    """True only for https://api.legiscan.com/ (path "/" or empty) with a query: the API endpoint, nothing else."""
    p = urlparse(url)
    return p.scheme == "https" and (p.hostname or "") in ROBOTS_EXEMPT_API and p.port is None and p.path in ("", "/") and bool(p.query)


# D-444 narrow rule (Paul, 2026-11-30): "A robots rule governs crawlers; this is an official agency data file linked
# from the agency's page for downloading. Fetch it once per release only, and record the linking page, file host and
# terms in data provenance." It covers exactly one file: the agency's download URL on its own portal redirects to a
# storage host whose robots.txt cannot be read, and only that file, on that host, reached by that redirect, after the
# linking page (read through check() in the same thread) links the download URL, and only once per release (the
# ledger below). Any other URL on the file host, or any other route to it, is checked as usual and refused; a refusal
# of the linking page or the download URL stays final.
NARROW_FILES: dict[str, dict] = {
    "hcd_apr_table_a2": {
        "source_id": "hcd_apr_adu_county",
        "linking_page": "https://data.ca.gov/dataset/housing-element-annual-progress-report-apr-data-by-jurisdiction-and-year",
        "download_url": "https://publish.data.ca.gov/dataset/81b0841f-2802-403e-b48e-2ef4b751f77c/resource/fe505d9b-8c36-42ba-ba30-08bc4f34e022/download/tablea2.csv",
        "resource_id": "fe505d9b-8c36-42ba-ba30-08bc4f34e022",
        "file_host": "83025b28472d6aa2bf5ae59f3724aa78.us.r2.cloudflarestorage.com",
        "file_path": "/ckan-cdt-prod/ckan-cdt-prod/resources/fe505d9b-8c36-42ba-ba30-08bc4f34e022/tablea2.csv",
        "ruling": "Paul, 2026-11-30 (D-444): one official agency data file linked from the agency's page, once per release",
    },
}
NARROW_LEDGER = ROOT / "validation/d444/narrow_fetches.json"
_NARROW = __import__("threading").local()  # verified: {rule id: release}; via: the URL a redirect comes from


def narrow_ledger() -> list[dict]:
    return json.loads(NARROW_LEDGER.read_text())["fetches"] if NARROW_LEDGER.exists() else []


def narrow_release(page_html: str, rule: dict) -> str | None:
    """The release of the rule's file as the linking page states it (the resource's last_modified), or None when the
    page does not link the download URL (then the rule does not apply)."""
    if rule["download_url"] not in page_html:
        return None
    m = re.search(r'"id":"' + re.escape(rule["resource_id"]) + r'"[^{}]*?"last_modified":"([^"]+)"', page_html) or \
        re.search(r'"last_modified":"([^"]+)"[^{}]*?"id":"' + re.escape(rule["resource_id"]) + '"', page_html)
    return m.group(1) if m else "unstated"


def narrow_open(rule_id: str, fetch_page=None) -> str:
    """Read the rule's linking page through check() (a refusal there is final and raised), confirm it links the
    download URL, and refuse if this release was fetched before; then allow the redirect target for this thread."""
    rule = NARROW_FILES[rule_id]
    check(rule["linking_page"])  # robots, terms and the AI-agent rule for the linking page: a refusal is final
    if fetch_page is None:
        from pipeline.http import fetch_bytes
        fetch_page = lambda u: fetch_bytes(u, timeout=60).decode("utf-8", "replace")  # noqa: E731
    release = narrow_release(fetch_page(rule["linking_page"]), rule)
    if release is None:
        raise AccessRefused(f"{rule['download_url']}: not linked from {rule['linking_page']}; the narrow rule does not apply")
    if any(f["rule"] == rule_id and f["release"] == release for f in narrow_ledger()):
        raise AccessRefused(f"{rule['download_url']}: release {release} was fetched once already (the narrow rule allows one fetch per release)")
    verified = _NARROW.__dict__.setdefault("verified", {})
    verified[rule_id] = release
    return release


def narrow_close(rule_id: str) -> None:
    _NARROW.__dict__.setdefault("verified", {}).pop(rule_id, None)


class redirect_from:  # noqa: N801 (pipeline/http.py's redirect handler states where a redirect comes from)
    def __init__(self, url: str):
        self.url = url

    def __enter__(self):
        self.prev = getattr(_NARROW, "via", None)
        _NARROW.via = self.url
        return self

    def __exit__(self, *exc):
        _NARROW.via = self.prev
        return False


def _narrow_basis(url: str) -> str | None:
    p = urlparse(url)
    for rid, r in NARROW_FILES.items():
        if (p.hostname == r["file_host"] and p.path == r["file_path"] and getattr(_NARROW, "via", None) == r["download_url"]
                and rid in _NARROW.__dict__.get("verified", {})):
            return f"narrow rule {rid}: {r['ruling']}; linked from {r['linking_page']}; release {_NARROW.verified[rid]}"
    return None


def check(url: str) -> str:
    """Refuse (AccessRefused) unless the URL may be fetched; returns the basis it was allowed on."""
    p = urlparse(url)
    host = p.hostname or ""
    if why := denied_reason(host):
        raise AccessRefused(f"{url}: denied: {why}")
    if host.endswith(".test") or host == "localhost":
        return "test host (RFC 2606)"
    if p.scheme != "https":
        raise AccessRefused(f"{url}: https only")
    if narrow := _narrow_basis(url):  # D-444: the one file the narrow rule covers, reached only as it allows
        return narrow
    if is_bls(host) and bls_snapshot_file(url):
        if sha := bls_snapshot_archived(url):
            raise AccessRefused(f"{url}: D-296 allows one fetch only; already archived with SHA-256 {sha} (frozen snapshot)")
        basis = ["D-296: named exception to D-217, single frozen BLS CPI and PPI snapshot (public domain, U.S. Government work)"]
    elif is_bls(host):
        if not bls_documented_product(url):
            raise AccessRefused(f"{url}: BLS allows only its documented data products (QCEW open data) and the D-296 snapshot files; no other bls.gov URL or HTML page (D-217)")
        return "BLS documented data product (QCEW open data; D-217 ruling: allowed although data.bls.gov/robots.txt disallows every path)"
    else:
        basis = registry().get(host)
    if not basis:
        raise AccessRefused(f"{url}: host {host} has no recorded terms basis (pipeline/sources.yaml or pipeline/access_extra.yaml)")
    if robots_exempt_api(url):
        return f"{basis[0]}; robots not read: {ROBOTS_EXEMPT_API[host]}"
    if not robots_allows(url):
        raise AccessRefused(f"{url}: disallowed by {p.scheme}://{p.netloc}/robots.txt for the project User-Agent")
    if why := ai_agent_reasons(url):
        raise AccessRefused(f"{url}: refused by the AI-agent rule (H24, D-272): {'; '.join(why)}")
    if (delay := crawl_delay(url)) > (limit := max_crawl_delay()):
        raise AccessRefused(f"{url}: robots Crawl-delay {delay:g} s is longer than a run can honour ({limit:g} s; H24, D-272)")
    return basis[0]


def is_robots_fetch(url: str) -> bool:
    """The only URL exempt from check(): exactly https://<host>/robots.txt with no query (reading a host's rules is how
    the check starts; a gate reads them before it registers the host). Nothing else on any host is exempt."""
    p = urlparse(url)
    if denied_reason(p.hostname):
        return False  # a denied host's robots.txt goes through check(), which refuses it
    with _HOPS_LOCK:
        if url in _APPROVED_HOPS:  # a hop of a robots redirect chain that _robots_text() approved (D-310)
            return True
    return p.path == "/robots.txt" and not p.query and not p.params and not p.fragment and p.scheme == "https"
