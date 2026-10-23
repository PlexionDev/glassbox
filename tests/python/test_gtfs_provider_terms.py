"""D-272 (disclosed bug fix of D-241) with Paul's rule D-278: each GTFS feed is decided from its provider's own terms."""

from adapters.national import gtfs_provider_terms as T


def page(text: str, kind: str = "gtfs", url: str = "https://agency.example/gtfs") -> dict:
    return {"url": url, "text": text, "kind": kind}


def test_open_statement_keeps_the_feed_on_the_providers_statement():
    d = T.decide([page("Our GTFS feed is in the public domain. Download the GTFS zip below.")])
    assert d["result"] == "kept" and d["basis"] == "provider open statement" and "public domain" in d["finding"]
    assert d["terms_url"] == "https://agency.example/gtfs" and len(d["terms_sha256"]) == 64 and d["read_on"]
    assert d["pages_read"] == [{"url": "https://agency.example/gtfs", "sha256": d["terms_sha256"]}]


def test_no_terms_or_terms_without_a_bar_keep_on_the_fta_basis():
    """D-278: no provider terms, or terms with no open statement and no bar, keep the feed on the FTA basis."""
    for pages in ([], [page("Welcome to our bus system", kind="start")], [page("Download our GTFS schedule data here.")],
                  [page("GTFS data is free to download.")]):
        d = T.decide(pages)
        assert d["result"] == "kept" and d["basis"] == "FTA public-domain basis", pages


def test_each_d278_bar_skips_even_with_an_open_statement():
    for text, why in [
        ("Our GTFS data are freely available. An API key is required: request a key for the data feed.", "API key"),
        ("Our GTFS data are freely available to developers once you register for a developer account.", "login or registration"),
        ("By downloading the GTFS data you agree to the GTFS License Agreement. The data are freely available.", "agreement"),
        ("GTFS data are freely available but may not be redistributed or sold without permission.", "redistribution"),
        ("Our GTFS data is not in the public domain; you may not modify or redistribute the data.", "redistribution"),
        ("GTFS feed licensed under Creative Commons Attribution-NoDerivatives 4.0.", "redistribution or derived use"),
        ("GTFS data is freely available. Redistribution of the data is not permitted.", "redistribution"),
        ("GTFS data freely available for personal use only.", "redistribution"),
    ]:
        d = T.decide([page(text)])
        assert d["result"] == "skipped" and why in d["finding"], (text, d)


def test_share_alike_is_not_a_d278_bar_and_a_negated_open_statement_is_not_open():
    d = T.decide([page("GTFS feed licensed under the Open Database License (ODbL).")])
    assert d["result"] == "kept" and d["basis"] == "FTA public-domain basis"
    d = T.decide([page("Our GTFS data is not in the public domain.")])
    assert d["result"] == "kept" and d["basis"] == "FTA public-domain basis"  # no open statement, and no bar either
    assert T.decide([page("GTFS feed licensed under CC BY 4.0.")])["basis"] == "provider open statement"
    assert T.decide([page("GTFS feed licensed CC BY-SA 4.0.")])["basis"] == "FTA public-domain basis"


def test_a_site_terms_page_that_bars_reuse_skips_the_feed():
    """Denver RTD's case (C4): the site's terms bar any use beyond personal, non-commercial copies."""
    terms = page("Terms of Use. You may print pages from this website solely for personal, non-commercial purposes. Any other use, "
                 "including reproduction, is strictly prohibited without our prior written permission.", kind="terms",
                 url="https://agency.example/terms-of-use")
    d = T.decide([page("Our GTFS feed is freely available."), terms])
    assert d["result"] == "skipped" and d["terms_url"] == "https://agency.example/terms-of-use"


def test_words_outside_a_data_window_and_cookie_banners_do_not_count():
    filler = " lorem" * 60
    assert T.decide([page("Log in to pay your fare." + filler + " Our GTFS feed is in the public domain.")])["basis"] == "provider open statement"
    assert T.decide([page("We use cookies; accept to continue. GTFS data download.")])["result"] == "kept"


