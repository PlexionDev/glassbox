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
             answer means unreadable and refused: stricter than RFC 9309, which treats every 4xx as no rules) and the URL must be allowed for the project User-Agent. The one exception
             is rule 2's documented BLS data products, which BLS's open-data page invites programs to retrieve while
             data.bls.gov/robots.txt disallows every path: allowed by Paul's ruling (D-217), recorded in provenance.
          4. AI-agent rule and Crawl-delay (H24, D-272). The rule the law corpus and the citation check apply (D-198,
             D-201) holds for every fetch: a URL is refused when the host's robots.txt disallows it for any AI agent or
             AI crawler named in pipeline/citation_access.py, or carries a content signal ai-train=no or ai-input=no.
             A Crawl-delay the robots rules give the project User-Agent (or every agent) is the minimum gap between
             requests to that host (pipeline/bandwidth.py acquire()), never shortened by a per-host override; a host
             asking for more than MAX_CRAWL_DELAY_S is refused. BLS's documented products (rule 2) keep D-217's
             exemption from robots, the AI-agent rule included.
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


def _robots_text(robots_url: str) -> str | None:
    """robots.txt body; None = 404 (no rules). Raises AccessRefused when unreadable."""
    from pipeline.http import fetch_bytes
    try:
        body = fetch_bytes(robots_url, timeout=30)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        if e.code >= 500:
            raise RobotsUnavailable(f"{robots_url}: robots unavailable (HTTP {e.code}); try again later") from e
        raise AccessRefused(f"{robots_url}: robots unreadable (HTTP {e.code})") from e
    except AccessRefused:  # e.g. robots.txt redirected to an unregistered host: a definitive refusal
        raise
    except Exception as e:  # a bandwidth stop or a network failure: not a refusal; never cached, the run fails
        from pipeline import bandwidth
        if isinstance(e, bandwidth.BandwidthStop):
            raise
        raise RobotsUnavailable(f"{robots_url}: robots unavailable ({type(e).__name__}); try again later") from e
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
    if not robots_allows(url):
        raise AccessRefused(f"{url}: disallowed by {p.scheme}://{p.netloc}/robots.txt for the project User-Agent")
    if why := ai_agent_reasons(url):
        raise AccessRefused(f"{url}: refused by the AI-agent rule (H24, D-272): {'; '.join(why)}")
    if (delay := crawl_delay(url)) > MAX_CRAWL_DELAY_S:
        raise AccessRefused(f"{url}: robots Crawl-delay {delay:g} s is longer than a run can honour ({MAX_CRAWL_DELAY_S} s; H24, D-272)")
    return basis[0]


def is_robots_fetch(url: str) -> bool:
    """The only URL exempt from check(): exactly https://<host>/robots.txt with no query (reading a host's rules is how
    the check starts; a gate reads them before it registers the host). Nothing else on any host is exempt."""
    p = urlparse(url)
    if denied_reason(p.hostname):
        return False  # a denied host's robots.txt goes through check(), which refuses it
    return p.path == "/robots.txt" and not p.query and not p.params and not p.fragment and p.scheme == "https"
