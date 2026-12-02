"""Terms reads for the statute register's hosts (D-444).

What:   For each host the statute register cites that has no recorded terms basis, reads its robots rules and its terms
        (or legal, disclaimer, policy) pages through pipeline.source_access.check() and pipeline.http (project
        User-Agent, robots, the AI-agent rule, Crawl-delay). The host is registered with register_gated() on the D-444
        review basis for these reads only. Each read is recorded (URL, UTC time, bytes, SHA-256, the guard's verdict)
        in validation/provenance_terms_evidence.json; the page text is kept in outputs/terms_review/ (git-ignored) for the
        reading, which is written by hand into validation/provenance_access_replay.json (terms) and, for a host that
        passes, pipeline/access_extra.yaml.
Why:    A host's terms must be read and recorded before anything from it is kept (D-217, M4); a refusal is recorded and
        never worked around.
Usage:  uv run --frozen python -m pipeline.law.terms_review --discover <host>        (its home page's legal links)
        uv run --frozen python -m pipeline.law.terms_review --read <host> <url> ...  (read and record pages)
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "validation/provenance_terms_evidence.json"
TEXTS = ROOT / "outputs/terms_review"
BASIS = "D-444 statute register terms review: robots, home page and terms pages only"
LEGAL = re.compile(r"terms|disclaim|polic|copyright|legal|privacy|conditions|notice|accessib|use-of|usage", re.I)


def _register(host: str) -> None:
    from pipeline import source_access
    source_access.register_gated([host], BASIS)


def _fetch(url: str) -> tuple[str, bytes | None, str]:
    from pipeline import source_access
    from pipeline.http import fetch_bytes
    os.environ.setdefault("GLASSBOX_ARCHIVE", "0")  # terms pages are read, not data: nothing enters the release archive
    try:
        source_access.check(url)
    except source_access.AccessRefused as e:
        return "refused", None, str(e)
    try:
        return "read", fetch_bytes(url, timeout=60), ""
    except Exception as e:  # an HTTP error or a network failure is recorded, not retried
        return "error", None, f"{type(e).__name__}: {e}"


def visible(body: bytes) -> str:
    t = body.decode("utf-8", "replace")
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def record(host: str, url: str, verdict: str, body: bytes | None, why: str) -> dict:
    rec = {"host": host, "url": url, "read_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "verdict": verdict,
           **({"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "text_sha256": hashlib.sha256(visible(body).encode()).hexdigest()} if body else {}),
           **({"why": why} if why else {})}
    doc = json.loads(OUT.read_text()) if OUT.exists() else {"decision": "D-444", "what": __doc__.split("\n\n")[0].strip(), "reads": []}
    doc["reads"] = [r for r in doc["reads"] if r["url"] != url] + [rec]
    doc["reads"].sort(key=lambda r: (r["host"], r["url"]))
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    if body:
        TEXTS.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("://", 1)[-1])[:150]
        (TEXTS / f"{name}.txt").write_text(visible(body) + "\n")
    return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--discover")
    ap.add_argument("--read", nargs="+")
    a = ap.parse_args()
    if a.discover:
        host = a.discover
        _register(host)
        url = f"https://{host}/"
        v, body, why = _fetch(url)
        print(json.dumps(record(host, url, v, body, why)))
        if body:
            seen = set()
            for href, label in re.findall(r'(?is)<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', body.decode("utf-8", "replace")):
                txt = re.sub(r"(?s)<[^>]+>", " ", label).strip()
                full = urljoin(url, html.unescape(href))
                if (LEGAL.search(href) or LEGAL.search(txt)) and full not in seen:
                    seen.add(full)
                    print(f"  {txt[:60]!r} -> {full}")
    if a.read:
        host, *urls = a.read
        _register(host)
        for u in urls:
            if urlparse(u).hostname != host:  # the host's terms live on its organisation's portal (e.g. pa.gov, georgia.gov)
                _register(urlparse(u).hostname or "")
            v, body, why = _fetch(u)
            print(json.dumps(record(host, u, v, body, why)))


if __name__ == "__main__":
    main()
