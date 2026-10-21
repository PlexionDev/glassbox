"""pipeline/citation_check.py (D-237 amendment): terms first, the AI-agent rule, quotes only where allowed, offline."""

import copy
import json
from pathlib import Path

import pytest

from pipeline import citation_check
from pipeline import citation_access as access

ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((ROOT / "pipeline/citation_checks.json").read_text())

TERMS = "<html><body><p>Content on Example Websites may be downloaded for internal use. No portion may be published without prior written consent, unless otherwise noted.</p></body></html>"
EXAMPLE_SRC = {"id": "example_pub", "publisher": "Example", "hosts": ["pub.example.org"], "terms_hosts": ["www.example.org"], "access": "automated",
               "robots_url": "https://pub.example.org/robots.txt", "terms_url": "https://www.example.org/terms", "terms_anchor": "Content on Example Websites may be downloaded",
               "terms_end": "unless otherwise noted.", "terms_checked": "2026-10-21", "quote_allowed": False}


def synthetic_config():
    """The real config plus one synthetic publisher whose terms page is checked (D-250: Freddie Mac is not_used, never fetched)."""
    cfg = copy.deepcopy(CONFIG)
    src = copy.deepcopy(EXAMPLE_SRC)
    src["terms_page_sha256"] = access.sha256_text(access.terms_excerpt(TERMS, src["terms_anchor"], src["terms_end"]))
    cfg["sources"].append(src)
    cfg["checks"].append({"id": "example_check", "source": "example_pub", "url": "https://pub.example.org/doc", "document": "Example", "format": "html",
                          "patterns": ["Minimum Debt Coverage Ratio \\(DCR\\) 1\\.25x"], "quote": None, "finding": "x"})
    return cfg


def fetcher(pages):
    def fetch(url):
        if url.endswith("/robots.txt"):
            return pages.get(url, b"User-agent: *\nAllow: /\n")
        return pages[url]
    return fetch


def pages_for(cfg, body_by_check):
    pages = {EXAMPLE_SRC["terms_url"]: TERMS.encode()}
    for c in cfg["checks"]:
        pages[c["url"]] = body_by_check[c["id"]]
    return pages


def html_check(cfg, text):
    for c in cfg["checks"]:
        c["format"] = "html"
    return {c["id"]: f"<html><body>{text}</body></html>".encode() for c in cfg["checks"]}


GOOD = ("Market Rate (or LIHTC w/o Rent Advantage) 221(d)(4) NC/SR 85% 87% 1.176 1.15 7% "
        "DSC ratio of 1.25 or greater, if the loan is a qualifying multi-family property loan "
        "Construction: Commercial, multifamily, 1 and other nonresidential 80 Improved property 85 "
        "Minimum Debt Coverage Ratio (DCR) 1.25x")


def test_freddie_mac_is_not_used_and_has_no_check():
    src = {s["id"]: s for s in CONFIG["sources"]}
    assert src["freddiemac_mf"]["access"] == "not_used"
    assert not [c for c in CONFIG["checks"] if src[c["source"]]["access"] != "automated"]
    assert "freddiemac" not in json.dumps(CONFIG["checks"])


def test_matches_and_records(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    rec = citation_check.run(cfg, fetch=fetcher(pages_for(cfg, html_check(cfg, GOOD))), today="2026-10-21")
    assert all(c["matched"] for c in rec["checks"]) and len(rec["checks"]) == 4
    assert all(len(c["page_sha256"]) == 64 for c in rec["checks"])
    assert [s["fetched"] for s in rec["sources"] if s["id"] == "freddiemac_mf"] == [False]


def test_missing_value_is_not_matched(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    rec = citation_check.run(cfg, fetch=fetcher(pages_for(cfg, html_check(cfg, GOOD.replace("1.25 or greater", "1.20 or greater")))), today="2026-10-21")
    assert [c["matched"] for c in rec["checks"]] == [True, False, True, True]


def test_changed_terms_stop_the_run(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    pages = pages_for(cfg, html_check(cfg, GOOD))
    pages[EXAMPLE_SRC["terms_url"]] = TERMS.replace("internal use", "any use").encode()
    with pytest.raises(access.TermsChanged):
        citation_check.run(cfg, fetch=fetcher(pages))


def test_ai_agent_block_refuses(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    pages = pages_for(cfg, html_check(cfg, GOOD))
    pages["https://www.govinfo.gov/robots.txt"] = b"User-agent: ClaudeBot\nDisallow: /\n"
    with pytest.raises(PermissionError, match="AI-agent"):
        citation_check.run(cfg, fetch=fetcher(pages))


def test_not_used_source_and_quote_rules(monkeypatch):
    monkeypatch.setattr(access, "MIN_INTERVAL_S", 0)
    cfg = synthetic_config()
    body = html_check(cfg, GOOD)
    for dead in ("fanniemae_mf", "freddiemac_mf"):
        bad = copy.deepcopy(cfg)
        bad["checks"][1]["source"] = dead
        bad["checks"][1]["url"] = "https://multifamily.fanniemae.com/x"
        with pytest.raises(PermissionError, match="not_used"):
            citation_check.run(bad, fetch=fetcher({**pages_for(cfg, body), "https://multifamily.fanniemae.com/x": b""}))
    bad = copy.deepcopy(cfg)
    bad["checks"][-1]["quote"] = "Minimum Debt Coverage Ratio (DCR) 1.25x"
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
    assert not ({"www.govinfo.gov", "pub.example.org", "www.hud.gov"} & set(source_access._GATED))
