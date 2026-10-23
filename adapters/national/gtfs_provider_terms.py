"""Each GTFS provider's own terms, read before its feed is fetched (D-241 as ruled by Paul; disclosed bug fix D-272).

What:   For every FTA weblink that passes the catalogue checks, the provider's own terms or licence for its GTFS data are
        looked up and read, and the feed is decided from them:
          - Start pages: the agency's website in FTA's NTD Reporter Agency Information (data.transportation.gov
            ccvf-fykn, field url) and the root of the feed's host when that host serves this agency only.
          - From each start page, links on the same site whose text or address names GTFS, developers, open data or
            transit data, or terms, licence, legal or disclaimer pages, are read (at most 6 per start page), and from
            a page about GTFS its terms or licence links (at most 3): one hop, no crawling.
          - Every page goes through pipeline.http, so the source guard applies (terms basis registered here for the
            lookup only, robots.txt, the AI-agent rule and Crawl-delay; H24); an AI reservation in the response
            (pipeline/citation_access.py ai_signals) makes the page unreadable.
        Decision (Paul 2026-10-22, D-278, verbatim: "Use D-241 as written. Skip a feed when the provider's own terms
        require a login, API key, click-through or developer/licence agreement, or bar redistribution or derived use.
        Where no provider terms exist, or terms exist without an explicit open statement but contain none of those bars,
        keep the feed on the FTA public-domain basis, recorded per feed, but only if the provider appears on FTA's list
        of NTD reporters; skip any that don't."):
          - skip when a page read says the data need an API key or token, a login or registration, a click-through
            (an agreement or acceptance tied to downloading or using the data) or a developer or licence agreement
            (data terms of use included), or bars redistribution, resale, modification or derived use (a site's
            terms that bar copying its content included; a non-commercial condition alone is not a D-278 bar); a
            key, login or agreement stated as not required, or a key or login asked only for real-time feeds, does
            not count; and skip when a licence or agreement page linked for the data was found but could not be read
            (its requirements are unknown);
          - otherwise keep: on the provider's open statement when one was read (public domain, CC BY, CC0, ODC-BY,
            PDDL, open data, freely available), else on the FTA public-domain basis (terms read without a bar, or no
            provider terms found); the NTD-reporter condition is applied by the adapter (gtfs_frequent_stops).
        Each feed's basis: the decisive page's URL, the SHA-256 of its visible text, the date read, the finding (with
        the matched words, at most 160 characters) and the GTFS and terms pages read with their hashes.
        Pages already read and archived by an earlier lookup (the release archive, PRIOR_LABELS) are reused, not
        fetched again; their date is the archive date.
Limits: Pattern matching on page text, not a lawyer's reading: a page can be misread either way; it errs towards
        skipping where a bar's words appear near the data. Pages behind scripts (text rendered in the browser) read as
        empty, so their terms count as not found. Share-alike licences are not a bar under D-278 (they allow
        redistribution and derived use).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import re
import threading
from urllib.parse import urljoin, urlparse

AGENCY_INFO_URL = "https://data.transportation.gov/resource/ccvf-fykn.json?$limit=50000&$select=ntd_id,agency_name,url"
AGENCY_INFO = "ntd_agency_info.json"
MAX_LINKS = 6  # per start page
MAX_TERMS_LINKS = 3  # per start page and per GTFS page
MAX_BYTES = 3 << 20
MAX_REDIRECTS = 3
READ_SECONDS = 90

# Link selection (text or address).
DATA_LINK = re.compile(r"gtfs|general transit feed|developer|open[\s_-]?data|transit[\s_-]?data|data[\s_-]?(feed|download)|schedule[\s_-]?data|app[\s_-]?(center|centre)", re.I)
TERMS_LINK = re.compile(r"terms|disclaimer|legal|(data|developer|open|gtfs)[\s_-]*licen[cs]|licen[cs]e[\s_-]*(agreement|terms)", re.I)
GTFS_PAGE = re.compile(r"\bgtfs\b|general transit feed|transit feed|schedule data", re.I)
# Developer pages are often not linked from a home page; these paths on the agency's own site are tried as well.
SITEMAP_PICK = re.compile(r"gtfs|developer|open[-_]?data|transit[-_]?data|data[-_]?feed", re.I)
SITEMAP_MAX = 4
PROBES = ["/developers", "/developer", "/gtfs", "/open-data", "/developer-resources", "/app-developers", "/data"]

# Findings. Each restriction or open pattern counts only within a window that names the data (WINDOW characters).
WINDOW = 200
DATA_CTX = re.compile(r"gtfs|general transit|transit (feed|data)|\bfeeds?\b|\bdata\b|datasets?|developer|download", re.I)
RESTRICT = [
    ("an API key or token is required", re.compile(r"\bapi[\s-]?keys?\b|\bapi tokens?\b|access tokens?|developer keys?|request (an? )?access", re.I)),
    ("a login or registration is required", re.compile(
        r"\b(must|need to|needs to|required to|requires?|required|please)\b[^.]{0,40}\b(register|log[\s-]?in|sign[\s-]?(up|in)|create an? (free )?account)|"
        r"\b(registration|login|log-in|an account|sign[\s-]?in)\s+(is\s+)?required|\bregister(ing)?\s+(your\s+)?(app|application)\b|developer registration|"
        r"\b(once|after|when|if)\s+you\s+(have\s+)?(register|sign[\s-]?up|log[\s-]?in|create an? account)|"
        r"\b(register|sign[\s-]?up)\s+(for|to\s+(get|obtain|receive|access))\b[^.]{0,40}\b(keys?|access|data|feeds?|developer account)", re.I)),
    ("a click-through or a developer or licence agreement applies", re.compile(
        r"licen[cs]e agreement|developer('?s)? (licen[cs]e )?agreement|data (use |sharing )?agreement|click[\s-]?through|"
        r"\b(gtfs|data|developer|feed|open data)\s+(terms of use|terms of service|terms and conditions|terms & conditions|licen[cs]e terms)|"
        r"\b(by|before|when|upon)\s+(downloading|using|accessing|obtaining)\b[^.]{0,80}\b(data|feeds?|gtfs|files?)\b[^.]{0,80}\b(agree|accept|consent|acknowledge|bound)|"
        r"\b(read and )?(agree|accept|consent)\s+(to\s+)?(the|this|these|our)\s+[^.]{0,40}(terms|licen[cs]e|agreement)|"
        r"\b(implies|constitutes|signifies)\s+(your\s+)?acceptance|\bsubject to\s+(the|our|these|a)\s+[^.]{0,30}(licen[cs]e|terms)|developer licen[cs]e\b", re.I)),
    ("redistribution or derived use is barred", re.compile(
        r"\b(you|users?|licensees?|recipients?|visitors?)\s+(may|shall|must|will|are|can) not\b[^.]{0,120}\b(redistribut|reproduc|resell|sell|modif|alter|copy|"
        r"distribut|derivativ|republish)|no[\s-]?deriv|noderivatives|\bby[\s-]nd\b|"
        r"(personal|internal|private|individual) use only|without (the )?(prior )?(express )?(written )?(permission|consent|authori[sz]ation)|"
        r"(reproduc|redistribut|resell|resale|copying|modif|deriv)\w*[^.]{0,80}\b(prohibited|not (permitted|allowed|authori[sz]ed))", re.I)),
]
ACCEPT = 2  # the click-through class: a cookie banner's "consent" or "accept" is not counted in it
# Explicit open statements only (a price, "free to download" or "available to the public", is not a licence).
OPEN = re.compile(r"public domain|creative commons (attribution|zero)(?![\s-]*(-|\b)(no|non|share))|\bcc[\s-]?by\b(?![\s-]*(-|\b)(sa|nc|nd))|\bcc0\b|\bodc[\s-]?by\b|"
                  r"\bpddl\b|open (data )?licen[cs]e|(is|are|as) open data|freely available|free(ly)? to use|without restrictions?|no restrictions", re.I)
NEGATION = re.compile(r"\b(not|no longer|never|isn'?t|aren'?t|non)\b[^.]{0,30}$", re.I)
# A requirement stated as absent ("no API key is required", "you do not need to register") is not a bar.
# The negation must govern the requirement itself: "no ... API key", "you do not need to register", "is not required"
# right after it; "cannot ... without an API key" or "no charge, but an API key is required" stay bars.
NEG_BEFORE = re.compile(r"\b(no|(do|does|did)(n'?t| not) need( to)?|not need( to)?|(do|does)(n'?t| not) have to|never need( to)?)"
                        r"(\s+[\w-]+){0,3}\s*$|\b(do|does|did)(n'?t| not)\s*$", re.I)
NEG_AFTER = re.compile(r"^\s*(is|are)?\s*(not|no longer)\s+(required|needed|necessary)\b", re.I)
# A key or login asked only for real-time feeds does not bind the static schedule feed fetched here.
REALTIME = re.compile(r"real[\s-]?time|gtfs[\s-]?rt\b|trip updates|vehicle positions", re.I)
STATIC = re.compile(r"\bstatic\b|schedule|\b(all|every|any|each)\b", re.I)  # or a sentence covering every feed


def visible_text(page: str) -> str:
    page = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", page)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def site(host: str) -> str:
    """Registrable part of a host, roughly: the last two labels, or three under a two-letter country code (ci.x.ca.us)."""
    labels = (host or "").lower().removeprefix("www.").split(".")
    return ".".join(labels[-3:] if len(labels) >= 3 and len(labels[-1]) == 2 else labels[-2:])


def links(page: str, base: str) -> list[tuple[str, str]]:
    out = []
    for m in re.finditer(r"""(?is)<a\b[^>]*?href\s*=\s*["']([^"'#]+)[^"']*["'][^>]*>(.*?)</a>""", page):
        u = urljoin(base, html.unescape(m.group(1)).strip())
        if urlparse(u).scheme in ("http", "https"):
            out.append((u.replace("http://", "https://", 1), re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()))
    return out


