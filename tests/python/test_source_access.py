"""D-217: every fetch passes the terms-and-robots guard; on bls.gov only BLS's documented data products."""

import urllib.error

import pytest

from pipeline import http, source_access as A


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    A._ROBOTS.clear()
    yield
    A._ROBOTS.clear()


def test_bls_only_documented_qcew_products():
    for ok in ("https://data.bls.gov/cew/data/api/2024/a/industry/2361.csv",
               "https://data.bls.gov/cew/data/api/2019/3/area/42003.csv",
               "https://data.bls.gov/cew/data/files/1995/csv/1995_annual_singlefile.zip",
               "https://data.bls.gov/cew/data/files/2003/csv/2003_annual_by_industry.zip"):
        assert "D-217" in A.check(ok)
    for bad in ("https://www.bls.gov/lau/laucnty24.xlsx", "https://www.bls.gov/cew/", "https://data.bls.gov/cew/apps/data_views/data_views.htm",
                "https://api.bls.gov/publicAPI/v1/timeseries/data/", "https://download.bls.gov/pub/time.series/la/la.data.0.CurrentU",
                "https://data.bls.gov/cew/data/api/2024/a/industry/2361.csv?x=1", "http://data.bls.gov/cew/data/api/2024/a/industry/2361.csv"):
        with pytest.raises(A.AccessRefused):
            A.check(bad)


def test_freddie_mac_is_denied_even_for_robots_and_gated_registration():
    for u in ("https://www.freddiemac.com/pmms", "https://mf.freddiemac.com/docs/product/conventional_forwards.pdf",
              "https://guide.freddiemac.com/robots.txt", "https://www.freddiemac.com/robots.txt"):
        with pytest.raises(A.AccessRefused, match="D-250"):
            A.check(u)
        assert not A.is_robots_fetch(u)
    with pytest.raises(A.AccessRefused, match="D-250"):
        A.register_gated(["mf.freddiemac.com"], "test")


def test_unregistered_host_is_refused():
    with pytest.raises(A.AccessRefused, match="no recorded terms basis"):
        A.check("https://www.example.org/pmms")


def test_robots_disallow_refuses_a_registered_host(monkeypatch):
    monkeypatch.setattr(A, "_robots_text", lambda u: "User-agent: *\nDisallow: /private/\n")
    assert A.check("https://www2.census.gov/econ/bps/County/co2020a.txt")
    with pytest.raises(A.AccessRefused, match="disallowed"):
        A.check("https://www2.census.gov/private/x.txt")


def test_unreadable_robots_refuses(monkeypatch):
    def boom(u):
        raise A.AccessRefused(f"{u}: robots unreadable (HTTP 500)")
    monkeypatch.setattr(A, "_robots_text", boom)
    with pytest.raises(A.AccessRefused, match="unreadable"):
        A.check("https://www2.census.gov/econ/bps/County/co2020a.txt")


def test_open_url_runs_the_guard_before_any_request(monkeypatch):
    calls = []
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(AssertionError("network")))
    with pytest.raises(A.AccessRefused):
        http.open_url("https://www.bls.gov/lau/laucnty24.xlsx", timeout=5)
    with pytest.raises(A.AccessRefused):
        http.open_url("https://unregistered.example.org/data.csv", timeout=5)
    assert calls == []


def test_every_sources_yaml_source_has_a_terms_basis():
    import yaml
    from urllib.parse import urlparse
    reg = A.registry()
    for s in yaml.safe_load((A.ROOT / "pipeline/sources.yaml").read_text())["sources"]:
        h = urlparse(s["url"]).hostname
        if A.is_bls(h):
            continue  # BLS: documented products only (above)
        assert h in reg or s.get("license_status") != "ok", s["id"]


def test_a_redirect_is_checked_again(monkeypatch):
    monkeypatch.setattr(A, "_robots_text", lambda u: "")
    h = http._CheckedRedirect()
    req = http.request("https://www2.census.gov/x")
    with pytest.raises(A.AccessRefused):
        h.redirect_request(req, None, 302, "Found", {}, "https://unregistered.example.org/y")
    with pytest.raises(A.AccessRefused):
        h.redirect_request(req, None, 302, "Found", {}, "https://www.bls.gov/cew/")
    assert h.redirect_request(req, None, 302, "Found", {}, "https://www2.census.gov/z") is not None


