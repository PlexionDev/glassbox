"""Terms and robots checks for law sources, run before any download (LAW-MOTOR-BUILD.md §2, §3b).

What:   robots_check(source) fetches the host's robots.txt and decides, for the project User-Agent, whether each URL
        may be fetched (urllib.robotparser; a 404 = no rules; any other failure or an HTML page = unreadable, stop). terms_check(source) fetches the terms page,
        reduces it to the text between the source's terms_anchor and terms_end, and compares its SHA-256 with the hash
        recorded when the terms were reviewed (pipeline/law/sources.json); a change stops the run until someone
        re-reads the terms. Gate.download() refuses any URL whose host is not the source's, that robots disallow, or
        whose source has not passed both checks in this run; requests to a host are at least 1 s apart and
        redirects are refused.
Why:    Automated acquisition only, from sources whose terms allow it; terms checked per source before any download
        and recorded in provenance.
Inputs: one source entry of sources.json. Output: dicts recorded in the snapshot's provenance.json.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import html
import re
import time
import urllib.error
import urllib.parse
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlparse

from pipeline import http


def visible_text(page: str) -> str:
    """Page text without scripts, styles and tags, whitespace collapsed."""
    page = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", page)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page))).strip()


def terms_excerpt(page: str, anchor: str, end: str) -> str:
    """The reviewed part of a terms page: from `anchor` up to (not including) `end`; with both empty (a source
    marked terms_whole_page, L8), the page's whole visible text, so any change stops the run for a re-review."""
    text = visible_text(page)
    if anchor == "" and end == "":
        return text
    i = text.find(anchor)
    if i < 0:
        raise ValueError(f"terms page no longer contains {anchor!r}")
    j = text.find(end, i)
    return text[i:j if j > 0 else len(text)].strip()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def parse_robots(text: str | None) -> urllib.robotparser.RobotFileParser:
    rp = urllib.robotparser.RobotFileParser()
    rp.parse((text or "").splitlines())
    return rp


def robots_allows(rp: urllib.robotparser.RobotFileParser, url: str) -> bool:
    return rp.can_fetch(http.USER_AGENT, url)


# The AI-agent rule (coordinator, 2026-10-18; D-198), enforced by Gate.allowed for every download: this corpus is
# gathered by an AI-directed pipeline, so a URL is refused when the host's robots.txt disallows it for any AI agent or
# AI crawler named below, or the robots file signals ai-train=no or ai-input=no, even if the project's own
# User-Agent is not named.
AI_AGENT_NAMES = ["ClaudeBot", "Claude-User", "Claude-SearchBot", "Claude-Web", "anthropic-ai", "ChatGPT-User", "GPTBot", "OAI-SearchBot", "CCBot",
                  "Google-Extended", "PerplexityBot", "Perplexity-User", "Bytespider", "Applebot-Extended", "cohere-ai", "Meta-ExternalAgent",
                  "Meta-ExternalFetcher", "FacebookBot", "Amazonbot", "MistralAI-User", "YouBot", "Diffbot", "AI2Bot"]
CONTENT_SIGNAL_NO = re.compile(r"^content-signal:.*\b(ai-train|ai-input)\s*=\s*no\b", re.I | re.M)


def ai_agent_block(robots_txt: str, urls: list[str]) -> list[str]:
    """Reasons the AI-agent rule blocks these URLs on one host (empty = not blocked)."""
    rp = parse_robots(robots_txt)
    out = []
    for agent in AI_AGENT_NAMES:
        bad = [u for u in urls if not rp.can_fetch(agent, u)]
        if bad:
            out.append(f"robots disallow {agent} for {len(bad)} of {len(urls)} needed paths (e.g. {urlparse(bad[0]).path})")
    for m in CONTENT_SIGNAL_NO.finditer(robots_txt):
        out.append(f"robots content signal '{m.group(0).strip()[:80]}'")
    return out


class TermsChanged(RuntimeError):
    pass


class TermsUnreadable(TermsChanged):
    """The terms page could not be read (an HTTP error, an empty page, or the reviewed passage gone): the source is
    then limited, as for changed terms (D-201), not merely failed; a network fault (no response) stays a failure."""