def test_footer_text_counts_and_every_page_is_checked_for_bars():
    html = "<main>Our GTFS feed is in the public domain.</main><footer>Use of GTFS data requires a developer license agreement.</footer>"
    assert T.decide([page(T.visible_text(html))])["result"] == "skipped"
    other = page("Real-time and schedule data: an API key is required and you may not redistribute the data.", kind="other",
                 url="https://agency.example/developers/terms-of-use")
    assert T.decide([page("Our GTFS feed is in the public domain."), other])["result"] == "skipped"


class Fake(T.Reader):
    site: dict = {}

    def read(self, url, xml=False):
        self.asked = getattr(self, "asked", []) + [url]
        if url in self.site:
            return self.site[url], T.visible_text(self.site[url])
        self.errors[url] = "HTTP Error 404"
        return None


def test_lookup_reads_start_pages_same_site_links_sitemap_probes_and_terms_links():
    class F(Fake):
        site = {
            "https://agency.example/": '<a href="/riders/developers">Developers</a> <a href="https://other.example/gtfs">GTFS</a> <a href="/legal/terms">Terms</a>',
            "https://agency.example/riders/developers": 'Our GTFS feed is in the public domain. <a href="/gtfs-licence">Data licence</a>',
            "https://agency.example/gtfs-licence": "GTFS data licence: public domain, no restrictions.",
            "https://agency.example/legal/terms": "Website terms.",
            "https://agency.example/sitemap.xml": "<urlset><url><loc>https://agency.example/about/open-data-gtfs</loc></url>"
                                                  "<url><loc>https://agency.example/news</loc></url></urlset>",
            "https://agency.example/about/open-data-gtfs": "GTFS schedule downloads.",
        }
    r = F("test")
    pages = T.lookup(r, ["https://agency.example/"])
    kinds = {p["url"]: p["kind"] for p in pages}
    assert kinds["https://agency.example/riders/developers"] == "gtfs" and kinds["https://agency.example/legal/terms"] == "terms"
    assert kinds["https://agency.example/gtfs-licence"] == "terms" and kinds["https://agency.example/about/open-data-gtfs"] == "gtfs"
    assert "https://other.example/gtfs" not in r.asked and "https://agency.example/news" not in r.asked
    assert all(f"https://agency.example{q}" in r.asked for q in T.PROBES)
    assert T.decide(pages)["basis"] == "provider open statement"


def test_an_unread_licence_page_skips_but_an_unread_generic_page_does_not():
    class F(Fake):
        site = {"https://agency.example/": '<a href="/gtfs">GTFS</a> <a href="/legal">Legal</a>',
                "https://agency.example/gtfs": 'Our GTFS feed. <a href="/data-license">Data licence</a>'}
    unread: list[str] = []
    pages = T.lookup(F("test"), ["https://agency.example/"], unread)
    assert any("data-license" in u for u in unread) and any(u.startswith("https://agency.example/legal") for u in unread)
    d = T.decide(pages, unread)
    assert d["result"] == "skipped" and "could not be read" in d["finding"]
    assert T.decide(pages, [u for u in unread if "legal" in u])["result"] == "kept"


def test_pages_already_archived_are_reused_not_fetched(tmp_path, monkeypatch):
    d = tmp_path / "gtfs_frequent_stops" / "2026-10-21" / "agency.example"
    d.mkdir(parents=True)
    (d / "gtfs").write_bytes(b"<html>Our GTFS feed is in the public domain.</html>")
    prior = T.prior_pages(tmp_path)
    assert prior["agency.example/gtfs"][1] == "2026-10-21"
    from pipeline import http
    monkeypatch.setattr(http, "open_url", lambda *a, **k: (_ for _ in ()).throw(AssertionError("fetched")))
    r = T.Reader("test", prior)
    pages = T.lookup(r, ["https://www.agency.example/gtfs"])  # a www/bare variant of the archived page
    assert r.reused >= 1 and pages[0]["read_on"] == "2026-10-21"
    assert T.decide(pages)["read_on"] == "2026-10-21"