def test_only_a_plain_robots_txt_is_exempt():
    assert A.is_robots_fetch("https://www2.census.gov/robots.txt")
    assert A.is_robots_fetch("https://data.bls.gov/robots.txt")
    for u in ("https://www2.census.gov/x/robots.txt", "https://www.bls.gov/robots.txt/../lau/x.xlsx",
              "https://www2.census.gov/robots.txt?x=1", "http://www2.census.gov/robots.txt"):
        assert not A.is_robots_fetch(u)


def test_every_planned_url_of_every_data_source_passes_or_is_a_named_refusal(monkeypatch):
    """Walk each adapter's planned URLs offline: each host has a terms basis, except the BLS series D-217 limits."""
    import importlib
    from pipeline.run import load_sources
    limited = {"bls_ppi_residential_inputs", "bls_laus_county"}
    monkeypatch.setattr(A, "_robots_text", lambda u: "")
    for s in load_sources(retrocast=True):
        ad = importlib.import_module(s["adapter"])
        req = getattr(ad, "requests", None)
        try:
            planned = [u for u, *_ in (req(s) if req else ad.files(s))]
        except Exception:  # adapters that resolve URLs at run time over the network are covered by the redirect check
            continue
        for u in planned:
            if s["id"] in limited:
                with pytest.raises(A.AccessRefused):
                    A.check(u)
            else:
                assert A.check(u), (s["id"], u)


def test_a_bandwidth_stop_or_network_failure_is_not_a_refusal(monkeypatch):
    from pipeline import bandwidth

    def stop(url, timeout=30, **k):
        raise bandwidth.BandwidthStop("per-run cap")
    monkeypatch.setattr("pipeline.http.open_url", stop)
    with pytest.raises(bandwidth.BandwidthStop):
        A.check("https://www2.census.gov/econ/bps/County/co2020a.txt")
    assert not A._ROBOTS  # not cached

    def down(url, timeout=30, **k):
        raise OSError("connection reset")
    monkeypatch.setattr("pipeline.http.open_url", down)
    with pytest.raises(A.RobotsUnavailable):
        A.check("https://www2.census.gov/econ/bps/County/co2020a.txt")
    assert not A._ROBOTS


def test_a_limited_source_keeps_its_previous_provenance_record(tmp_path):
    import json
    from pipeline import run as R
    (tmp_path / "provenance.json").write_text(json.dumps({"sources": [{"id": "bls_laus_county", "files": [{"sha256": "x"}], "output_sha256": "y"}]}))
    assert R._previous_record(tmp_path, "bls_laus_county")["output_sha256"] == "y"
    assert R._previous_record(tmp_path, "other") is None


def test_run_keeps_a_limited_sources_provenance_record(tmp_path, monkeypatch):
    """A non-frozen source refused by the guard (LAUS and PPI are frozen since D-218, so they never reach the guard)."""
    import json
    from pipeline import run as R
    proc = tmp_path / "processed"
    proc.mkdir()
    old = {"id": "fhfa_land_county", "name": "FHFA land", "files": [{"sha256": "x"}], "table": "fhfa_land_county", "output_sha256": "y"}
    (proc / "provenance.json").write_text(json.dumps({"mode": "live", "sources": [old]}))

    def refused(*a, **k):
        raise A.AccessRefused("https://www.fhfa.gov/x: disallowed by robots.txt (test)")
    monkeypatch.setattr(R, "acquire", refused)
    R.run(tmp_path, fixtures=False, only={"fhfa_land_county"})
    rec = next(x for x in json.loads((proc / "provenance.json").read_text())["sources"] if x["id"] == "fhfa_land_county")
    assert rec["output_sha256"] == "y" and rec["files"] == [{"sha256": "x"}] and rec["status"] == "limited (D-217)"


def test_a_redirect_target_passes_the_bandwidth_gate(monkeypatch):
    from pipeline import bandwidth
    monkeypatch.setattr(A, "_robots_text", lambda u: "")
    seen = []
    monkeypatch.setattr(bandwidth.Meter, "gate", lambda self, url, src: seen.append(url))
    http._CheckedRedirect().redirect_request(http.request("https://www2.census.gov/x"), None, 302, "Found", {}, "https://www2.census.gov/z")
    assert seen == ["https://www2.census.gov/z"]