# AI signals outside robots.txt (D-201): a response header or a page's robots meta tag that reserves the content from
# AI or text-and-data mining refuses the download under the AI-agent rule.
AI_HEADER_NO = re.compile(r"\b(noai|noimageai)\b", re.I)
AI_META_NO = re.compile(r"<meta\b(?=[^>]*\bname=[\"'](?:robots|[a-z-]*bot)[\"'])(?=[^>]*\bcontent=[\"'][^\"']*\b(noai|noimageai)\b)[^>]*>", re.I)


def ai_signals(headers, body: bytes) -> list[str]:
    """AI or text-and-data-mining reservations in a response (empty = none): X-Robots-Tag noai/noimageai, a TDMRep
    'tdm-reservation: 1' header, or a robots meta tag with noai in an HTML page."""
    out = []
    tags = (headers.get_all("X-Robots-Tag") if headers is not None and hasattr(headers, "get_all") else [headers.get("X-Robots-Tag")] if headers else []) or []
    tag = ", ".join(t for t in tags if t)
    if AI_HEADER_NO.search(tag):
        out.append(f"X-Robots-Tag '{tag[:80]}'")
    if headers and (headers.get("tdm-reservation") or "").strip() == "1":
        out.append("TDMRep header tdm-reservation: 1")
    head = body[:20000].decode("utf-8", "replace")
    if (m := AI_META_NO.search(head)):
        out.append(f"robots meta tag '{m.group(0)[:80]}'")
    return out


RETRY_AFTER_MAX_S = 300  # the longest Retry-After the pipeline waits out; a longer one gives up on the request


class RetryTooLong(RuntimeError):
    pass


def retry_after(headers, default: float) -> float:
    """Seconds to wait before a retry: the server's Retry-After (seconds, or an HTTP date) when it gives one, else the
    default backoff. A Retry-After beyond RETRY_AFTER_MAX_S raises RetryTooLong: the request is given up, not retried
    early."""
    v = (headers.get("Retry-After") if headers else None) or ""
    v = v.strip()
    secs = None
    if v.isdigit():
        secs = float(v)
    else:
        try:
            secs = max(0.0, (email.utils.parsedate_to_datetime(v) - dt.datetime.now(dt.timezone.utc)).total_seconds())
        except (TypeError, ValueError):
            return default
    if secs > RETRY_AFTER_MAX_S:
        raise RetryTooLong(f"the server asks to wait {secs:.0f} s (Retry-After), more than {RETRY_AFTER_MAX_S} s; request given up")
    return secs


MIN_INTERVAL_S = 1.0  # between any two requests to one host (robots, terms, pages, files)


