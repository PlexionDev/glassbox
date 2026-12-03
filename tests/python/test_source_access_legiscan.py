"""The LegiScan exception and client (D-442; Paul's ruling 2026-11-27). The robots exception covers the API endpoint of
api.legiscan.com only; a LegiScan call that fails leaves the key in no log line, error, record or file; the monthly
counter stops at 9,000. No network, no real key: the key here is a made-up string built at run time."""

from __future__ import annotations

import json
import logging
import os

import pytest

from bills import keys, legiscan
from pipeline import source_access

FAKE = "-".join(["ls", "test", "only", str(os.getpid())])


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(keys, "_keychain", lambda service: None)
    monkeypatch.setenv("LEGISCAN_API_KEY", FAKE)
    return keys.get_key("legiscan")


def test_exception_covers_the_api_endpoint_only():
    ok = "https://api.legiscan.com/?key=x&op=getMasterList&state=OH"
    assert source_access.robots_exempt_api(ok)
    for url in ["http://api.legiscan.com/?key=x&op=a",          # plain http
                "https://api.legiscan.com/",                    # no query
                "https://api.legiscan.com/other?op=a",          # another path
                "https://api.legiscan.com:8443/?op=a",          # another port
                "https://legiscan.com/?op=a",                   # the main site
                "https://www.legiscan.com/?op=a",
                "https://api.legiscan.com.example.test/?op=a",  # a lookalike host
                "https://v3.openstates.org/?op=a"]:             # any other host
        assert not source_access.robots_exempt_api(url), url
    assert set(source_access.ROBOTS_EXEMPT_API) == {"api.legiscan.com"}


def test_check_skips_robots_for_the_endpoint_and_nothing_else(monkeypatch):
    def no_robots(url):
        raise AssertionError("robots read for an exempt URL")
    monkeypatch.setattr(source_access, "robots_allows", no_robots)
    basis = source_access.check("https://api.legiscan.com/?key=x&op=getSessionList&state=OH")
    assert "robots not read" in basis and "D-442" in basis
    with pytest.raises(AssertionError):  # another path on the same host still reads robots
        source_access.check("https://api.legiscan.com/other?op=a")
    with pytest.raises(source_access.AccessRefused):  # https only, as for every host
        source_access.check("http://api.legiscan.com/?op=a")


def test_a_failed_call_leaves_the_key_nowhere(key, tmp_path, caplog, capsys):
    counter = tmp_path / "counter.json"

    def failing(url):
        assert url.startswith("https://") and FAKE in url  # the key travels in the URL, as LegiScan requires
        raise RuntimeError(f"HTTP Error 500 for {url}")
    with caplog.at_level(logging.DEBUG):
        d, row = legiscan.ls_get("getMasterList", {"state": "OH"}, key, transport=failing, counter=counter)
    logging.getLogger("t").error("row %s", row)
    print(row)
    assert d is None and row["verdict"] == "refused or error"
    text = json.dumps(row) + caplog.text + capsys.readouterr().out + counter.read_text()
    assert FAKE not in text and "[redacted]" in row["reason"]
    assert "key=" not in row["url"] and row["url"].startswith("https://api.legiscan.com/?op=getMasterList")
    # a saved response that echoed the key would be redacted too
    d, row = legiscan.ls_get("getMasterList", {"state": "OH"}, key, counter=counter,
                             transport=lambda url: json.dumps({"status": "OK", "masterlist": {"echo": FAKE}}).encode())
    assert d is not None and FAKE not in json.dumps(d)


def test_monthly_counter_stops_at_9000(key, tmp_path):
    counter = tmp_path / "counter.json"
    counter.write_text(json.dumps({"month": legiscan._month(), "queries": legiscan.MONTHLY_STOP}))
    with pytest.raises(legiscan.QuotaStop) as e:
        legiscan.ls_get("getMasterList", {"state": "OH"}, key, transport=lambda u: b"{}", counter=counter)
    assert "9000" in str(e.value) and FAKE not in str(e.value)


def test_masterlist_parser_and_cross_check_notes_never_merge():
    d = {"status": "OK", "masterlist": {
        "session": {"session_name": "2025-2026 Regular Session"},
        "0": {"number": "HB58", "title": "Recovery housing", "last_action": "Referred", "last_action_date": "2026-02-01", "status": 1, "url": "https://legiscan.com/OH/bill/HB58/2025"},
        "1": {"number": "SB9", "title": "Zoning for duplexes", "last_action": "Signed", "last_action_date": "2026-05-01", "status": 4, "url": "https://legiscan.com/OH/bill/SB9/2025"},
        "2": {"number": "HR3", "title": "Housing month", "status": 4}}}
    recs = legiscan.parse_masterlist(d, "oh")
    assert [r["number"] for r in recs] == ["HB 58", "SB 9"] and recs[1]["final"] == "enacted"
    shown = [{"id": "hb58", "number": "HB 58", "last_action_date": "2026-03-01"}]
    notes = legiscan.cross_check(shown, recs, lambda r: True)
    assert notes == ["SB 9: listed by LegiScan as a housing bill, not in the list shown", "HB 58: last action 2026-03-01 here, 2026-02-01 in LegiScan"]
    assert shown == [{"id": "hb58", "number": "HB 58", "last_action_date": "2026-03-01"}]  # nothing merged into the list