def test_ai_agent_rule_refuses_in_the_general_guard(monkeypatch):
    """H24 (D-272): the AI-agent rule holds for every fetch, not only the law package's gate."""
    rules = {"https://www2.census.gov": "User-agent: GPTBot\nDisallow: /econ/\n",
             "https://data.census.gov": "User-agent: *\nAllow: /\nContent-Signal: search=yes, ai-train=no\n"}
    monkeypatch.setattr(A, "_robots_text", lambda u: rules[u.rsplit("/", 1)[0]])
    monkeypatch.setitem(A._GATED, "data.census.gov", "test")
    A.registry.cache_clear()
    with pytest.raises(A.AccessRefused, match="AI-agent rule.*GPTBot"):
        A.check("https://www2.census.gov/econ/bps/County/co2020a.txt")
    assert A.check("https://www2.census.gov/programs-surveys/x.txt")  # a path no AI agent is barred from
    with pytest.raises(A.AccessRefused, match="AI-agent rule.*ai-train=no"):
        A.check("https://data.census.gov/x")
    A.registry.cache_clear()


def test_crawl_delay_is_read_for_the_project_agent_or_every_agent(monkeypatch):
    rules = {"https://www2.census.gov": "User-agent: *\nCrawl-delay: 7\n", "https://data.transportation.gov": "User-agent: *\nDisallow:\n"}
    monkeypatch.setattr(A, "_robots_text", lambda u: rules[u.rsplit("/", 1)[0]])
    assert A.crawl_delay("https://www2.census.gov/x") == 0.0  # rules not read yet: no fetch from here
    A.check("https://www2.census.gov/econ/x.txt")
    A.check("https://data.transportation.gov/resource/x.json")
    assert A.crawl_delay("https://www2.census.gov/y") == 7.0
    assert A.crawl_delay("https://data.transportation.gov/y") == 0.0


