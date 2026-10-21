"""Lending-guide citation check (D-237 amendment; Paul 2026-10-20, ruling 4).

What:   For each check in pipeline/citation_checks.json, read the publisher's page through pipeline/citation_access.py's Gate (a copy of the law corpus gate's checks)
        (robots rules, the AI-agent rule and AI signals; the download guard in pipeline/source_access.py on every
        request) after that source's terms are read and match the reviewed excerpt. The page text must match every
        recorded pattern; the record (URL, date, page SHA-256, the patterns matched, the short quote where the terms
        allow one) is written to validation/citation_checks.json. Pages are read in memory and never stored.
        A source marked not_used (its terms bar this use) is never fetched, not even its terms or robots pages; its
        terms review is by hand and recorded in the config.
Why:    The lens thresholds that rest on lender and agency guides cite the guide's own page, checked by script.
Usage:  uv run --frozen python -m pipeline.citation_check [--out validation/citation_checks.json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
from pathlib import Path
from urllib.parse import urlparse

from pipeline import source_access
from pipeline import citation_access as access

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "pipeline" / "citation_checks.json"
MAX_QUOTE_WORDS = 14


def page_text(body: bytes, fmt: str) -> str:
    """Whitespace-collapsed text of an HTML page or a PDF."""
    if fmt == "pdf":
        from pypdf import PdfReader
        raw = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(body)).pages)
        return re.sub(r"\s+", " ", raw).strip()
    return access.visible_text(body.decode("utf-8", "replace"))


def check_terms(gate: access.Gate, src: dict, fetch=None) -> dict:
    """Read the source's robots rules on every host and its terms page; raise when the reviewed excerpt changed."""
    if src["access"] != "automated":  # terms bar this use: nothing on its hosts is fetched; the review is by hand
        return {"id": src["id"], "access": src["access"], "terms_checked": src["terms_checked"], "fetched": False}
    hosts = src["hosts"] + src.get("terms_hosts", [])
    source_access.register_gated(hosts, f"{src['id']} (citation check: terms and robots read by its own gate, D-237)")
    for h in hosts:
        txt = gate.read_robots(h, fetch)
        gate.robots[h] = access.parse_robots(txt)
        gate.robots_text[h] = txt
    out = {"id": src["id"], "access": src["access"], "terms_checked": src["terms_checked"]}
    if src["terms_url"] != "none":
        url = src["terms_url"]
        if access.ai_agent_block(gate.robots_text[urlparse(url).netloc], [url]) or not access.robots_allows(gate.robots[urlparse(url).netloc], url):
            raise PermissionError(f"{url}: terms page refused by robots or the AI-agent rule")
        got = access.sha256_text(access.terms_excerpt(gate._get(url, fetch).decode("utf-8", "replace"), src["terms_anchor"], src["terms_end"]))
        if got != src["terms_page_sha256"]:
            raise access.TermsChanged(f"{src['id']}: terms at {url} changed since review on {src['terms_checked']} ({got[:12]} vs {src['terms_page_sha256'][:12]}); re-read them")
        out["terms_page_sha256"] = got
    return out


def run(config: dict, fetch=None, today: str | None = None) -> dict:
    """The hosts registered with the download guard for this check are unregistered when it ends, pass or fail."""
    try:
        return _run(config, fetch, today)
    finally:
        source_access.unregister_gated({h for s in config["sources"] for h in s["hosts"] + s.get("terms_hosts", [])})


def _run(config: dict, fetch=None, today: str | None = None) -> dict:
    gate = access.Gate()
    sources = {s["id"]: s for s in config["sources"]}
    record = {"note": "Written by pipeline/citation_check.py from pipeline/citation_checks.json; pages read in memory, not stored.",
              "checked": today or dt.date.today().isoformat(), "sources": [], "checks": []}
    for src in config["sources"]:
        record["sources"].append(check_terms(gate, src, fetch))
    for c in config["checks"]:
        src = sources[c["source"]]
        if src["access"] != "automated":
            raise PermissionError(f"{c['id']}: source {src['id']} is {src['access']} ({src.get('limited_reason', '')}); nothing is fetched")
        if c.get("quote") is not None:
            if not src.get("quote_allowed"):
                raise PermissionError(f"{c['id']}: {src['id']}'s terms do not allow quoting")
            if len(c["quote"].split()) > MAX_QUOTE_WORDS:
                raise ValueError(f"{c['id']}: quote longer than {MAX_QUOTE_WORDS} words")
        url = c["url"]
        host = urlparse(url).netloc
        if host not in src["hosts"] or urlparse(url).scheme != "https":
            raise PermissionError(f"{url}: not on {src['id']}'s hosts")
        if not access.robots_allows(gate.robots[host], url) or access.ai_agent_block(gate.robots_text[host], [url]):
            raise PermissionError(f"{url}: refused by robots or the AI-agent rule")
        body = gate._get(url, fetch)
        if sig := access.ai_signals(gate.last_headers, body):
            raise PermissionError(f"{url}: AI-agent rule: {'; '.join(sig)}")
        text = page_text(body, c["format"])
        missing = [p for p in c["patterns"] if not re.search(p, text)]
        if c.get("quote") is not None and " ".join(c["quote"].split()) not in text:
            missing.append(f"quote: {c['quote']}")
        record["checks"].append({"id": c["id"], "url": url, "document": c["document"], "page_sha256": hashlib.sha256(body).hexdigest(),
                                 "patterns": c["patterns"], "matched": not missing, "missing": missing, "quote": c.get("quote"), "finding": c["finding"]})
    return record


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "validation" / "citation_checks.json"))
    a = ap.parse_args()
    rec = run(json.loads(CONFIG.read_text()))
    Path(a.out).write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    bad = [c["id"] for c in rec["checks"] if not c["matched"]]
    for c in rec["checks"]:
        print(f"{c['id']}: {'matched' if c['matched'] else 'NOT MATCHED ' + '; '.join(c['missing'])}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