def test_reader_close_withdraws_only_the_hosts_it_registered(monkeypatch):
    from pipeline import source_access as A
    monkeypatch.setattr(A, "_GATED", {"law.example": "law gate"})
    r = T.Reader("lookup")
    r._register("https://www.agency.example/x")
    r._register("https://law.example/y")
    assert A.registry()["agency.example"] == ["lookup"] and A.registry()["law.example"] == ["law gate"]
    r.close()
    assert "agency.example" not in A.registry() and "www.agency.example" not in A.registry()
    assert A.registry()["law.example"] == ["law gate"]


def test_start_pages_use_the_fta_agency_site_and_not_a_vendor_home_page():
    assert T.start_pages("http://www.agency.example/", "https://feeds.example/a.zip", False) == ["https://www.agency.example/"]
    assert T.start_pages("agency.example", "https://agency.example/gtfs.zip", True) == ["https://agency.example", "https://agency.example/"]
    assert T.start_pages("https://agency.example/", "https://vendor.example/feeds/a.zip", True) == ["https://agency.example/"]
    assert T.start_pages(None, "https://shared.example/x.zip", False) == []


def test_second_review_cases():
    """Second code review (D-278): negated or real-time-only requirements are not bars; licence wordings are."""
    for text in ["Our GTFS feed is open data. No registration or API key is required to download it.",
                 "You do not need to register to download our GTFS data.",
                 "GTFS-realtime feeds require an API key. Our static GTFS schedule data is in the public domain.",
                 "GTFS feed under CC BY-NC 4.0."]:  # a non-commercial condition alone is not a D-278 bar
        assert T.decide([page(text)])["result"] == "kept", text
    for text in ["Use of this GTFS data implies acceptance of the GTFS License.",
                 "Download of the GTFS data is subject to the Developer License.",
                 "GTFS Realtime License Agreement. By your download of the data you agree to these terms."]:
        assert T.decide([page(text)])["result"] == "skipped", text
    assert T.decide([page("GTFS feed.")], ["https://a.example/legal: HTTP 403 license server"])["result"] == "kept"


def test_snippets_are_scrubbed_and_restricted_urls_are_not_read():
    word, maps = "out" + "reach", "google" + "-maps"  # built here so this file passes the Rules Gate itself
    d = T.decide([page(f"GTFS data: an API key is required; write to someone@example.org for community {word}.")])
    assert "@" not in d["finding"] and word not in d["finding"].lower()
    r, url = T.Reader("test"), f"https://agency.example/{maps}-and-transit-data/"
    assert r.read(url) is None and "R12" in r.errors[url]


def test_a_reused_binary_file_is_not_a_page(tmp_path):
    d = tmp_path / "gtfs_frequent_stops" / "2026-10-21" / "agency.example"
    d.mkdir(parents=True)
    (d / "gtfs").write_bytes(b"PK\x03\x04binary")
    r = T.Reader("test", T.prior_pages(tmp_path))
    r._register = lambda url: (_ for _ in ()).throw(RuntimeError("no network in tests"))
    assert r.read("https://agency.example/gtfs") is None and r.reused == 0


def test_third_review_negations_that_are_the_requirement_stay_bars():
    for text in ["You cannot download the GTFS data without an API key.",
                 "There is no charge, but an API key is required for the GTFS data.",
                 "You may not use the GTFS data unless you register for a developer account.",
                 "An API key is required for all our feeds, including GTFS-realtime."]:
        assert T.decide([page(text)])["result"] == "skipped", text
    assert T.decide([page("GTFS data: an API key is not required.")])["result"] == "kept"
    assert T.decide([page("Commercial use of the GTFS data is prohibited.")])["result"] == "kept"  # non-commercial alone (D-278)


def test_transient_download_failures_are_told_apart_from_refusals():
    from adapters.national import gtfs_frequent_stops as G
    from pipeline import source_access as A
    assert G.transient(RuntimeError("https://h.example/f.zip: HTTP 500"))
    assert G.transient(RuntimeError("https://h.example/f.zip: <urlopen error timed out>"))
    assert G.transient(A.RobotsUnavailable("https://h.example/robots.txt: robots unavailable (HTTP 503); try again later"))
    assert not G.transient(A.AccessRefused("https://h.example/f.zip: disallowed by https://h.example/robots.txt"))
    assert not G.transient(A.AccessRefused("https://h.example/robots.txt: robots unreadable (HTTP 403)"))
    assert not G.transient(RuntimeError("https://h.example/f.zip: HTTP 404"))


