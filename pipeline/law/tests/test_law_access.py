"""Terms and robots compliance per adapter (LAW-MOTOR-BUILD.md §2, §10). Offline: recorded robots files and fake fetches."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline import http
from pipeline.law import access

HERE = Path(__file__).resolve().parent
FX = HERE / "fixtures"
SOURCES = json.loads((HERE.parent / "sources.json").read_text())["sources"]
BY_ID = {s["id"]: s for s in SOURCES}
CURATED = json.loads((HERE.parent / "pa_curated.json").read_text())


def test_every_source_records_terms_and_robots_before_use():
    for s in SOURCES:
        for k in ("publisher", "terms_url", "terms_checked", "terms_summary", "robots_url", "robots_checked", "robots_result", "access", "hosts"):
            assert s.get(k), f"{s['id']}: {k}"
        assert s["access"] in ("automated", "limited", "not_used")
        if s["access"] == "automated" and s["terms_url"] != "none":
            # the reviewed excerpt: between an anchor and an end, or (L8) the whole page's text, so any change stops the run
            assert len(s["terms_page_sha256"]) == 64 and ((s["terms_anchor"] and s["terms_end"]) or (s.get("terms_whole_page") and s["terms_anchor"] == s["terms_end"] == ""))
        elif s["access"] == "automated":
            assert s["terms_page_sha256"] is None and "No terms" in s["terms_summary"], s["id"]
        else:
            assert s["limited_reason"] and not s["downloads"], s["id"]


def test_no_api_or_keyed_source():
    text = (HERE.parent / "sources.json").read_text().lower()
    for word in ("api_key", "apikey", "token=", "legiscan.com", "v3.openstates.org"):
        assert word not in text


def test_robots_as_recorded():
    pal = access.parse_robots((FX / "robots_palegis.txt").read_text())
    for u in ("https://www.palegis.us/legislation/bills/2025/hb2186", "https://www.palegis.us/legislation/bills/text/PDF/2025/0/HB2186/PN3373",
              "https://www.palegis.us/statutes/consolidated/view-statute?txtType=PDF&ttl=53"):
        assert access.robots_allows(pal, u), u
    pac = access.parse_robots((FX / "robots_pacodeandbulletin.txt").read_text())
    assert not access.robots_allows(pac, "https://www.pacodeandbulletin.gov/Display/pacode?file=/secure/pacode/data/101/chapter13/chap13toc.html")
    assert BY_ID["lrb_drafting_manual"]["access"] == "limited"


def test_every_url_the_adapter_uses_belongs_to_an_automated_source_and_robots_allow_it():
    pal = access.parse_robots((FX / "robots_palegis.txt").read_text())
    urls = [s["url"] for s in CURATED["statutes"]] + [f"https://www.palegis.us/legislation/bills/2025/{b['slug']}" for b in CURATED["bills"]]
    for u in urls:
        assert u.startswith("https://www.palegis.us/") and access.robots_allows(pal, u), u


def fake_fetch(robots: str, terms_page: str):
    def f(url, timeout=120):
        return (robots if url.endswith("robots.txt") else terms_page).encode()
    return f


def terms_page_for(src):
    return f"<html><body><nav>menu</nav><p>{src['terms_anchor']}</p><p>reviewed text</p><p>{src['terms_end']}</p></body></html>"


def test_gate_refuses_before_checks_wrong_host_and_disallowed_paths():
    gate = access.Gate()
    with pytest.raises(PermissionError, match="not checked"):
        gate.allowed("palegis", "https://www.palegis.us/legal")
    src = dict(BY_ID["palegis"])
    page = terms_page_for(src)
    src["terms_page_sha256"] = access.sha256_text(access.terms_excerpt(page, src["terms_anchor"], src["terms_end"]))
    gate.check(src, fetch=fake_fetch("User-agent: *\nDisallow: /private/\n", page))
    gate.allowed("palegis", "https://www.palegis.us/legislation/bills/2025/hb2186")
    with pytest.raises(PermissionError, match="host"):
        gate.allowed("palegis", "https://example.org/x")
    with pytest.raises(PermissionError, match="host"):
        gate.allowed("palegis", "http://www.palegis.us/legal")
    with pytest.raises(PermissionError, match="robots"):
        gate.allowed("palegis", "https://www.palegis.us/private/x")


def test_gate_stops_when_terms_changed_and_never_checks_limited_sources():
    src = BY_ID["palegis"]
    with pytest.raises(access.TermsChanged):
        access.Gate().check(src, fetch=fake_fetch("", terms_page_for(src)))
    for sid in ("lrb_drafting_manual", "openstates_bulk"):
        with pytest.raises(ValueError, match="nothing may be downloaded"):
            access.Gate().check(BY_ID[sid], fetch=fake_fetch("", ""))


def test_an_html_page_served_as_robots_txt_is_unreadable_and_stops_the_source():
    src = dict(BY_ID["palegis"])
    page = terms_page_for(src)
    src["terms_page_sha256"] = access.sha256_text(access.terms_excerpt(page, src["terms_anchor"], src["terms_end"]))
    with pytest.raises(RuntimeError, match="unreadable"):
        access.Gate().check(src, fetch=fake_fetch("<!DOCTYPE html><html><title>Page Not Found</title></html>", page))


def test_requests_to_one_host_are_spaced(monkeypatch):
    slept = []
    monkeypatch.setattr(access.time, "sleep", lambda s: slept.append(s))
    g = access.Gate()
    g._get("https://www.palegis.us/a", lambda u: b"")
    g._get("https://www.palegis.us/b", lambda u: b"")
    assert slept and slept[0] > 0.5


def test_requests_carry_only_the_project_user_agent():
    assert "@" not in http.USER_AGENT and http.headers()["User-Agent"] == http.USER_AGENT


def test_no_terms_source_still_checks_robots_on_every_host():
    src = {**BY_ID["me_leg"]}
    gate = access.Gate()
    entry = gate.check(src, fetch=fake_fetch("User-agent: *\nDisallow: /LawMakerWeb\n", ""))
    assert entry["terms_page_sha256"] is None and set(entry["robots_sha256_by_host"]) == set(src["hosts"])
    gate.allowed("me_leg", "https://legislature.maine.gov/legis/bills/getPDF.asp?paper=HP0644&item=3&snum=132")
    with pytest.raises(PermissionError, match="robots"):
        gate.allowed("me_leg", "https://legislature.maine.gov/LawMakerWeb/summary.asp")


def test_crawl_delay_is_honoured(monkeypatch):
    slept = []
    monkeypatch.setattr(access.time, "sleep", lambda s: slept.append(s))
    gate = access.Gate()
    gate.check({**BY_ID["nh_gc"]}, fetch=fake_fetch("User-agent: *\nCrawl-delay: 11\n", ""))
    gate._get("https://gc.nh.gov/rsa/html/LXIV/674/674-72.htm", lambda u: b"")
    assert slept and max(slept) > 10


def test_reference_documents_belong_to_their_states_source():
    ref = json.loads((HERE.parent / "reference_curated.json").read_text())
    for st in ref["states"]:
        src = BY_ID[st["source"]]
        if src["access"] != "automated":
            assert not st["docs"], st["abbr"]
        for d in st["docs"]:
            from urllib.parse import urlparse
            assert d["url"].startswith("https://") and urlparse(d["url"]).netloc in src["hosts"], d["url"]


def _redirect_fetch(table):
    """A fake fetch: url -> bytes, or an int status with a Location (raised as HTTPError)."""
    import email.message
    import urllib.error

    def fetch(url):
        v = table[url]
        if isinstance(v, tuple):
            h = email.message.Message()
            h["Location"] = v[1]
            raise urllib.error.HTTPError(url, v[0], "redirect", h, None)
        return v
    return fetch


def test_robots_redirect_followed_once_on_the_same_https_host_only():
    import pytest
    g = access.Gate()
    access.MIN_INTERVAL_S, old = 0.0, access.MIN_INTERVAL_S
    try:
        ok = _redirect_fetch({"https://a.gov/robots.txt": (301, "/robots.txt/"), "https://a.gov/robots.txt/": b"User-agent: *\nDisallow: /x\n"})
        assert "Disallow: /x" in g.read_robots("a.gov", ok)
        for table in ({"https://a.gov/robots.txt": (302, "https://b.gov/robots.txt")},          # another host
                      {"https://a.gov/robots.txt": (301, "http://a.gov/robots.txt")},           # downgrade to http
                      {"https://a.gov/robots.txt": (301, "/r1"), "https://a.gov/r1": (301, "/r2")},  # a second redirect
                      {"https://a.gov/robots.txt": (301, "/home"), "https://a.gov/home": b"<html><body>Home</body></html>"}):  # HTML
            with pytest.raises(RuntimeError):
                g.read_robots("a.gov", _redirect_fetch(table))
    finally:
        access.MIN_INTERVAL_S = old


def _terms_src(**kw):
    return {"id": "x", "access": "automated", "hosts": ["x.gov"], "robots_url": "https://x.gov/robots.txt", "robots_result": "allowed",
            "terms_url": "https://x.gov/terms", "terms_checked": "2026-10-18", "terms_anchor": "Use of this site", "terms_end": "Contact",
            "terms_page_sha256": access.sha256_text("Use of this site is free."), **kw}


def test_unreadable_terms_raise_terms_unreadable_and_robots_and_terms_are_archived(tmp_path):
    """D-201: terms that cannot be read limit the source (TermsUnreadable, a TermsChanged); the robots and terms files
    as read are archived byte for byte in raw/_access/."""
    import urllib.error
    pages = {"https://x.gov/robots.txt": b"User-agent: *\nAllow: /\n", "https://x.gov/terms": b"<p>Use of this site is free.</p><p>Contact</p>"}
    g = access.Gate()
    g.check(_terms_src(), fetch=lambda u: pages[u])
    files = g.archive(tmp_path, _terms_src())
    assert [f["path"] for f in files] == ["_access/x.gov_robots.txt", "_access/x_terms.html"]
    assert (tmp_path / "_access/x_terms.html").read_bytes() == pages["https://x.gov/terms"]
    def gone(u):
        if u.endswith("/terms"):
            raise urllib.error.HTTPError(u, 404, "Not Found", {}, None)
        return pages[u]
    with pytest.raises(access.TermsUnreadable, match="HTTP 404"):
        access.Gate().check(_terms_src(), fetch=gone)
    with pytest.raises(access.TermsUnreadable, match="no longer contains"):
        access.Gate().check(_terms_src(), fetch=lambda u: pages[u] if u.endswith("robots.txt") else b"<p>A new page.</p>")
    assert issubclass(access.TermsUnreadable, access.TermsChanged), "callers that demote on changed terms demote on unreadable terms"


def test_ai_signals_beyond_robots_refuse_a_download_and_retry_after_is_honoured():
    assert access.ai_signals({"X-Robots-Tag": "noindex, noai"}, b"")
    assert access.ai_signals({"tdm-reservation": "1"}, b"")
    assert access.ai_signals({}, b'<html><head><meta name="robots" content="noai, noimageai"></head></html>')
    assert access.ai_signals({}, b"<html><head><meta name='robots' content='noindex'></head></html>") == []
    g = access.Gate()
    src = {"id": "s", "hosts": ["x.gov"]}
    g.cleared["s"] = {"src": src, "entry": {}}
    txt = "User-agent: *\nAllow: /\n"
    g.robots["x.gov"], g.robots_text["x.gov"] = access.parse_robots(txt), txt
    with pytest.raises(PermissionError, match="AI-agent rule: robots meta tag"):
        g.fetch("s", "https://x.gov/a", getter=lambda u: b'<meta name="robots" content="noai">')
    assert g.fetch("s", "https://x.gov/a", getter=lambda u: b"<p>ok</p>") == b"<p>ok</p>"
    assert access.retry_after({"Retry-After": "30"}, 2) == 30
    with pytest.raises(access.RetryTooLong):
        access.retry_after({"Retry-After": "9999"}, 2)
    assert access.ai_signals({}, b'<meta content="noai" name="robots">'), "attribute order does not matter"
    assert access.retry_after({}, 4) == 4


def test_a_dated_snapshot_is_never_overwritten_with_other_content(tmp_path):
    from pipeline.law.pa import write_dated
    write_dated(tmp_path, '{"a": 1}')
    write_dated(tmp_path, '{"a": 1}')  # the same bytes: allowed
    with pytest.raises(FileExistsError, match="never overwritten"):
        write_dated(tmp_path, '{"a": 2}')
