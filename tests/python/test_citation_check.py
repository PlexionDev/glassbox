"""pipeline/citation_check.py (D-237 amendment): terms first, the AI-agent rule, quotes only where allowed, offline."""

import copy
import json
from pathlib import Path

import pytest

from pipeline import citation_check
from pipeline import citation_access as access

ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((ROOT / "pipeline/citation_checks.json").read_text())

TERMS_FREDDIE = "<html><body><p>Content on Freddie Mac Websites may be downloaded for internal use. No portion may be published without Freddie Mac's prior written consent, unless otherwise noted.</p></body></html>"


def synthetic_config():
    cfg = copy.deepcopy(CONFIG)
    for s in cfg["sources"]:
        if s["terms_url"] != "none":
            page = TERMS_FREDDIE if s["id"] == "freddiemac_mf" else "<p>Unauthorized attempts to upload or scrape may be subject to prosecution.</p>"
            s["terms_page_sha256"] = access.sha256_text(access.terms_excerpt(page, s["terms_anchor"], s["terms_end"]))
    return cfg


def fetcher(pages):
    def fetch(url):
        if url.endswith("/robots.txt"):
            return pages.get(url, b"User-agent: *\nAllow: /\n")
        return pages[url]
    return fetch


def pages_for(cfg, body_by_check):
    pages = {}
    for s in cfg["sources"]:
        if s["terms_url"] != "none":
            pages[s["terms_url"]] = (TERMS_FREDDIE if s["id"] == "freddiemac_mf" else "<p>Unauthorized attempts to upload or scrape may be subject to prosecution.</p>").encode()
    for c in cfg["checks"]:
        pages[c["url"]] = body_by_check[c["id"]]
    return pages


def html_check(cfg, text):
    for c in cfg["checks"]:
        c["format"] = "html"
    return {c["id"]: f"<html><body>{text}</body></html>".encode() for c in cfg["checks"]}


GOOD = ("Market Rate (or LIHTC w/o Rent Advantage) 221(d)(4) NC/SR 85% 87% 1.176 1.15 7% "
        "Minimum Debt Coverage Ratio (DCR) 1.25x Maximum Loan-to- Value (LTV) Ratio 80%")


def test_matches_and_records(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    rec = citation_check.run(cfg, fetch=fetcher(pages_for(cfg, html_check(cfg, GOOD))), today="2026-10-21")
    assert [c["matched"] for c in rec["checks"]] == [True, True]
    assert all(len(c["page_sha256"]) == 64 for c in rec["checks"])
    assert rec["checks"][1]["quote"] is None  # Freddie Mac's terms bar republishing: no quote


def test_missing_value_is_not_matched(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    rec = citation_check.run(cfg, fetch=fetcher(pages_for(cfg, html_check(cfg, GOOD.replace("1.25x", "1.20x")))), today="2026-10-21")
    assert [c["matched"] for c in rec["checks"]] == [True, False]


def test_changed_terms_stop_the_run(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    pages = pages_for(cfg, html_check(cfg, GOOD))
    pages["https://www.freddiemac.com/terms"] = TERMS_FREDDIE.replace("internal use", "any use").encode()
    with pytest.raises(access.TermsChanged):
        citation_check.run(cfg, fetch=fetcher(pages))


def test_ai_agent_block_refuses(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    pages = pages_for(cfg, html_check(cfg, GOOD))
    pages["https://mf.freddiemac.com/robots.txt"] = b"User-agent: ClaudeBot\nDisallow: /\n"
    with pytest.raises(PermissionError, match="AI-agent"):
        citation_check.run(cfg, fetch=fetcher(pages))


def test_not_used_source_and_quote_rules(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    body = html_check(cfg, GOOD)
    bad = copy.deepcopy(cfg)
    bad["checks"][1]["source"] = "fanniemae_mf"
    bad["checks"][1]["url"] = "https://multifamily.fanniemae.com/x"
    with pytest.raises(PermissionError, match="not_used"):
        citation_check.run(bad, fetch=fetcher({**pages_for(cfg, body), "https://multifamily.fanniemae.com/x": b""}))
    bad = copy.deepcopy(cfg)
    bad["checks"][1]["quote"] = "Minimum Debt Coverage Ratio (DCR) 1.25x"
    with pytest.raises(PermissionError, match="do not allow quoting"):
        citation_check.run(bad, fetch=fetcher(pages_for(bad, body)))
    bad = copy.deepcopy(cfg)
    bad["checks"][0]["quote"] = " ".join(["word"] * 15)
    with pytest.raises(ValueError, match="longer than"):
        citation_check.run(bad, fetch=fetcher(pages_for(bad, body)))


def test_hosts_are_unregistered_afterwards(monkeypatch):
    from pipeline import source_access
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    citation_check.run(cfg, fetch=fetcher(pages_for(cfg, html_check(cfg, GOOD))), today="2026-10-21")
    assert not ({"mf.freddiemac.com", "www.freddiemac.com", "www.hud.gov"} & set(source_access._GATED))


def test_committed_record_matches_config():
    rec = json.loads((ROOT / "validation/citation_checks.json").read_text())
    assert [c["id"] for c in rec["checks"]] == [c["id"] for c in CONFIG["checks"]]
    assert all(c["matched"] for c in rec["checks"])
    for c in rec["checks"]:
        assert c["quote"] is None or len(c["quote"].split()) <= citation_check.MAX_QUOTE_WORDS