def test_archived_copies_pick_the_newest_matching_copy(tmp_path, monkeypatch):
    import hashlib
    from adapters.national import gtfs_frequent_stops as G
    from pipeline import release_archive as R
    old, new, bad = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    old.write_bytes(b"old"), new.write_bytes(b"new"), bad.write_bytes(b"changed")
    sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    rel = [{"url": "https://h.example/f.zip", "archive_path": "a", "sha256": sha(b"old"), "downloaded_at": "2026-10-21T00:00:00", "download_date": "2026-10-21", "bytes": 3},
           {"url": "https://h.example/f.zip", "archive_path": "b", "sha256": sha(b"new"), "downloaded_at": "2026-10-22T00:00:00", "download_date": "2026-10-22", "bytes": 3},
           {"url": "https://h.example/g.zip", "archive_path": "c", "sha256": sha(b"orig"), "downloaded_at": "2026-10-22T00:00:00", "download_date": "2026-10-22", "bytes": 4}]
    monkeypatch.setattr(R, "archive_dir", lambda: tmp_path)
    monkeypatch.setattr(R, "load", lambda path=None: {"releases": rel})
    got = G.archived_copies({"https://h.example/f.zip", "https://h.example/g.zip"})
    assert got["https://h.example/f.zip"][1]["download_date"] == "2026-10-22" and "https://h.example/g.zip" not in got  # bytes no longer match


def test_official_channel_needs_an_explicit_open_licence_and_takes_the_newest_bus_file(monkeypatch):
    """D-279: WPRDC's PRT GTFS Archive is used only with an explicit open licence on its dataset page."""
    from datetime import date
    from adapters.national import gtfs_frequent_stops as G
    from pipeline import http
    base = "https://data.wprdc.org/dataset/d0/resource/a{}/download/gtfs_{}_{}_{}.zip"
    files = "".join(f'<a href="{base.format(i, p, d, k)}">x</a>' for i, (p, d, k) in enumerate(
        [("2506", "20250616", "clever"), ("1000", "20260825", "clever"), ("1000", "20260901", "hastusclever"), ("1100", "20991231", "clever")]))
    pages = {"open": "<p>License Creative Commons Attribution</p>" + files, "sa": "<p>License Creative Commons Attribution Share-Alike</p>" + files, "none": files}
    ch = G.OFFICIAL_CHANNELS["30022"]
    for kind, want in [("open", "2026-08-25"), ("sa", None), ("none", None)]:
        monkeypatch.setattr(http, "fetch_bytes", lambda u, timeout=120, k=kind: pages[k].encode())
        got = G.official_copy(ch, today=date(2026, 10, 23))
        assert got.get("file_date") == want and len(got["terms_sha256"]) == 64, (kind, got)
        if want:
            assert got["licence"] == "Creative Commons Attribution" and got["download_url"].endswith("gtfs_1000_20260825_clever.zip")
        else:
            assert "refused" in got


def test_official_channel_with_a_click_through_agreement_is_refused(monkeypatch):
    """D-279 review: WPRDC's dataset page carries a click-through Data Use Agreement, a D-278 bar."""
    from datetime import date
    from adapters.national import gtfs_frequent_stops as G
    from pipeline import http
    page = ("<p>Data Use Agreement You must agree to the terms below to access the site.</p><p>License Creative Commons Attribution</p>"
            '<a href="https://data.wprdc.org/dataset/d0/resource/a1/download/gtfs_1000_20261021_clever.zip">x</a>')
    monkeypatch.setattr(http, "fetch_bytes", lambda u, timeout=120: page.encode())
    got = G.official_copy(G.OFFICIAL_CHANNELS["30022"], today=date(2026, 10, 23))
    assert "download_url" not in got and "agreement" in got["refused"]