class Gate:
    """Per-run access state: a source's URLs may be downloaded only after its robots and terms checks pass. Every
    request is spaced at least MIN_INTERVAL_S from the last one to the same host, and redirects are not followed
    (a redirect to another host would skip the host and robots checks)."""

    def __init__(self) -> None:
        self.robots: dict[str, urllib.robotparser.RobotFileParser] = {}  # by host
        self.robots_text: dict[str, str] = {}  # the rules as read, by host (quoted in provenance)
        self.cleared: dict[str, dict] = {}
        self._last: dict[str, float] = {}
        # The robots and terms files as read, byte for byte, for the snapshot's raw/ folder (D-201): name -> bytes.
        self.access_files: dict[str, bytes] = {}
        self.last_headers = None  # headers of the last response (AI signals, Retry-After)

    def _wait(self, url: str) -> None:
        host = urlparse(url).netloc
        rp = self.robots.get(host)
        delay = max(MIN_INTERVAL_S, float((rp.crawl_delay(http.USER_AGENT) if rp else None) or 0))
        gap = delay - (time.monotonic() - self._last.get(host, -1e9))
        if gap > 0:
            time.sleep(gap)
        self._last[host] = time.monotonic()

    def _get(self, url: str, fetch) -> bytes:
        self._wait(url)  # waits out the host's own Crawl-delay before every request
        self.last_headers = None
        if fetch is not None:
            return fetch(url)
        from pipeline import source_access
        # D-444: this gate waits each host's Crawl-delay itself (_wait), so a long one (Arizona's 120 s) is honoured,
        # not refused, up to source_access.MAX_HONOURED_CRAWL_DELAY_S
        with source_access.honour_long_crawl_delay(), http.open_url(url, timeout=120, follow_redirects=False) as r:
            self.last_headers = r.headers
            return r.read()

    def archive(self, raw: Path, src: dict) -> list[dict]:
        """Write one source's robots and terms files, as read in this run, into raw/_access/ byte for byte (D-201);
        their entries for the provenance file."""
        out = []
        mine = {f"_access/{h}_robots.txt" for h in src["hosts"]} | {f"_access/{src['id']}_terms.html"}
        for name, body in sorted((k, v) for k, v in self.access_files.items() if k in mine):
            dest = raw / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            out.append({"path": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
        return out

    def read_robots(self, host: str, fetch=None) -> str:
        """A host's robots.txt text ('' for a 404). One redirect is followed only to the same https host (some
        servers redirect /robots.txt to /robots.txt/); anything else, or an HTML page, leaves the rules unreadable."""
        url = f"https://{host}/robots.txt"
        for hop in range(2):
            try:
                raw = self._get(url, fetch)
                self.access_files[f"_access/{host}_robots.txt"] = raw
                txt = raw.decode("utf-8", "replace")
                break
            except urllib.error.HTTPError as exc:
                loc = exc.headers.get("Location") if exc.headers else None
                if exc.code in (301, 302, 307, 308) and hop == 0 and loc:
                    nxt = urllib.parse.urljoin(url, loc)
                    if urlparse(nxt).scheme == "https" and urlparse(nxt).netloc == host:
                        url = nxt
                        continue
                if exc.code != 404:
                    raise RuntimeError(f"{url}: HTTP {exc.code}; robots rules unreadable, nothing downloaded") from exc
                txt = ""
                break
        if "<html" in txt[:2000].lower():
            raise RuntimeError(f"{url}: an HTML page, not robots rules; unreadable, nothing downloaded")
        return txt

    def check(self, src: dict, fetch=None) -> dict:
        """The source's hosts are registered with the download guard (pipeline/source_access.py, D-217) while this
        gate's own checks run, and stay registered only if they pass."""
        from pipeline import source_access
        if src.get("access") == "automated":
            source_access.register_gated(src["hosts"], f"{src['id']} (law corpus gate: terms excerpt and robots checked by its own gate)")
        try:
            return self._check_inner(src, fetch)
        except BaseException:
            source_access.unregister_gated(src.get("hosts", []))
            raise

    def _check_inner(self, src: dict, fetch=None) -> dict:
        """Run both checks for one automated source; returns the provenance entry. Raises TermsChanged, or
        RuntimeError when robots.txt cannot be read (anything but a file or a 404)."""
        if src["access"] != "automated":
            raise ValueError(f"{src['id']}: access is {src['access']}, nothing may be downloaded")
        for u in [src["robots_url"]] + ([src["terms_url"]] if src["terms_url"] != "none" else []):
            if urlparse(u).scheme != "https" or urlparse(u).netloc not in src["hosts"]:
                raise PermissionError(f"{src['id']}: {u} is not on the source's hosts {src['hosts']}")
        robots_sha = {}
        for host in src["hosts"]:  # every host the source is reached on has its own robots rules
            robots_txt = self.read_robots(host, fetch)
            self.robots_text[host] = robots_txt
            self.robots[host] = parse_robots(robots_txt)
            robots_sha[host] = sha256_text(robots_txt)
        whole = None
        if src["terms_url"] == "none":  # no terms page exists; the review is recorded in sources.json
            got = None
        else:
            try:
                body = self._get(src["terms_url"], fetch)
            except urllib.error.HTTPError as exc:  # the server answered, but not with the terms: unreadable
                raise TermsUnreadable(f"{src['id']}: terms at {src['terms_url']} unreadable (HTTP {exc.code}); the source is limited until they are re-read") from exc
            self.access_files[f"_access/{src['id']}_terms.html"] = body
            page = body.decode("utf-8", "replace")
            try:
                excerpt = terms_excerpt(page, src["terms_anchor"], src["terms_end"])
            except ValueError as exc:
                raise TermsUnreadable(f"{src['id']}: terms at {src['terms_url']} unreadable ({exc}); the source is limited until they are re-read") from exc
            if not excerpt:
                raise TermsUnreadable(f"{src['id']}: terms at {src['terms_url']} unreadable (no text); the source is limited until they are re-read")
            got = sha256_text(excerpt)
            whole = sha256_text(visible_text(page))
            if got != src["terms_page_sha256"]:
                raise TermsChanged(f"{src['id']}: terms at {src['terms_url']} changed since review on {src['terms_checked']} "
                                   f"(excerpt SHA-256 {got[:12]} vs {src['terms_page_sha256'][:12]}); re-read them and update pipeline/law/sources.json")
        entry = {"id": src["id"], "access": "automated", "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                 "robots_url": src["robots_url"], "robots_sha256": robots_sha[urlparse(src["robots_url"]).netloc], "robots_sha256_by_host": robots_sha,
                 "robots_result": src["robots_result"], "terms_url": src["terms_url"], "terms_checked": src["terms_checked"],
                 "terms_page_sha256": got, "terms_unchanged": "no_terms_page" if got is None else got == src.get("terms_page_sha256"),
                 **({"terms_whole_page_sha256": whole} if whole else {})}
        self.cleared[src["id"]] = {"src": src, "entry": entry}
        return entry

    def allowed(self, src_id: str, url: str) -> None:
        if src_id not in self.cleared:
            raise PermissionError(f"{src_id}: terms and robots not checked in this run")
        src = self.cleared[src_id]["src"]
        host = urlparse(url).netloc
        if urlparse(url).scheme != "https" or host not in src["hosts"]:
            raise PermissionError(f"{url}: host {host} is not one of {src_id}'s hosts {src['hosts']}")
        if host not in self.robots:
            raise PermissionError(f"{url}: robots.txt of {host} not checked in this run")
        if not robots_allows(self.robots[host], url):
            raise PermissionError(f"{url}: disallowed by robots.txt for the project User-Agent")
        if host not in self.robots_text:  # fail closed: the AI-agent rule needs the rules as read
            raise PermissionError(f"{url}: robots text of {host} not kept in this run")
        if block := ai_agent_block(self.robots_text[host], [url]):
            raise PermissionError(f"{url}: AI-agent rule: {'; '.join(block)}")

    def download(self, src_id: str, url: str, dest: Path, retries: int = 3) -> dict:
        body = self.fetch(src_id, url, retries)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(body)
        tmp.replace(dest)  # never a truncated file under the final name
        rec = {"source_id": src_id, "url": url, "path": dest.name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
               "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        from pipeline import release_archive  # the bytes as fetched, dated, never overwritten (Paul, 2026-10-21)
        release_archive.record(src_id, dest.name, data=body, url=url, downloaded_at=rec["retrieved_at"], expect_sha256=rec["sha256"])
        return rec

    def fetch(self, src_id: str, url: str, retries: int = 3, getter=None) -> bytes:
        self.allowed(src_id, url)
        for attempt in range(retries + 1):
            wait = 2 ** attempt * 2
            try:
                body = self._get(url, getter)
                if sig := ai_signals(self.last_headers, body):  # AI signals beyond robots.txt (D-201)
                    raise PermissionError(f"{url}: AI-agent rule: {'; '.join(sig)}")
                return body
            except urllib.error.HTTPError as exc:
                if exc.code in (301, 302, 303, 307, 308):
                    raise PermissionError(f"{url}: redirected to {exc.headers.get('Location')}; not followed") from exc
                if exc.code not in (429, 500, 502, 503, 504) or attempt == retries:
                    raise RuntimeError(f"{url}: HTTP {exc.code}") from exc
                try:
                    wait = retry_after(exc.headers, wait)  # the server's Retry-After, when it gives one (D-201)
                except RetryTooLong as too_long:
                    raise RuntimeError(f"{url}: HTTP {exc.code}; {too_long}") from exc
            except (urllib.error.URLError, TimeoutError, ConnectionResetError) as exc:
                if attempt == retries:
                    raise RuntimeError(f"{url}: {exc}") from exc
            time.sleep(wait)
        raise AssertionError("unreachable")
