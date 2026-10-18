"""New Hampshire adapter (LAW-MOTOR-BUILD.md L7; D-197): parsers, the fixture snapshot, clauses of enacted bills."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.law import clauses, nh

HERE = Path(__file__).resolve().parent
FX = HERE / "fixtures" / "nh"


def test_rsa_sections_split_whole_chapter_pages_with_source_notes():
    secs = {s["section"]: s for s in nh.rsa_sections((FX / "rsa_674_extract.htm").read_text())}
    assert {"674:16", "674:72", "674:84"} <= set(secs)
    s = secs["674:72"]
    assert s["heading"] == "Accessory Dwelling Units" and s["chapter"] == "674"
    assert s["text"].splitlines()[0].startswith("I. A municipality that adopts a zoning ordinance")
    assert "2025, 197:2" in s["effective"] and nh.source_years(s["effective"])[-1] == 2026


def test_bill_table_status_and_docket():
    rows = nh.lsr_rows("2026|2594|allowing x.|H|1|0|0|0|26-2594|HB  1079|HB1079|0210|PRP\n2026|2293|relative to y.|H|1|0|0|0|26-2293|HB  1006|HB1006||ZAP\n")
    assert rows["HB 1079"]["chapter"] == 210 and rows["HB 1006"]["chapter"] is None and rows["HB 1006"]["lsr"] == 2293
    st = nh.parse_status((FX / "hb1079_status_extract.htm").read_text())
    assert st["prime"]
    hist, versions = nh.parse_docket((FX / "hb1079_docket_extract.htm").read_text())
    assert [v["version"] for v in versions] == ["Introduced (HI)", "Passed the House (HA)", "Passed the Senate (SA)"]
    assert any("Chapter 210" in h["action"] for h in hist)


def test_bill_cites_amend_insert_and_repeal_forms():
    t = ("x Be it Enacted by the Senate and House of Representatives in General Court convened: 1 Heading. Amend RSA 674:72, IV to read as follows: IV. text. "
         "2 New Section. Amend RSA 674 by inserting after section 84 the following new section: 674:85 Definitions. In this subdivision: I. a. "
         "3 Repeal. RSA 674:16, VIII, relative to occupancy restrictions in residential dwellings, is repealed. "
         "4 Repeal. The following are repealed: I. RSA 674:79, relative to x. II. RSA 674:80, relative to y. 5 Effective Date. This act shall take effect 60 days after its passage.")
    assert nh.bill_cites(t) == ["674:72", "674:16", "674:79", "674:80", "674:85"]  # amending and repeal lines first, then added sections


def test_chaptered_final_version_sections_are_split_by_chapter_number():
    body = ("210:1 Accessory Dwelling Unit; Definition. Amend RSA 674:71, II-III to read as follows: II. \"Attached unit\" means a unit within an accessory dwelling unit. "
            "210:2 Effective Date. This act shall take effect 60 days after its passage.")
    clauses.SECTION_MARKERS["nh_ch210"] = r"(?:^|(?<=[.:]\s))(210:\d{1,3}) (?=[A-Z][^.]{1,120}?\.\s)"
    assert [lab for lab, _ in clauses.sections(body, "nh_ch210")] == ["210:1", "210:2"]
    assert [lab for lab, _ in clauses.sections("x: 674:82 Definitions. I. y.", "nh")] == [], "an RSA section number is not a bill section"


def test_fixture_snapshot_is_reproducible_and_honest(tmp_path, monkeypatch):
    committed = nh.FIXTURE_OUT.read_text()
    monkeypatch.setattr(nh, "FIXTURE_OUT", tmp_path / "s.json")
    nh.cmd_fixture()
    assert (tmp_path / "s.json").read_text() == committed, "rerun `uv run python -m pipeline.law.nh fixture`"
    snap = json.loads(committed)
    assert snap["fixture"] is True and snap["coverage"]["tier"] == "partial", "the fixture holds a few sections only"
    items = snap["coverage"]["items"]
    assert items["drafting_rules"]["status"] == "present" and "no drafting manual" in items["drafting_rules"]["note"]
    assert items["reach_map"]["status"] == "present" and all(r["covered"] == "y" for r in snap["records"]["reach"])
    charter = next(r for r in snap["records"]["reach"] if "49-B" in r["local_government_class"])
    assert charter["citation"]["section"] == "49-B:1" and "not a home-rule state" in charter["no_excluded_class"]
    hb1079 = next(b for b in snap["records"]["bill"] if b["number"] == "HB 1079")
    assert hb1079["enacted"] and all(c["enacted"] for c in snap["records"]["clause"] if c["source"] == hb1079["id"])
    assert all(c["source_version"] == hb1079["versions"][-1]["version"] for c in snap["records"]["clause"] if c["source"] == hb1079["id"]), "an enacted bill's clauses are its final text"
    conv = {r["id"]: r for r in snap["records"]["drafting_rule"]}
    assert conv["NH:nh_no_severability"]["observed_absent"] and conv["NH:nh_no_severability"]["observed_in"] == ["NH:2026:HB1079"]
    assert conv["NH:nh_effective_date_default"]["citation"] == {"code": "RSA", "section": "14:9-a", "quote": "All other laws shall take effect 60 days after the bill's passage."}
