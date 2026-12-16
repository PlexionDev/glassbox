"""First reading of new housing bills (f7/record, bills/first_reading.py): reach by the places a bill names, figures for
Pennsylvania only, the next session read through the watch's own channel and guard, the feed file, and nothing sent to
anyone. No network: the watch's fetch functions are replaced with stand-ins."""

from __future__ import annotations

import json

import pytest

from bills import first_reading as fr
from bills import watch


@pytest.fixture(scope="module")
def table():
    return json.loads(fr.COUNTIES.read_text())


def test_committed_bundle_and_feed_match_a_rebuild():
    assert fr.check() == []


def test_reach_statewide_county_and_pa_city_class(table):
    sw = fr.reach("pa", ["An Act amending the Municipalities Planning Code, providing for accessory dwelling units"], table)
    assert sw["statewide"] and len(sw["house"]) == 203 and len(sw["senate"]) == 50
    al = fr.reach("pa", ["providing for housing in Allegheny County"], table)
    assert not al["statewide"] and al["named"] == ["Allegheny County"]
    assert set(al["house"]) == set(table["states"]["PA"]["counties"]["Allegheny"]["house"])
    city = fr.reach("pa", ["applies to cities of the first class"], table)
    assert city["named"] == ["Philadelphia (city of the first class)"] and 0 < len(city["house"]) < 203
    ks = fr.reach("ks", ["zoning in Douglas County and Johnson County"], table)
    assert ks["named"] == ["Douglas County", "Johnson County"]


def test_build_lists_only_open_unreviewed_bills_and_figures_for_pennsylvania_only(monkeypatch):
    def fake_watch(abbr):
        return {"state": abbr.upper(), "check_date": "2027-01-12", "verdict": "read", "session": {"name": "s"}, "source": "official",
                "bills": [
                    {"id": "hb1", "number": "HB 1", "title": "zoning in Douglas County", "plain_title": None, "sponsor": "A", "chamber": "House",
                     "status": "In committee", "no_final_action": True, "encoded": None, "last_action": "Referred", "last_action_date": "2027-01-12",
                     "official_url": "https://example.test/hb1", "introduced": "2027-01-11", "first_seen": "2027-01-12",
                     "text": {"verdict": "read", "sha256": "abc"}},
                    {"id": "hb2", "number": "HB 2", "title": "housing", "no_final_action": False, "encoded": None, "official_url": "https://example.test/hb2"},
                    {"id": "hb3", "number": "HB 3", "title": "housing", "no_final_action": True, "encoded": "bills/definitions/x.json", "official_url": "https://example.test/hb3"},
                ]}
    mapped = {"printers_number": "1", "clause_count": 2, "not_modelled_total": 0, "text_sha256": "abc",
              "proposals": [{"id": "p1", "lever": "adu", "quote": "one accessory dwelling unit"}], "not_modelled": []}
    monkeypatch.setattr(fr, "_source_watch", lambda abbr: (fake_watch(abbr), {abbr: {"hb1": mapped}}, f"bills/watch/{abbr}.json"))
    b = fr.build()
    assert {x["id"] for x in b["bills"]} == {f"{a}-hb1" for a in fr.WORKING}
    for x in b["bills"]:
        assert x["figures"] is (x["state"] == "PA")
        assert x["introduced"] == "2027-01-11" and x["reading_posted"] == "2027-01-12"
        assert x["mapping"]["proposals"][0]["lever"] == "adu"
    ks = next(x for x in b["bills"] if x["state"] == "KS")
    assert ks["reach"]["named"] == ["Douglas County"]
    pa = next(x for x in b["bills"] if x["state"] == "PA")
    assert pa["reach"]["statewide"]  # Pennsylvania has no Douglas County
    feed = fr.feed(b)
    assert feed.count("<entry>") == 5 and 'term="PA-statewide"' in feed and 'term="KS-house-' in feed