def _in_window(text: str, m: re.Match) -> bool:
    lo, hi = max(0, m.start() - WINDOW), min(len(text), m.end() + WINDOW)
    return bool(DATA_CTX.search(text[lo:m.start()]) or DATA_CTX.search(text[m.end():hi]) or DATA_CTX.search(m.group(0)))


def _scrub_patterns() -> list[re.Pattern]:
    """Words the Rules Gate keeps out of committed files (R5 emails, R12 restricted sources, R13 strategy words):
    a third party's page can hold them, so a recorded snippet shows '[...]' in their place."""
    global _SCRUB
    if _SCRUB is None:
        import yaml
        from pathlib import Path
        cfg = Path(__file__).resolve().parents[2] / "tools/rules/config.yaml"
        c = yaml.safe_load(cfg.read_text()) if cfg.exists() else {}
        global _RESTRICTED
        _RESTRICTED = [re.compile(x["pattern"], re.I) for x in c.get("restricted_patterns", [])]
        _SCRUB = [re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")] + _RESTRICTED
        _SCRUB += [re.compile(x, re.I) for x in c.get("strategy_patterns", [])]
    return _SCRUB


_SCRUB: list[re.Pattern] | None = None
_RESTRICTED: list[re.Pattern] = []


def scrub(s: str) -> str:
    for rx in _scrub_patterns():
        s = rx.sub("[...]", s)
    return s


def restricted_url(url: str) -> bool:
    """A URL naming a restricted source (R12) is not read by the lookup."""
    _scrub_patterns()
    return any(rx.search(url) for rx in _RESTRICTED)


def _snip(text: str, m: re.Match) -> str:
    return scrub(text[max(0, m.start() - 60):m.end() + 60].strip()[:160])


def _not_a_bar(text: str, m: re.Match, i: int) -> bool:
    """A key, login or agreement stated as not required; a key or login asked for real-time feeds only."""
    if i in (0, 1, ACCEPT) and (NEG_BEFORE.search(text[max(0, m.start() - 40):m.start()]) or NEG_AFTER.search(text[m.end():m.end() + 50])):
        return True
    lo, hi = text.rfind(".", 0, m.start()) + 1, text.find(".", m.end())
    ctx = text[lo:hi if hi >= 0 else len(text)]  # the sentence holding the requirement
    return i in (0, 1) and bool(REALTIME.search(ctx)) and not STATIC.search(ctx)


def findings(text: str, terms_page: bool = False) -> tuple[list[tuple[str, str]], list[str]]:
    """(restrictions as (reason, words), open statements as words) found in a page's text, each within a data window.
    On a terms page (it governs the site, the feed files on it included) a key requirement, a bar on redistribution or
    derived use, or a share-alike licence counts anywhere; a login or an accept step only within a data window. A
    cookie banner's consent does not count; an open statement after a negation ("not in the public domain") does not."""
    bad = []
    for i, (why, pat) in enumerate(RESTRICT):
        anywhere = terms_page and i not in (1, ACCEPT)
        m = next((m for m in pat.finditer(text) if (anywhere or _in_window(text, m)) and not _not_a_bar(text, m, i)
                  and not (i == ACCEPT and re.search(r"cookie", text[max(0, m.start() - 80):m.end() + 80], re.I))), None)
        if m:
            bad.append((why, _snip(text, m)))
    good = [_snip(text, m) for m in OPEN.finditer(text) if _in_window(text, m) and not NEGATION.search(text[max(0, m.start() - 40):m.start()])][:1]
    return bad, good


def decide(pages: list[dict], unread_terms: list[str] | None = None) -> dict:
    """D-278 decision for one feed from the pages read: {'result': kept|skipped, 'basis', 'finding', 'terms_url',
    'terms_sha256', 'read_on', 'pages_read'}. pages: [{'url', 'text', 'kind': 'gtfs'|'terms'|'start'|'other',
    'read_on'?}] (unreadable pages are not listed); unread_terms: terms or licence links found but not read. Bars are
    looked for on every page read; an open statement counts on a GTFS page or a terms page that names GTFS."""
    relevant = [p for p in pages if p["kind"] in ("gtfs", "terms")]
    read = [{"url": p["url"], "sha256": _sha(p["text"])} for p in relevant]
    for p in pages:
        bad, _ = findings(p["text"], p["kind"] == "terms")
        if bad:
            return _rec("skipped", "provider terms bar", f"{bad[0][0]}: \"{bad[0][1]}\"", p, read)
    agreements = [u for u in (unread_terms or []) if re.search(r"licen[cs]|agreement", u.split(": ", 1)[0], re.I)]
    if agreements:
        return _rec("skipped", "provider terms bar", f"a licence or agreement page for the data could not be read ({scrub(agreements[0][:120])})", None, read)
    for p in relevant:
        _, good = findings(p["text"])
        if good and (p["kind"] == "gtfs" or GTFS_PAGE.search(p["text"])):
            return _rec("kept", "provider open statement", f"open statement: \"{good[0]}\"", p, read)
    if relevant:
        return _rec("kept", "FTA public-domain basis", "provider terms read: no explicit open statement and none of the D-278 bars", relevant[0], read)
    return _rec("kept", "FTA public-domain basis", "no provider terms found", None, read)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _rec(result: str, basis: str, finding: str, page: dict | None, read: list[dict]) -> dict:
    return {"result": result, "basis": basis, "finding": finding, "terms_url": page["url"] if page else None,
            "terms_sha256": _sha(page["text"]) if page else None,
            "read_on": (page.get("read_on") if page else None) or dt.date.today().isoformat(), "pages_read": read}


def _read_capped(r) -> bytes:
    """At most MAX_BYTES, within READ_SECONDS in all: a server that trickles a page cannot hold a download slot."""
    import time
    parts, n, t0 = [], 0, time.monotonic()
    while n < MAX_BYTES:
        if time.monotonic() - t0 > READ_SECONDS:
            raise TimeoutError(f"page not read within {READ_SECONDS} s")
        chunk = r.read(min(1 << 16, MAX_BYTES - n))
        if not chunk:
            break
        parts.append(chunk)
        n += len(chunk)
    return b"".join(parts)


PRIOR_LABELS = ("gtfs_frequent_stops", "adapters.national.gtfs_provider_terms")  # release-archive labels of earlier lookups


def archive_name(url: str) -> str:
    """The name pipeline.release_archive.on_fetch gives a page fetched from url."""
    u = urlparse(url)
    name = (u.netloc + u.path).rstrip("/") or u.netloc
    if u.path.endswith("/") or not u.path:
        name += "__index"
    if u.query:
        name += "__" + hashlib.sha256(url.encode()).hexdigest()[:12]
    return name


def prior_pages(root, labels=PRIOR_LABELS) -> dict[str, tuple[object, str]]:
    """archive name -> (file, date read) of the pages earlier lookups read and archived (the newest copy of each)."""
    from pathlib import Path
    out: dict[str, tuple[object, str]] = {}
    for label in labels:
        base = Path(root) / label
        if not base.is_dir():
            continue
        for d in sorted(x for x in base.iterdir() if x.is_dir() and "unknown" not in x.name):  # date, then same-day later copies
            for f in d.rglob("*"):
                if f.is_file():
                    name = str(f.relative_to(d))
                    if name not in out or d.name[:10] >= out[name][1]:
                        out[name] = (f, d.name[:10])
    return out


def _variants(url: str) -> list[str]:
    u = urlparse(url)
    host = u.netloc
    other = host[4:] if host.startswith("www.") else "www." + host
    path = u.path or "/"
    paths = [path, path.rstrip("/") or "/", path if path.endswith("/") else path + "/"]
    q = ("?" + u.query) if u.query else ""
    return list(dict.fromkeys(f"https://{h}{pp}{q}" for h in (host, other) for pp in paths))


class Reader:
    """Reads pages through pipeline.http (source guard, bandwidth limits, release archive); one read per URL per run.
    A page an earlier lookup read and archived (prior) is reused, not fetched again."""

    def __init__(self, basis: str, prior: dict | None = None) -> None:
        self.basis, self.cache, self.errors, self.final, self.lock = basis, {}, {}, {}, threading.Lock()
        self.prior, self.read_on, self.reused = prior or {}, {}, 0
        self.registered: set[str] = set()

    def _register(self, url: str) -> None:
        from pipeline import source_access
        h = (urlparse(url).hostname or "").lower()
        bare = h.removeprefix("www.")
        hosts = {h, bare, "www." + bare}
        with self.lock:
            new = hosts - self.registered - set(source_access.registry())  # a host with its own basis keeps it
            self.registered |= new
        if new:
            source_access.register_gated(new, self.basis)

    def close(self) -> None:
        """Withdraw the lookup's terms basis: the hosts read for terms are not open to any later fetch in the run."""
        from pipeline import source_access
        source_access.unregister_gated(self.registered)
        self.registered = set()

    def read(self, url: str, xml: bool = False) -> tuple[str, str] | None:
        """(html, visible text) or None when refused, unreadable, not a page (with xml=True: not XML), or AI-reserved."""
        with self.lock:
            if url in self.cache:
                return self.cache[url]
        if restricted_url(url):
            self.errors[url] = "names a restricted source (Rules Gate R12): not read"
            return None
        for cand in _variants(url) if self.prior else []:
            hit = self.prior.get(archive_name(cand))
            if hit is None:
                continue
            body = hit[0].read_bytes()
            if body[:4] in (b"PK\x03\x04", b"%PDF") or b"\x00" in body[:2048]:
                continue  # not a page
            head = body[:2000].lstrip().lower()
            if xml != (head.startswith(b"<?xml") or b"<urlset" in head or b"<sitemapindex" in head):
                continue
            page = body.decode("utf-8", "replace")
            with self.lock:
                self.cache[url], self.final[url], self.read_on[url] = (page, visible_text(page)), cand, hit[1]
                self.reused += 1
            return self.cache[url]
        out = None
        try:
            import urllib.error
            from pipeline import bandwidth, http, release_archive
            from pipeline.citation_access import ai_signals
            target = url
            for _hop in range(MAX_REDIRECTS + 1):  # redirects followed here, so a target host is registered (and checked) first
                self._register(target)
                try:
                    with http.open_url(target, timeout=30, follow_redirects=False) as r:
                        ctype = (r.headers.get("Content-Type") or "").lower()
                        body = _read_capped(r)
                        sig = ai_signals(r.headers, body)
                    break
                except urllib.error.HTTPError as e:
                    loc = e.headers.get("Location") if e.headers else None
                    if e.code not in (301, 302, 303, 307, 308) or not loc:
                        raise
                    target = re.sub(r"(?i)^http://", "https://", urljoin(target, loc))
            else:
                raise RuntimeError(f"more than {MAX_REDIRECTS} redirects")
            if (("xml" in ctype) if xml else ("html" in ctype or "text/plain" in ctype)) and not sig:
                release_archive.on_fetch(target, body, bandwidth.current_source())  # the page as read, dated
                page = body.decode("utf-8", "replace")
                out = (page, visible_text(page))
                with self.lock:
                    self.final[url] = target  # the URL whose text was read (after redirects): recorded and links resolved against it
            else:
                self.errors[url] = f"AI reservation: {sig[0]}" if sig else f"not a page ({ctype or 'no type'})"
        except Exception as exc:  # noqa: BLE001 — a refusal or failure leaves the page unread
            from pipeline import bandwidth
            if isinstance(exc, bandwidth.BandwidthStop):
                raise
            out = None
            self.errors[url] = str(exc)[:200]
        with self.lock:
            self.cache[url] = out
        return out


def _rank_terms(urls_texts: list[tuple[str, str]]) -> list[str]:
    """Terms links, licence pages first, then terms of use, then legal or disclaimer pages."""
    def rank(ut):
        x = (ut[1] + " " + urlparse(ut[0]).path).lower()
        return 0 if re.search(r"licen[cs]", x) else 1 if "terms" in x else 2
    return list(dict.fromkeys(u for u, _ in sorted(urls_texts, key=rank)))


def lookup(reader: Reader, starts: list[str], unread_terms: list[str] | None = None) -> list[dict]:
    """Pages read for one provider: start pages, then same-site data and terms links (one hop), then terms links of
    the GTFS pages found. Terms links that could not be read are appended to unread_terms."""
    pages, seen = [], set()
    unread = unread_terms if unread_terms is not None else []

    def add(url: str, kind: str):
        """kind: 'start', 'data' (a data link) or 'terms'. A start or data page about GTFS is a 'gtfs' page; a data page
        that is not about GTFS is 'other' (not used for the decision); a start page that is not is 'start'."""
        if url in seen:
            return None
        seen.add(url)
        asked = url
        got = reader.read(url)
        if got is None:
            if kind == "terms":
                unread.append(f"{url}: {reader.errors.get(url, 'unread')}")
            return None
        url = reader.final.get(url, url)
        if kind != "terms":
            about = re.search(r"\bgtfs\b|general transit feed", got[1], re.I) if kind == "start" else GTFS_PAGE.search(got[1])
            kind = "gtfs" if about else ("start" if kind == "start" else "other")
        pages.append({"url": url, "text": got[1], "kind": kind, "html": got[0], "read_on": reader.read_on.get(asked)})
        return got, url

    for s in starts:
        res = add(s, "start")
        if res is None:
            continue
        got, s = res
        own = site(urlparse(s).hostname)
        cand = [(u, t) for u, t in links(got[0], s) if site(urlparse(u).hostname) == own and u != s]
        cand += [(u, "data") for u in sitemap_pages(reader, s)]
        cand += [(f"https://{urlparse(s).hostname}{q}", "data") for q in PROBES]
        is_terms = lambda u, t: bool(TERMS_LINK.search(t) or TERMS_LINK.search(urlparse(u).path))  # noqa: E731
        terms = _rank_terms([(u, t) for u, t in cand if is_terms(u, t)])[:MAX_TERMS_LINKS]
        probes = [u for u, t in cand[-len(PROBES):]]
        data = [u for u, t in cand if (DATA_LINK.search(t) or DATA_LINK.search(urlparse(u).path)) and not is_terms(u, t)]
        data = [u for u in dict.fromkeys(data) if u not in probes][:MAX_LINKS] + probes
        for u in terms:  # a link that names terms or a licence is read as a terms page, whatever else it names
            add(u, "terms")
        for u in data:
            add(u, "data")
    for p in [p for p in pages if p["kind"] == "gtfs"]:
        own = site(urlparse(p["url"]).hostname)
        more = [(u, t) for u, t in links(p["html"], p["url"]) if site(urlparse(u).hostname) == own and (TERMS_LINK.search(t) or TERMS_LINK.search(urlparse(u).path))]
        for u in _rank_terms(more)[:MAX_TERMS_LINKS]:
            add(u, "terms")
    for p in pages:
        p.pop("html", None)
    return pages


def sitemap_pages(reader: Reader, start: str) -> list[str]:
    """Pages about GTFS, developers or open data listed in the site's sitemap (the robots Sitemap lines, else
    /sitemap.xml; an index's first 4 child sitemaps): a published index of the site's pages, read instead of crawling."""
    from pipeline import source_access
    host = urlparse(start).hostname
    rp = source_access._ROBOTS.get(f"https://{host}")
    maps = [m for m in ((rp.site_maps() if hasattr(rp, "site_maps") else None) or []) if urlparse(m).hostname and site(urlparse(m).hostname) == site(host)]
    maps = [re.sub(r"(?i)^http://", "https://", m) for m in maps][:2] or [f"https://{host}/sitemap.xml"]
    locs: list[str] = []
    for m in maps:
        got = reader.read(m, xml=True)
        if got is None:
            continue
        found = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", got[0])
        if "<sitemapindex" in got[0]:
            for child in found[:4]:
                sub = reader.read(re.sub(r"(?i)^http://", "https://", html.unescape(child)), xml=True)
                locs += re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sub[0]) if sub else []
        else:
            locs += found
    out = [re.sub(r"(?i)^http://", "https://", html.unescape(u)) for u in locs]
    return list(dict.fromkeys(u for u in out if urlparse(u).hostname and site(urlparse(u).hostname) == site(host)
                              and SITEMAP_PICK.search(urlparse(u).path)))[:SITEMAP_MAX]


def start_pages(agency_url: str | None, feed_url: str, single_agency_host: bool) -> list[str]:
    """The agency's site from FTA's record, and the feed host's root when the host serves this agency only and is on the
    agency's own site (or FTA records no site): a vendor's home page is not the provider's terms."""
    out = []
    if agency_url:
        u = agency_url.strip()
        u = u if re.match(r"(?i)https?://", u) else "https://" + u
        out.append(re.sub(r"(?i)^http://", "https://", u))
    feed_host = urlparse(feed_url).hostname or ""
    if single_agency_host and (not out or site(feed_host) == site(urlparse(out[0]).hostname or "")):
        out.append(f"https://{urlparse(feed_url).hostname}/")
    return list(dict.fromkeys(out))
