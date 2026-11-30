"""Bill watch (D-442, bills/watch.py): parsers on saved official records, the written housing rule, change and
printer's-number flags, refusals kept as "checked by hand", and the app's file (no figures for bills not yet modelled).
No network: every record is a fixture cut from the official files read on 2026-11-26 (tests/fixtures/bill_watch)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from bills import watch

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "bill_watch"
ROOT_SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample" / "bill_watch"  # data files sit in data/sample/ (R4)
CHECK = {"checked_utc": "2026-11-26T18:00:00Z", "access": {"fixture": True}}


@pytest.fixture(scope="module")
def rule():
    return watch.load_rule()


@pytest.fixture(scope="module")
def pa():
    return watch.parse_pa((FIX / "pa_bill_history.xml").read_bytes())


@pytest.fixture(scope="module")
def nh(rule):
    files = {n: (FIX / "nh" / n).read_text() for n in watch.NH_FILES}
    return watch.parse_nh(files, rule["sessions"]["nh"])


@pytest.fixture(scope="module")
def ks():
    return watch.parse_ks(json.loads((FIX / "ks_bill_status.json").read_text()), "b2025_26")


ENCODED = {"hb2186": {"definition": "bills/definitions/hb2186.json", "printers_number": "3373", "status_as_of": "2026-10-16",
                      "last_action": "In the Senate: referred to Urban Affairs and Housing, June 5, 2026"},
           "sb1346": {"definition": "bills/definitions/sb1346.json", "printers_number": "1747", "status_as_of": "2026-10-16",
                      "last_action": "First consideration, July 12, 2026"}}


def test_pa_parser_reads_bills_not_resolutions(pa):
    ids = sorted(r["id"] for r in pa)
    assert ids == ["hb2186", "hb2187", "hb2428", "hb369", "sb1346"]  # the resolution in the fixture is skipped
    hb = next(r for r in pa if r["id"] == "hb2186")
    assert hb["number"] == "HB 2186" and hb["chamber"] == "House" and hb["sponsor"] == "Inglis"
    assert hb["printers_numbers"] == ["3373", "3173", "2842"]
    # the trailing "(Remarks see House Journal ...)" rows are not actions; the last action is the Senate referral
    assert hb["last_action"] == "Referred to URBAN AFFAIRS AND HOUSING, June 5, 2026" and hb["last_action_date"] == "2026-06-05"
    assert hb["url"] == "https://www.palegis.us/legislation/bills/2025/hb2186"
    sb = next(r for r in pa if r["id"] == "sb1346")
    assert sb["last_action_date"] == "2026-11-17" and sb["last_action"].startswith("Laid on the table")
    assert next(r for r in pa if r["id"] == "hb369")["final"] == "enacted"


def test_housing_rule_is_written_and_explained(rule, pa):
    by = {r["id"]: r for r in pa}
    text = lambda r: " ".join(x for x in (r["title"], r["plain_title"]) if x)  # noqa: E731
    assert watch.relevance(rule, "pa", text(by["hb2187"]), by["hb2187"]["subjects"]) == []  # tax information checks
    assert "title: housing" in watch.relevance(rule, "pa", text(by["hb2428"]), [])
    assert watch.relevance(rule, "pa", "An Act relating to landlord and tenant; accessory dwelling units", []) == []  # excluded term
    assert watch.relevance(rule, "nh", "relative to the definition of commercially-zoned land.", ["ZAP"])
    assert watch.relevance(rule, "nh", "relative to municipal data center zoning.", ["ZAP"]) == []


def test_build_flags_encoded_new_and_changed(rule, pa):
    first = watch.build_watch("pa", pa, rule, CHECK, None, ENCODED)
    assert [b["number"] for b in first["bills"]] == ["HB 369", "HB 2186", "HB 2428", "SB 1346"]
    assert all(b["change"] == "first check" for b in first["bills"])
    hb = next(b for b in first["bills"] if b["id"] == "hb2186")
    assert hb["encoded"] == "bills/definitions/hb2186.json" and hb["no_final_action"] and hb["status"] == "In the Senate"
    assert next(b for b in first["bills"] if b["id"] == "hb369")["status"] == "Enacted"
    checks = {e["bill"]: e for e in first["encoded_checks"]}
    assert checks["hb2186"]["new_printers_number"] is False and checks["hb2186"]["checked"] == "2026-11-26"
    assert checks["sb1346"]["last_action_date"] == "2026-11-17"
    # a new printer's number is flagged, never re-encoded
    enc = copy.deepcopy(ENCODED)
    enc["hb2186"]["printers_number"] = "3173"
    flagged = {e["bill"]: e for e in watch.build_watch("pa", pa, rule, CHECK, None, enc)["encoded_checks"]}["hb2186"]
    assert flagged["new_printers_number"] is True and flagged["current_printers_number"] == "3373"
    # against a previous check: a bill missing before is new; a moved last action is a change, by field
    prev = copy.deepcopy(first)
    prev["bills"] = [b for b in prev["bills"] if b["id"] != "hb2428"]
    next(b for b in prev["bills"] if b["id"] == "sb1346")["last_action_date"] = "2026-07-12"
    again = {b["id"]: b for b in watch.build_watch("pa", pa, rule, {**CHECK, "checked_utc": "2026-11-27T18:00:00Z"}, prev, ENCODED)["bills"]}
    assert again["hb2428"]["change"] == "new" and again["hb2428"]["first_seen"] == "2026-11-27"
    assert again["sb1346"]["change"] == "changed" and again["sb1346"]["changed_fields"] == ["last_action_date"]
    assert again["hb2186"]["change"] == "unchanged" and again["hb2186"]["first_seen"] == "2026-11-26"


def test_session_end_closes_open_bills(rule, pa):
    after = watch.build_watch("pa", pa, rule, {**CHECK, "checked_utc": "2026-12-01T12:00:00Z"}, None, ENCODED)
    hb = next(b for b in after["bills"] if b["id"] == "hb2428")
    assert hb["no_final_action"] is False and hb["status"] == "Did not pass: the session ended"


def test_nh_parser(rule, nh):
    by = {r["id"]: r for r in nh}
    assert set(by) == {"hb1010", "hb1004", "hb54", "hb1098"}
    assert by["hb1010"]["final"] == "enacted" and by["hb1010"]["sponsor"] == "Katelyn Kuttab"
    assert by["hb1010"]["last_action"].startswith("Signed by Governor") and by["hb1010"]["last_action_date"] == "2026-07-20"
    assert by["hb1098"]["final"] == "ended"  # died on the table
    assert by["hb54"]["url"].startswith("https://gc.nh.gov/bill_status/")
    w = watch.build_watch("nh", nh, rule, CHECK, None, {})
    listed = {b["id"]: b for b in w["bills"]}
    assert "hb54" not in listed  # alternative treatment centers: not a housing bill under the rule
    assert listed["hb1004"]["no_final_action"] is False  # interim study, after the session's recorded end


def test_ks_parser_and_died_rule(rule, ks):
    by = {r["id"]: r for r in ks}
    assert by["sb418"]["final"] == "enacted" and by["sb418"]["url"] == "https://www.kslegislature.gov/li/b2025_26/measures/sb418/"
    w = {b["id"]: b for b in watch.build_watch("ks", ks, rule, CHECK, None, {})["bills"]}
    assert "hb2678" not in w  # excluded term (cannabis)
    assert w["hb2096"]["no_final_action"] is False and w["hb2096"]["status"].startswith("Did not pass: died in")


def test_refusal_is_checked_by_hand():
    w = watch.hand_watch("in", "2026-11-26T18:00:00Z", {"robots": {"verdict": "refused"}}, "robots refused: an HTML page", None)
    assert w["verdict"] == watch.HAND and w["bills"] == [] and w["reason_plain"] and "guessed" in w["summary"]


ALLOWED_NEW = {"number", "title", "plain_title", "sponsor", "chamber", "status", "last_action", "last_action_date", "official_url", "change",
               "text_url", "text", "mapping"}


def test_app_file_carries_record_text_and_the_mapping_only():
    assert watch.check() == [], watch.check()
    app = json.loads(watch.APP_FILE.read_text())
    mapped = json.loads((watch.WATCH / "mapped.json").read_text())
    assert set(app["states"]) == {s.upper() for s in watch.STATES} - {s.upper() for s in watch.APP_HELD}
    assert "MT" not in app["states"]
    for st, s in app["states"].items():
        assert s["checked"] and s["verdict"] in ("read", watch.HAND)
        if s["verdict"] == watch.HAND:
            assert s["reason"] and not s["new_bills"]
        for b in s["new_bills"]:
            assert set(b) == ALLOWED_NEW, b
            # record text only outside the mapping: no number of any kind; figures come from the lever grid on screen
            assert all(v is None or isinstance(v, str) for k, v in b.items() if k != "mapping"), b
            assert b["official_url"].startswith("https://")
            if b["mapping"]:
                for p in b["mapping"]["proposals"]:
                    assert p["quote"] is None or len(p["quote"].split()) <= 14
                    assert set(p) >= {"lever", "value", "quote", "rule", "base"}
                    assert not isinstance(p["value"], float) or 0 < p["value"] <= 1  # a setting, never a figure
        for e in s["encoded"]:
            assert e["checked"] and e["last_action_date"]
    assert {e["bill"] for e in app["states"]["PA"]["encoded"]} == {"hb2155", "hb2185", "hb2186", "sb1346"}
    # every watched bill whose text was read went through the same written rules as an uploaded bill
    pa = json.loads((watch.WATCH / "pa.json").read_text())
    read = {b["id"] for b in pa["bills"] if b["no_final_action"] and not b["encoded"] and (b.get("text") or {}).get("verdict") == "read"}
    assert read == set(mapped["bills"]["PA"])
    assert mapped["mapper"]["file"] == "app/lib/billMapper.ts"


# ---------------------------------------------------------------------------------------------- batch 1 (D-442)
def test_mi_parser_on_the_saved_bill_summary(rule):
    recs = {r["id"]: r for r in watch.parse_mi((ROOT_SAMPLE / "mi_bill_summary.xlsx").read_bytes())}
    assert set(recs) == {"hb4001", "hb4002", "hb4027", "hb4028", "hb4049"}
    assert recs["hb4002"]["final"] == "enacted"  # a public act number
    assert recs["hb4001"]["last_action_date"] == "2025-02-04" and recs["hb4001"]["sponsor"] == "John Roth"
    assert recs["hb4027"]["subjects"] == ["Land use"]
    assert recs["hb4027"]["url"] == "https://www.legislature.mi.gov/Bills/Bill?ObjectName=2025-HB-4027"
    listed = {b["id"] for b in watch.build_watch("mi", list(recs.values()), rule, CHECK, None, {})["bills"]}
    assert "hb4027" in listed and "hb4001" not in listed


def test_nc_parser_on_the_saved_feed(rule):
    recs = {r["id"]: r for r in watch.parse_nc((FIX / "nc_last_action.rss").read_bytes())}
    assert set(recs) == {"hb2", "hb3", "hb209", "hb245"}  # the House resolution is skipped
    assert recs["hb3"]["final"] == "enacted" and recs["hb3"]["last_action"].startswith("Ch. SL")
    assert recs["hb2"]["last_action_chamber"] == "Senate" and recs["hb2"]["last_action_date"] == "2025-03-06"
    assert recs["hb245"]["url"] == "https://www.ncleg.gov/BillLookup/2025/H245" and recs["hb245"]["sponsor"] is None
    listed = {b["id"] for b in watch.build_watch("nc", list(recs.values()), rule, CHECK, None, {})["bills"]}
    assert {"hb209", "hb245"} <= listed and "hb2" not in listed


def test_held_states_stay_out_of_the_app_file():
    app = json.loads(watch.APP_FILE.read_text())
    assert not {s.lower() for s in app["states"]} & watch.APP_HELD
    for st in ("oh", "az", "in", "ok"):  # read from Open States, a third party, and labelled so
        w = watch.load_watch(st)
        assert w["verdict"] == "read" and w["source"] == watch.OS_SOURCE, st
        assert app["states"][st.upper()]["source"] == watch.OS_SOURCE


def test_text_links_pick_the_latest_printed_version_first():
    mi = watch.text_links("mi", (FIX / "mi_bill_page_links.html").read_text())
    assert mi[0][1] == "2025-HEBH-4027" and mi[-1][1] == "2025-HIB-4027"  # engrossed before introduced
    assert all(u.startswith("https://www.legislature.mi.gov/documents/2025-2026/") and u.endswith(".htm") for u, _ in mi)
    nc = watch.text_links("nc", (FIX / "nc_bill_page_links.html").read_text())
    assert [x[1] for x in nc] == ["H245v1", "H245v0"]
    assert watch.text_links("pa", "anything") == []


def test_visible_text_keeps_blocks_as_lines():
    t = watch.visible_text(b"<html><style>x{}</style><p>Sec. 1. A duplex is</p><p>a permitted use.</p><script>y()</script></html>")
    assert t == "Sec. 1. A duplex is\na permitted use.\n"


# ---------------------------------------------------------------------------------------------- batch 2 (D-442)
def test_fl_parser_on_the_saved_list():
    recs = watch.parse_fl((FIX / "fl_bill_list.html").read_bytes())
    assert [r["number"] for r in recs] == ["SB 12", "SB 14", "SB 16", "SB 18"]
    r = recs[0]
    assert r["last_action"] == "Filed" and r["last_action_date"] == "2026-08-07" and r["last_action_chamber"] == "Senate"
    assert r["sponsor"] == "Rodriguez" and r["url"] == "https://www.flsenate.gov/Session/Bill/2027/12"


def test_ma_parsers_on_the_saved_api_records(rule):
    d = json.loads((FIX / "ma_api.json").read_text())
    recs = {r["id"]: r for r in watch.parse_ma(d["documents"])}
    assert "h1283" in recs and all(not k.startswith("hd") for k in recs)  # docket-only items are skipped
    assert recs["h1283"]["sponsor"] == "Alice Hanlon Peisch" and recs["h1283"]["url"] == "https://malegislature.gov/Bills/194/H1283"
    x = watch.ma_status(recs["h1283"], d["H1283"]["detail"], d["H1283"]["history"])
    assert x["last_action_date"] == "2026-01-12" and x["last_action"].startswith("Bill reported favorably") and x["final"] is None
    assert x["inline_text"].startswith("\tChapter 93")
    assert any("accessory dwelling" in r["title"].lower() and watch.relevance(rule, "ma", r["title"], []) for r in recs.values())


def test_wi_parsers_on_the_saved_pages():
    recs = watch.parse_wi_list((FIX / "wi_asm_bills.html").read_bytes())
    assert [(r["number"], r["status_text"]) for r in recs] == [("AB 9", "A - Tabled"), ("AB 10", "A - Rules"), ("AB 1070", "A - Housing and Real Estate")]
    assert recs[0]["url"] == "https://docs.legis.wisconsin.gov/2025/proposals/reg/asm/bill/ab9"
    x = watch.wi_status(recs[0], (FIX / "wi_ab9_history.html").read_bytes())
    assert x["final"] == "ended" and x["last_action_date"] == "2026-03-23" and x["sponsor"] == "Dittrich"
    veto = watch.wi_status(recs[1], b'<tr><td class="date">5/13/2026 <abbr>Asm.</abbr></td><td class="entry">Failed to pass notwithstanding the objections of the Governor pursuant to Joint Rule 82</td></tr>')
    assert veto["final"] == "vetoed"


def test_states_without_an_allowed_list_are_checked_by_hand():
    for st in ("mn", "co"):
        w = watch.load_watch(st)
        assert w["verdict"] == watch.HAND and w["reason_plain"] and w["bills"] == [], st


# ---------------------------------------------------------------------------------------------- batch 3 (D-442)
def test_or_parsers_on_the_saved_odata():
    d = json.loads((FIX / "or_odata.json").read_text())
    recs = {r["id"]: r for r in watch.parse_or(d["measures"])}
    assert "hb4001" in recs and not any(k.startswith("hcr") for k in recs)  # resolutions skipped
    assert any(r["final"] == "enacted" for r in recs.values())  # a chapter number is enactment
    x = watch.or_status(recs["hb4001"], d["HB4001_history"])
    assert x["last_action"] == "In committee upon adjournment." and x["final"] == "ended" and x["last_action_date"] == "2026-03-06"
    assert recs["hb4001"]["url"] == "https://olis.oregonlegislature.gov/liz/2026R1/Measures/Overview/HB4001"


def test_ia_parsers_on_the_saved_pages():
    recs = {r["id"]: r for r in watch.parse_ia_list((FIX / "ia_allbills.html").read_bytes())}
    assert {"sf3", "sf4"} <= set(recs)
    assert recs["sf3"]["title"].startswith("designating certain county flood mitigation") and recs["sf3"]["sponsor"] == "Evans"
    x = watch.ia_status(recs["sf3"], (FIX / "ia_sf3_history.html").read_bytes())
    assert x["last_action"] == "Subcommittee recommends passage." and x["last_action_date"] == "2025-01-22" and x["final"] is None


def test_listing_stamp_ignores_other_states_and_sessions():
    import copy
    rule = watch.load_rule()
    other = copy.deepcopy(rule)
    other["subjects"]["zz"] = ["Anything"]
    other["sessions"] = {}
    assert watch.relevance_digest(other, "pa") == watch.relevance_digest(rule, "pa")
    other["include_terms"] = list(rule["include_terms"]) + ["parking lot"]
    assert watch.relevance_digest(other, "pa") != watch.relevance_digest(rule, "pa")


def test_new_mexico_asks_its_own_site_first_every_run(monkeypatch):
    seen = []
    monkeypatch.setattr(watch, "robots_row", lambda h: seen.append(h) or {"host": h, "verdict": "refused", "reason": "gaierror"})
    records, access, why = watch.FETCH["nm"](watch.load_rule())
    assert records is None and seen == list(watch.NM_HOSTS) and "not a refusal" in why
    assert "nm" in watch.OS_GAP_FILL and "nm" not in watch.OS_STATES
    monkeypatch.setattr(watch, "robots_row", lambda h: {"host": h, "verdict": "robots read", "root_allowed": True})
    assert "answers again" in watch.FETCH["nm"](watch.load_rule())[2]


def test_nv_parsers_on_the_saved_pages(rule):
    recs = watch.parse_nv_list((FIX / "nv_bill_list.html").read_bytes())
    assert [r["number"] for r in recs] == ["AB 1", "AB 2", "AB 3", "AB 80"]
    assert recs[1]["plain_title"].startswith("AN ACT relating to public employment") and recs[0]["title"].endswith("Department of Corrections")
    assert [r["number"] for r in recs if watch.relevance(rule, "nv", " ".join(x for x in (r["title"], r["plain_title"]) if x), [])] == ["AB 80"]
    st = watch.nv_status(recs[0], (FIX / "nv_overview_ab1.html").read_bytes())
    assert st["last_action_date"] == "2026-10-26" and st["last_action"].startswith("Prefiled") and st["final"] is None


def test_la_parsers_on_the_saved_pages():
    recs = watch.parse_la_list((FIX / "la_bill_list.html").read_bytes())
    assert [r["number"] for r in recs] == ["HB 1", "HB 2", "HB 3", "HB 4"]
    assert recs[0]["final"] == "enacted" and recs[3]["final"] is None and recs[3]["status_text"].startswith("Pending Senate")
    st = watch.la_status(recs[3], (FIX / "la_hb4_history.html").read_bytes(), 2026)
    assert st["last_action_date"] == "2026-05-18" and st["last_action_chamber"] == "Senate" and st["last_action"].startswith("Read second time")


def test_ky_parsers_on_the_saved_pages():
    recs = watch.parse_ky_list((FIX / "ky_house_bills_title.html").read_bytes())
    assert [r["number"] for r in recs] == ["HB 1", "HB 2", "HB 3"] and recs[0]["title"].startswith("implementing the federal education")
    st = watch.ky_status(recs[0], (FIX / "ky_hb1.html").read_bytes())
    assert st["last_action_date"] == "2026-03-17" and st["final"] == "enacted" and st["last_action"].startswith("delivered to Secretary of State")


def test_sd_parsers_on_the_saved_api_answers():
    import json
    recs = watch.parse_sd(json.loads((FIX / "sd_bills.json").read_text()), "2026")
    assert [r["number"] for r in recs] == ["HB 1001", "HB 1002", "HB 1003"]  # a resolution is not a bill
    st = watch.sd_status(recs[0], json.loads((FIX / "sd_actionlog_hb1001.json").read_text()))
    assert st["final"] == "enacted" and st["last_action_date"] == "2026-03-09" and st["last_action"] == "Signed by the Governor"


def test_hi_parser_on_the_saved_report():
    recs = watch.parse_hi((FIX / "hi_report_hb.html").read_bytes())
    assert [r["number"] for r in recs] == ["HB 1", "HB 2", "HB 4"]
    assert recs[0]["title"] == "Building codes" and recs[0]["last_action_date"] == "2025-02-05" and recs[0]["final"] is None


def test_hi_lists_by_title_not_by_the_summary(rule):
    """Hawaii's report carries a summary of each bill; the written rule reads titles only. Leaf blowers (land use in
    the summary), insurance (cooperative housing in the summary), higher education and self defense (dwelling) are
    not listed; a bill titled Housing is."""
    recs = {r["number"]: r for r in watch.parse_hi((FIX / "hi_report_summaries.html").read_bytes())}
    assert set(recs) == {"HB 30", "HB 74", "HB 91", "HB 255", "HB 851"}
    assert "land use" in recs["HB 30"]["summary"] and recs["HB 30"]["plain_title"] is None
    listed = {n for n, r in recs.items() if watch.relevance(rule, "hi", " ".join(x for x in (r["title"], r["plain_title"]) if x), [])}
    assert listed == {"HB 74"}


def test_vt_parser_on_the_saved_list(rule):
    import json
    recs = {r["number"]: r for r in watch.parse_vt(json.loads((FIX / "vt_house_bills.json").read_text())["data"])}
    assert set(recs) == {"H. 1", "H. 42", "H. 73"}
    assert recs["H. 1"]["final"] == "enacted" and recs["H. 1"]["last_action"] == "Act 44" and recs["H. 42"]["final"] is None
    assert watch.relevance(rule, "vt", recs["H. 73"]["title"], []) and not watch.relevance(rule, "vt", recs["H. 1"]["title"], [])


def test_wy_parser_on_the_saved_service_answer(rule):
    import json
    recs = {r["number"]: r for r in watch.parse_wy(json.loads((FIX / "wy_bills_2026.json").read_text()))}
    assert set(recs) == {"HB 1", "HB 2", "HB 77"}  # joint resolutions are not bills
    assert recs["HB 2"]["final"] == "enacted" and recs["HB 2"]["last_action"].startswith("Assigned Chapter Number")
    assert recs["HB 77"]["final"] == "ended" and recs["HB 77"]["last_action_date"] == "2026-02-10"


def test_nebraska_and_north_dakota_ask_their_own_sites_first(monkeypatch):
    seen = []
    monkeypatch.setattr(watch, "_read", lambda url, gap=0.0: (seen.append(url), (None, {"url": url, "verdict": "refused or error", "reason": "HTTPError 404"}))[1])
    monkeypatch.setattr(watch, "robots_row", lambda h: {"host": h, "verdict": "robots read", "root_allowed": True})
    for st in ("ne", "nd"):
        records, access, why = watch.FETCH[st](watch.load_rule())
        assert records is None and access["official_retry"] and "next run" in why
        assert st in watch.OS_GAP_FILL and st not in watch.OS_STATES
    assert seen == ["https://nebraskalegislature.gov/bills/", watch.ND_INDEX]
