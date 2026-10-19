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


def test_unregistered_host_is_refused():
    with pytest.raises(A.AccessRefused, match="no recorded terms basis"):
        A.check("https://www.freddiemac.com/pmms")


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