def test_crawl_delay_is_the_floor_of_the_per_host_gap(monkeypatch, tmp_path):
    """bandwidth.acquire spaces requests to a host by its Crawl-delay, even where a per-host override is shorter."""
    from pipeline import bandwidth
    bandwidth.configure({**bandwidth.DEFAULTS, "per_host_min_interval_overrides": {"fs.usda.gov": 0.25}}, tmp_path / "bw")
    sleeps = []
    monkeypatch.setattr(bandwidth.time, "sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(A, "_robots_text", lambda u: "User-agent: *\nCrawl-delay: 5\n")
    try:
        A.robots_allows("https://www.fs.usda.gov/robots-check")
        m = bandwidth.meter()
        for _ in range(2):
            m.acquire("https://www.fs.usda.gov/rds/archive/x.zip")()
        assert sleeps and 4.5 < sleeps[-1] <= 5.0
    finally:
        bandwidth._meter = None


def test_a_slow_robots_read_does_not_block_other_hosts(monkeypatch):
    """D-272: no lock is held while robots.txt is fetched (a redirect needing another host's rules could deadlock)."""
    import threading
    gate, done = threading.Event(), threading.Event()

    def text(u):
        if "www2.census.gov" in u:
            gate.wait(5)
        return ""
    monkeypatch.setattr(A, "_robots_text", text)
    t = threading.Thread(target=A.robots_allows, args=("https://www2.census.gov/x",))
    t.start()
    other = threading.Thread(target=lambda: (A.robots_allows("https://data.transportation.gov/x"), done.set()))
    other.start()
    other.join(2)
    assert done.is_set()
    gate.set()
    t.join(5)


def test_a_crawl_delay_beyond_what_a_run_can_honour_is_refused(monkeypatch):
    monkeypatch.setattr(A, "_robots_text", lambda u: "User-agent: *\nCrawl-delay: 3600\n")
    with pytest.raises(A.AccessRefused, match="Crawl-delay 3600"):
        A.check("https://www2.census.gov/econ/x.txt")


def test_a_long_crawl_delay_is_honoured_only_inside_the_waiting_block(monkeypatch, tmp_path):
    """D-444: a 120 s Crawl-delay (Arizona's) is a rate, not a refusal: refused by default, allowed inside
    honour_long_crawl_delay(), and every request to the host is then spaced by the full delay; above the cap it stays refused."""
    from pipeline import bandwidth
    monkeypatch.setattr(A, "_robots_text", lambda u: "User-agent: *\nCrawl-delay: 120\n")
    monkeypatch.setattr(A, "_GATED", {"www.azleg.gov": "test basis"})
    url = "https://www.azleg.gov/ars/9/00470-01.htm"
    with pytest.raises(A.AccessRefused, match="Crawl-delay 120 s is longer than a run can honour \\(60 s"):
        A.check(url)
    with A.honour_long_crawl_delay():
        assert A.check(url) == "test basis"
        assert A.max_crawl_delay() == A.MAX_HONOURED_CRAWL_DELAY_S
    assert A.max_crawl_delay() == A.MAX_CRAWL_DELAY_S  # the block ends: back to the run limit
    with pytest.raises(A.AccessRefused):
        A.check(url)
    with pytest.raises(ValueError):
        A.honour_long_crawl_delay(A.MAX_HONOURED_CRAWL_DELAY_S + 1)
    bandwidth.configure(dict(bandwidth.DEFAULTS), tmp_path / "bw")
    sleeps = []
    monkeypatch.setattr(bandwidth.time, "sleep", lambda s: sleeps.append(s))
    try:
        m = bandwidth.meter()
        for _ in range(2):
            m.acquire(url)()
        assert sleeps and 119.0 < sleeps[-1] <= 120.0
    finally:
        bandwidth._meter = None
    monkeypatch.setattr(A, "_robots_text", lambda u: "User-agent: *\nCrawl-delay: 3600\n")
    A._ROBOTS.clear()
    with A.honour_long_crawl_delay(), pytest.raises(A.AccessRefused, match="Crawl-delay 3600"):
        A.check(url)


SNAP = "https://download.bls.gov/pub/time.series/cu/cu.data.1.AllItems"


@pytest.fixture()
def _empty_archive(monkeypatch, tmp_path):
    """No snapshot file archived yet (a fresh manifest), and download.bls.gov robots.txt as read: no rules (HTTP 404)."""
    monkeypatch.setenv("GLASSBOX_ARCHIVE_MANIFEST", str(tmp_path / "m.json"))
    monkeypatch.setattr(A, "_robots_text", lambda u: None)
    return tmp_path


def test_d296_a_listed_snapshot_file_passes_once(_empty_archive):
    assert "D-296" in A.check(SNAP)
    assert {u.rsplit("/", 1)[1] for u in A.BLS_SNAPSHOT_FILES} == {
        "cu.txt", "cu.series", "cu.data.1.AllItems", "cu.data.12.USHousing", "wp.txt", "wp.series", "wp.data.18.SpecialIndexes"}


def test_d296_an_archived_snapshot_file_is_refused(_empty_archive, monkeypatch):
    from pipeline import release_archive
    monkeypatch.setattr(release_archive, "load", lambda path=None: {"releases": [
        {"source_id": A.BLS_SNAPSHOT_SOURCE, "url": SNAP, "sha256": "ab" * 32}]})
    with pytest.raises(A.AccessRefused, match="one fetch only"):
        A.check(SNAP)


def test_d296_the_committed_snapshot_is_locked():
    """Every listed file is archived in the committed manifest, so none can be fetched again."""
    for u in A.BLS_SNAPSHOT_FILES:
        assert A.bls_snapshot_archived(u), u
        with pytest.raises(A.AccessRefused, match="one fetch only"):
            A.check(u)


def test_d296_a_different_cu_file_is_refused(_empty_archive):
    for bad in ("https://download.bls.gov/pub/time.series/cu/cu.data.0.Current",
                "https://download.bls.gov/pub/time.series/cu/cu.data.2.Summaries",
                "https://download.bls.gov/pub/time.series/cu/",
                SNAP + "?x=1", SNAP.replace("https://", "http://")):
        with pytest.raises(A.AccessRefused):
            A.check(bad)


def test_d296_other_bls_paths_are_refused(_empty_archive):
    for bad in ("https://download.bls.gov/pub/time.series/wp/wp.data.0.Current",
                "https://download.bls.gov/pub/time.series/pc/pc.series",
                "https://download.bls.gov/pub/time.series/la/la.data.0.CurrentU",
                "https://www.bls.gov/cpi/", "https://api.bls.gov/publicAPI/v1/timeseries/data/",
                "https://www.bls.gov/pub/time.series/cu/cu.data.1.AllItems"):
        with pytest.raises(A.AccessRefused):
            A.check(bad)


def test_d296_qcew_still_passes(_empty_archive):
    assert "D-217" in A.check("https://data.bls.gov/cew/data/api/2024/a/industry/2361.csv")
    assert "D-217" in A.check("https://data.bls.gov/cew/data/files/1995/csv/1995_annual_singlefile.zip")


def test_d296_robots_still_apply_to_the_snapshot_files(_empty_archive, monkeypatch):
    monkeypatch.setattr(A, "_robots_text", lambda u: "User-agent: *\nDisallow: /pub/\n")
    with pytest.raises(A.AccessRefused, match="disallowed"):
        A.check(SNAP)


# --------------------------------------------------------------------------- D-310: robots redirects within the organisation


class _Resp:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self.body


def _chain(monkeypatch, tmp_path, hops: dict[str, str], final: str = "User-agent: *\nDisallow: /private/\n"):
    """open_url replaced: each URL in `hops` answers 302 to its value; any other URL answers the final body."""
    import email.message
    seen = []

    def fake(url, timeout, follow_redirects=True, **k):
        assert follow_redirects is False
        seen.append(url)
        if url in hops:
            h = email.message.Message()
            h["Location"] = hops[url]
            raise urllib.error.HTTPError(url, 302, "Found", h, None)
        return _Resp(final.encode())
    monkeypatch.setattr(http, "open_url", fake)
    monkeypatch.setattr(A, "REDIRECT_LOG", tmp_path / "redirects.jsonl")
    return seen


def test_registrable_domain_rule():
    assert A.registrable_domain("gisdata.in.gov") == "in.gov" == A.registrable_domain("www.in.gov")
    assert A.registrable_domain("a.b.example.co.uk") == "example.co.uk"
    assert A.registrable_domain("gis.dnr.state.mn.us") == "dnr.state.mn.us"
    assert not A.same_organisation("gisdata.in.gov", "in.gov.example.org")
    assert not A.same_organisation("eoc.iowa.gov", "gis.ne.gov")


def test_same_domain_redirect_chain_is_followed_and_logged(monkeypatch, tmp_path):
    seen = _chain(monkeypatch, tmp_path, {"https://gisdata.in.gov/robots.txt": "https://www.in.gov/robots.txt",
                                          "https://www.in.gov/robots.txt": "/core/robots.txt"})
    text = A._robots_text("https://gisdata.in.gov/robots.txt")
    assert "Disallow: /private/" in text
    assert seen[-1] == "https://www.in.gov/core/robots.txt"
    log = [__import__("json").loads(x) for x in (tmp_path / "redirects.jsonl").read_text().splitlines()]
    assert [x["verdict"] for x in log] == ["followed", "followed"] and log[1]["to"] == "https://www.in.gov/core/robots.txt"
    assert not A.is_robots_fetch("https://www.in.gov/core/robots.txt")  # the approval ends with the read


def test_cross_domain_redirect_is_refused_and_logged(monkeypatch, tmp_path):
    _chain(monkeypatch, tmp_path, {"https://gis.ne.gov/robots.txt": "https://elsewhere.example.com/robots.txt"})
    with pytest.raises(A.AccessRefused, match="leaves the organisation"):
        A._robots_text("https://gis.ne.gov/robots.txt")
    assert "refused" in (tmp_path / "redirects.jsonl").read_text()


def test_more_than_five_redirects_are_refused(monkeypatch, tmp_path):
    hops = {f"https://eoc.iowa.gov/r{i}": f"https://eoc.iowa.gov/r{i + 1}" for i in range(7)}
    hops["https://eoc.iowa.gov/robots.txt"] = "https://eoc.iowa.gov/r0"
    _chain(monkeypatch, tmp_path, hops)
    with pytest.raises(A.AccessRefused, match="more than 5"):
        A._robots_text("https://eoc.iowa.gov/robots.txt")
    assert len((tmp_path / "redirects.jsonl").read_text().splitlines()) == 6


def test_http_to_https_on_the_same_host_is_followed_but_not_a_downgrade(monkeypatch, tmp_path):
    _chain(monkeypatch, tmp_path, {"http://gis.ne.gov/robots.txt": "https://gis.ne.gov/robots.txt"})
    assert A._robots_text("http://gis.ne.gov/robots.txt")
    _chain(monkeypatch, tmp_path, {"https://gis.ne.gov/robots.txt": "http://gis.ne.gov/robots.txt"})
    with pytest.raises(A.AccessRefused, match="not https"):
        A._robots_text("https://gis.ne.gov/robots.txt")


def test_robots_reads_and_downloads_verify_tls_against_the_same_bundle(monkeypatch):
    """D-444: robots.txt reads (follow_redirects=False) and urlopen() use the CA bundle download() uses, so a host whose
    root is only in the bundle is not misread as 'robots unavailable'; verification stays on."""
    import ssl
    import urllib.request
    ctx = ssl.create_default_context()
    monkeypatch.setattr(http, "_ssl_context", lambda: ctx)
    built = []
    real = urllib.request.build_opener

    def capture(*handlers):
        built.append(handlers)
        raise RuntimeError("stop before any request")
    monkeypatch.setattr(urllib.request, "build_opener", capture)
    monkeypatch.setattr(A, "is_robots_fetch", lambda u: True)
    with pytest.raises(RuntimeError, match="stop before any request"):
        http.open_url("https://example.test/robots.txt", timeout=5, follow_redirects=False)
    https = [h for h in built[0] if isinstance(h, urllib.request.HTTPSHandler)]
    assert https and https[0]._context is ctx and ctx.verify_mode == ssl.CERT_REQUIRED
    monkeypatch.setattr(urllib.request, "build_opener", real)
    assert any(isinstance(h, urllib.request.HTTPSHandler) for h in real(*http._https_handlers()).handlers)


# ---------------------------------------------------------------- D-444 narrow rule (Paul, 2026-11-30)
_R = A.NARROW_FILES["hcd_apr_table_a2"]
_FILE = f"https://{_R['file_host']}{_R['file_path']}?X-Amz-Signature=abc"
_PAGE = '<a href="' + _R["download_url"] + '">tablea2.csv</a> {"id":"' + _R["resource_id"] + '","last_modified":"2026-11-27T17:04:59"}'


@pytest.fixture()
def _narrow(monkeypatch, tmp_path):
    """The linking page and the download URL pass robots; the storage host's robots file cannot be read (HTTP 400)."""
    def robots(u):
        if A.NARROW_FILES["hcd_apr_table_a2"]["file_host"] in u:
            raise A.AccessRefused(f"{u}: robots unreadable (HTTP 400)")
        return ""
    monkeypatch.setattr(A, "_robots_text", robots)
    monkeypatch.setattr(A, "_GATED", {"data.ca.gov": "test basis", "publish.data.ca.gov": "test basis"})
    monkeypatch.setattr(A, "NARROW_LEDGER", tmp_path / "ledger.json")
    yield
    A.narrow_close("hcd_apr_table_a2")


def test_narrow_rule_allows_only_its_file_reached_by_its_redirect_after_the_linking_page(_narrow):
    with pytest.raises(A.AccessRefused):
        A.check(_FILE)  # before the linking page is read (no terms basis of its own, robots unreadable)
    assert A.narrow_open("hcd_apr_table_a2", fetch_page=lambda u: _PAGE) == "2026-11-27T17:04:59"
    with pytest.raises(A.AccessRefused):
        A.check(_FILE)  # not reached by the download URL's redirect
    with A.redirect_from(_R["download_url"]):
        assert A.check(_FILE).startswith("narrow rule hcd_apr_table_a2")
        for other in (f"https://{_R['file_host']}/ckan-cdt-prod/ckan-cdt-prod/resources/other/tablea.csv",
                      f"https://{_R['file_host']}/",
                      f"https://other.r2.cloudflarestorage.com{_R['file_path']}",
                      f"http://{_R['file_host']}{_R['file_path']}"):
            with pytest.raises(A.AccessRefused):
                A.check(other)
    with A.redirect_from("https://publish.data.ca.gov/dataset/x/resource/y/download/tablea.csv"), pytest.raises(A.AccessRefused):
        A.check(_FILE)  # a redirect from any other download URL
    A.narrow_close("hcd_apr_table_a2")
    with A.redirect_from(_R["download_url"]), pytest.raises(A.AccessRefused):
        A.check(_FILE)  # the rule ends with its block


def test_narrow_rule_keeps_a_refusal_on_the_linking_page_final(_narrow, monkeypatch):
    monkeypatch.setattr(A, "_robots_text", lambda u: "User-agent: *\nDisallow: /dataset/\n")
    with pytest.raises(A.AccessRefused, match="disallowed by"):
        A.narrow_open("hcd_apr_table_a2", fetch_page=lambda u: _PAGE)
    with A.redirect_from(_R["download_url"]), pytest.raises(A.AccessRefused):
        A.check(_FILE)


def test_narrow_rule_needs_the_link_and_allows_one_fetch_per_release(_narrow):
    with pytest.raises(A.AccessRefused, match="not linked"):
        A.narrow_open("hcd_apr_table_a2", fetch_page=lambda u: "<html>no link</html>")
    A.NARROW_LEDGER.write_text('{"fetches": [{"rule": "hcd_apr_table_a2", "release": "2026-11-27T17:04:59"}]}')
    with pytest.raises(A.AccessRefused, match="fetched once already"):
        A.narrow_open("hcd_apr_table_a2", fetch_page=lambda u: _PAGE)
