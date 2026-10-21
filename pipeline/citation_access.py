"""Terms, robots and AI-agent checks for the lens register's citation check (D-237 amendment).

What:   A copy of the parts of the law corpus's gate (the law package's access module, D-186, D-198, D-201) that the
        citation check needs: page text, the reviewed terms excerpt and its hash, robots rules read per host (a 404 =
        no rules; anything else unreadable stops), the AI-agent rule (robots rules for AI agents, content signals) and
        AI signals in responses, and requests spaced at least 1 s apart per host with redirects refused. Kept as a
        separate copy, as pipeline/sentiment/access.py is, because the law package's contract forbids other pipeline
        code from importing it. Every request goes through pipeline.http (the download guard and bandwidth limits).
"""

from __future__ import annotations

import hashlib
import html
import re
import time
import urllib.error
import urllib.parse
import urllib.robotparser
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
        self._wait(url)
        self.last_headers = None
        if fetch is not None:
            return fetch(url)
        with http.open_url(url, timeout=120, follow_redirects=False) as r:
            self.last_headers = r.headers
            return r.read()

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