def test_run_reads_the_next_session_through_the_watch_channel_only_after_the_current_one_ends(monkeypatch, tmp_path):
    calls = []

    def fake_fetch(rule):
        calls.append(rule["sessions"]["pa"]["record_session"])
        return [], {"reads": []}, None

    monkeypatch.setattr(fr, "legiscan_session", lambda abbr, cur: ({"name": "2027-2028 Regular Session", "record_session": "2027_0", "legiscan_session_id": 9999, "legiscan_session_name": "2027-2028 Regular Session", "ends": "2028-11-30"}, {"verdict": "read"}))
    monkeypatch.setattr(fr, "NEXT", tmp_path)
    monkeypatch.setattr(watch, "FETCH", {**watch.FETCH, "pa": fake_fetch, "nh": lambda rule: (None, {"reads": []}, "HTTP Error 404")})
    monkeypatch.setattr(watch, "fetch_texts", lambda abbr, w: None)
    monkeypatch.setattr(fr, "write", lambda: None)
    monkeypatch.setattr(fr.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(fr, "_today", lambda: "2026-08-01")  # neither session has ended: nothing is read
    fr.run()
    assert calls == [] and not list(tmp_path.iterdir())
    monkeypatch.setattr(fr, "_today", lambda: "2027-01-12")
    log = []
    fr.run(log)
    assert calls == ["2027_0"]
    assert json.loads((tmp_path / "pa.json").read_text())["verdict"] == "read"
    assert json.loads((tmp_path / "nh.json").read_text())["verdict"] == watch.HAND
    assert {r["state"] for r in log} == {"pa", "nh"}


def test_the_watch_files_and_rule_are_not_touched_by_the_next_session():
    rule = watch.load_rule()
    assert rule["sessions"]["pa"]["record_session"] == "2025_0"
    src = fr.__file__ and open(fr.__file__).read()
    assert "housing_rule.yaml" not in src.split("def run(")[1].split("def main(")[0].replace("rule = watch.load_rule()", "")


def test_nothing_is_sent_to_anyone():
    src = open(fr.__file__).read()
    for bad in ("smtplib", "mailto:", "twilio", "sendgrid", "requests.post", "urlopen("):
        assert bad not in src
    daily = (fr.ROOT / "bills" / "daily.py").read_text()
    assert "first_reading.run(fr_log)" in daily


LIST = {"status": "OK", "sessions": [
    {"session_id": 2200, "year_start": 2025, "year_end": 2026, "special": 0, "session_name": "2025-2026 Regular Session"},
    {"session_id": 2300, "year_start": 2025, "year_end": 2026, "special": 1, "session_name": "2025-2026 Special Session #1"},
]}


def _ls(monkeypatch, body):
    from bills import keys, legiscan
    monkeypatch.setattr(keys, "_keychain", lambda service: "k" * 32)
    monkeypatch.setattr(legiscan, "ls_get", lambda op, params, key, transport=None: (body, {"verdict": "read", "op": op, "state": params["state"]}))


def test_pennsylvania_session_id_comes_from_legiscan_list_never_typed_in(monkeypatch):
    import yaml
    assert "record_session" not in yaml.safe_load(fr.NEXT_RULE.read_text())["pa"]
    cur = watch.load_rule()["sessions"]["pa"]
    _ls(monkeypatch, LIST)
    found, row = fr.legiscan_session("pa", cur)
    assert found is None and row["note"] == fr.NOT_YET  # the list does not hold 2027 yet: nothing is guessed
    nxt = {**LIST, "sessions": LIST["sessions"] + [{"session_id": 2400, "year_start": 2027, "year_end": 2028, "special": 0, "session_name": "2027-2028 Regular Session"}]}
    _ls(monkeypatch, nxt)
    found, _ = fr.legiscan_session("pa", cur)
    assert found["record_session"] == "2027_0" and found["legiscan_session_id"] == 2400
    bad = {**nxt, "sessions": [dict(x, year_start=2024) if x["session_id"] == 2200 else x for x in nxt["sessions"]]}
    _ls(monkeypatch, bad)
    found, row = fr.legiscan_session("pa", cur)
    assert found is None and row["verdict"] == "not matched"  # the current session must match what the watch reads


def test_the_page_says_not_published_yet_when_the_list_lacks_the_session():
    b = json.loads(fr.APP.read_text()) if hasattr(fr, "APP") else fr.build()
    pa = b["states"]["PA"]
    assert pa["verdict"] != "read" and "not published yet" in pa["reason"] and "sealed" not in json.dumps(b).lower()
