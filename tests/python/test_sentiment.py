"""Sentiment family (D-193): acquisition through a fake gate, readers on tiny synthetic files, signals, the track A fit
and gate arithmetic, and the market pulse panel's masking. No network (R17): every byte is made here."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import openpyxl
import pytest

from pipeline.sentiment import acquire as A
from pipeline.sentiment import series as S
from pipeline.sentiment import signals as G
from pipeline.sentiment import tracka as T


class FakeGate:
    """Stands in for pipeline.sentiment.access.Gate (a copy of the law corpus gate): records calls, serves bytes from a dict, 404 for unknown URLs."""

    def __init__(self, pages: dict[str, bytes]):
        self.pages, self.checked, self.fetched = pages, [], []

    def check(self, src):
        self.checked.append(src["id"])
        return {"id": src["id"], "terms_unchanged": True}

    def fetch(self, src_id, url, retries=3):
        self.fetched.append(url)
        if url not in self.pages:
            raise RuntimeError(f"{url}: HTTP 404")
        return self.pages[url]

    def download(self, src_id, url, dest, retries=3):
        body = self.fetch(src_id, url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        return {"source_id": src_id, "url": url, "path": dest.name, "bytes": len(body), "sha256": "x", "retrieved_at": "t"}


def test_sources_registry_shape():
    srcs = A.load_sources()
    for sid in A.AUTOMATED:
        s = srcs[sid]
        assert s["access"] == "automated" and s["terms_page_sha256"] and s["robots_url"].startswith("https://")
        assert all(h in s["hosts"] for h in [s["robots_url"].split("/")[2]])
    assert {s["access"] for k, s in srcs.items() if k not in A.AUTOMATED} <= {"not_used", "limited"}
    assert not any("@" in json.dumps(s) for s in srcs.values()), "no email anywhere in the registry"


def test_article_list_and_slug():
    a = json.loads(A.ARTICLES.read_text())
    assert len(a["states"]) == 51 and a["registered"] == "2026-10-18"
    assert A.article_slug("Washington, D.C.") == "Washington%2C_D.C."
    assert A.article_slug("Short sale (real estate)") == "Short_sale_%28real_estate%29"
    assert A.last_complete_month(dt.date(2026, 10, 18)) == "2026093000"


def test_acquire_indeed_vintage_and_manifest(tmp_path):
    pages = {A.INDEED + p: b"date,state,indeed_job_postings_index\n" for p in
             ("US/aggregate_job_postings_US.csv", "US/state_job_postings_us.csv", "US/metro_job_postings_us.csv", "LICENSE")}
    g = FakeGate(pages)
    v = A.acquire("indeed_hiring_lab", g, dt.date(2026, 10, 18), base=tmp_path)
    m = json.loads((v / "manifest.json").read_text())
    assert g.checked == ["indeed_hiring_lab"] and len(m["files"]) == 4 and v.name == "2026-10-18"
    v2 = A.acquire("indeed_hiring_lab", g, dt.date(2026, 10, 18), base=tmp_path)
    assert v2.name == "2026-10-18-2", "a vintage is never overwritten"
    assert json.loads((tmp_path / "indeed_hiring_lab" / "latest.json").read_text())["vintage"] == "2026-10-18-2"


def test_acquire_wikipedia_records_404_as_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "wiki_titles", lambda: [("topic:housing_stress", "Foreclosure"), ("metro:1", "Nowhere metro")])
    end = A.last_complete_month(dt.date(2026, 10, 18))
    ok = f"{A.WIKI}Foreclosure/monthly/2015070100/{end}"
    g = FakeGate({ok: json.dumps({"items": [{"timestamp": "2016010100", "views": 5}]}).encode()})
    v = A.acquire("wikimedia_pageviews", g, dt.date(2026, 10, 18), base=tmp_path)
    m = json.loads((v / "manifest.json").read_text())
    assert len(m["files"]) == 1 and m["missing"][0]["group"] == "metro:1"
    assert S.wiki(v)["series"]["topic:housing_stress:Foreclosure"] == {"2016-01": 5}


def test_acquire_pulse_plan_reads_listings(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "HHP_YEARS", [2020])
    listing_y = b'<a href="wk1/">wk1/</a><a href="https://x/">x</a><a href="?C=N">s</a>'
    listing_p = b'<a href="housing1a_week1.xlsx">a</a><a href="housing1a_se_week1.xlsx">se</a><a href="housing1b_week1.xlsx">b</a>'
    pages = {f"{A.HHP}2020/": listing_y, f"{A.HHP}2020/wk1/": listing_p, f"{A.HHP_PAGES}tables.2020.html": b"<p>x</p>",
             f"{A.HHP}2020/wk1/housing1a_week1.xlsx": b"a", f"{A.HHP}2020/wk1/housing1b_week1.xlsx": b"b"}
    v = A.acquire("census_household_pulse", FakeGate(pages), dt.date(2026, 10, 18), base=tmp_path)
    names = sorted(p.name for p in (v / "raw").iterdir())
    assert names == ["2020_wk1_housing1a_week1.xlsx", "2020_wk1_housing1b_week1.xlsx", "tables.2020.html"], "standard-error files skipped"


def test_robots_redirect_same_site_only(monkeypatch):
    import urllib.error
    from email.message import Message
    from pipeline.sentiment import access

    calls = []

    def fake(self, url, fetch):
        calls.append(url)
        if url == "https://wikimedia.org/robots.txt":
            h = Message()
            h["Location"] = "https://www.wikimedia.org/robots.txt"
            raise urllib.error.HTTPError(url, 301, "moved", h, None)
        if url == "https://a.org/robots.txt":
            h = Message()
            h["Location"] = "https://evil.example/robots.txt"
            raise urllib.error.HTTPError(url, 301, "moved", h, None)
        raise urllib.error.HTTPError(url, 404, "nf", Message(), None)

    monkeypatch.setattr(access.Gate, "_get", fake)
    g = A.Gate()
    with pytest.raises(urllib.error.HTTPError) as e:
        g._get("https://wikimedia.org/robots.txt", None)
    assert e.value.code == 404 and calls[-1] == "https://www.wikimedia.org/robots.txt"
    with pytest.raises(RuntimeError):
        g._get("https://a.org/robots.txt", None)


def _pulse_book(path: Path, wording: str, yes: int, no: int):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for sh in ["US", "PA", "Philadelphia_Metro_Area"]:
        ws = wb.create_sheet(sh)
        grp = "Household currently caught up on rent payments" if wording == "caught_up" else "Last month’s payment status"
        ws.append(["Housing Table 1b. x"])
        ws.append(["Select characteristics", "Total", grp, grp, grp, "Occupied without rent"])
        ws.append([None, None, "Yes", "No", "Did not report"])
        ws.append([])
        ws.append(["Total", yes + no, yes, no, "-", 3])
    wb.save(path)


def test_pulse_reader_and_signal(tmp_path):
    raw = tmp_path / "v" / "raw"
    raw.mkdir(parents=True)
    _pulse_book(raw / "2021_wk30_housing1a_week30.xlsx", "caught_up", 90, 10)
    _pulse_book(raw / "2021_wk30_housing1b_week30.xlsx", "caught_up", 70, 30)
    _pulse_book(raw / "2020_wk1_housing1b_week1.xlsx", "paid_last_month", 50, 50)
    (raw / "tables.2021.html").write_text("<p>Week 30 Household Pulse Survey: May 12 – May 24 June 02, 2021 Detailed tables for Household Pulse "
                                          "Survey results taken during May 12, 2021 - May 24, 2021.</p>")
    p = S.pulse(tmp_path / "v")
    assert {r["state"] for r in p["rows"]} == {"US", "42"}, "metro sheets dropped"
    x = G.pulse_behind(p)
    assert x == {2021: {"42": pytest.approx(40 / 200)}}, "both tables pooled; 'paid last month' weeks not used"


def test_wiki_signals_zero_fill_and_demean():
    ser = {f"{y}-{m:02d}": 10 for y in (2016, 2017) for m in range(1, 13)}
    ser2 = {k: (20 if k.startswith("2017") else 10) for k in ser}
    del ser["2017-03"]  # omitted month counts as 0
    d = {"series": {"topic:housing_stress:A": ser, "state:42": ser, "state:33": ser2}, "groups": {"topic:housing_stress": ["topic:housing_stress:A"]}}
    import math
    assert G.wiki_stress(d)[2017]["42"] == pytest.approx(math.log(110 / 120))
    w = G.wiki_state(d)[2017]
    assert w["42"] + w["33"] == pytest.approx(0.0) and w["33"] > w["42"]


def test_indeed_q4_needs_full_quarters():
    days = lambda y: [(f"{y}-{m:02d}-{d:02d}", v) for m, v in ((10, 100.0), (11, 100.0), (12, 100.0)) for d in range(1, 29)]
    d = {"states": {"42": days(2021) + [(a, 110.0) for a, _ in days(2022)]}}
    import math
    assert G.indeed_q4(d) == {2022: {"42": pytest.approx(math.log(1.1))}}


def test_fit_recovers_slope_and_respects_rolling_origin():
    x = {o: {s: (i - 2) * 0.1 for i, s in enumerate(["01", "02", "04", "05", "06"])} for o in (2020, 2021, 2022)}
    rows = [{"o": o, "s": s, "h": h, "a": 100 * 2.718281828 ** (0.5 * x[o][s]), "m": 100} for o in (2020, 2021) for s in x[o] for h in (1, 2)]
    f = T.fit(rows, x, {2020, 2021, 2022}, 2022, "01")
    assert f["gamma"] > 0 and f["n"] == 12  # rows with o + h <= 2022, state 01 left out: 2020 h1, h2 and 2021 h1
    assert T.fit(rows, x, {2020}, 2020, None)["gamma"] == 0.0, "no row is public before the first origin"
    assert T.level({"gamma": 0.5, "xbar": 0.0, "sd": 0.1}, None) == 0.0


def test_boot_is_state_block_and_deterministic():
    rows = {s: [{"v": i}] for i, s in enumerate("abcd")}
    f = lambda rs: sum(r["v"] for r in rs) / len(rs)
    assert T.boot(f, rows, reps=200) == T.boot(f, rows, reps=200) > 0


def test_track_c_turning_points_and_cycles():
    from pipeline.sentiment import track_c as C
    s = {2000: 100, 2001: 130, 2002: 160, 2003: 120, 2004: 90, 2005: 95, 2006: 150, 2007: 100, 2008: 80, 2009: 120}
    pts = C.turning_points(s, 2000)
    assert pts == [(2000, "trough"), (2002, "peak"), (2004, "trough"), (2006, "peak"), (2008, "trough")]
    assert C.complete_cycles(pts, 2000, 2009) == 2 and C.complete_cycles(pts, 2003, 2009) == 1
