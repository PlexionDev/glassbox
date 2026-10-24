"""Clause library rules (LAW-MOTOR-BUILD.md L3, §3c; D-186): segmentation, tags, parameters, provenance fields."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.law import clauses, states

HERE = Path(__file__).resolve().parent
FX = HERE / "fixtures" / "reference"


def test_sections_split_at_each_states_markers():
    wa = "NEW SECTION. Sec. 1. Findings text here. Sec. 2. RCW 36.70A.030 and 2021 c 254 s 6 are each amended."
    assert [l for l, _ in clauses.sections(wa, "wa")] == ["1", "2"]
    assert [l for l, _ in clauses.sections("SECTION 1. A. SECTION 2. B.", "or")] == ["1", "2"]
    assert [l for l, _ in clauses.sections("Sec. 1. x Sec. 2. y", "me")] == ["1", "2"]
    assert [l for l, _ in clauses.sections("§ 6301. Definitions. x § 6305 . Restrictions. y", "pa_title")] == ["6301", "6305"]


def test_subsections_follow_order_and_ignore_cross_references():
    t = "(1) A city shall allow X. (2) Except as provided in subsection (4) of this section, Y. (3) Z."
    assert [l for l, _ in clauses.subsections(t)] == ["1", "2", "3"]
    assert [l for l, _ in clauses.subsections("Heading. – I. One rule. II. Another rule.")] == ["I", "II"]
    assert clauses.subsections("No subsections here.") == [("", "No subsections here.")]


def test_tags_reform_type_function_and_parameters():
    t = clauses.tag("(1) A municipality shall allow at least one accessory dwelling unit of up to 1,000 square feet.")
    assert (t["reform_type"], t["function"], t["parameters"]["square_feet"], t["lever"]) == ("adu", "grant", [1000], "adu_by_right")
    t = clauses.tag("(2) A city may not require off-street parking for duplexes, triplexes or fourplexes.")
    assert t["reform_type"] == "missing_middle" and t["function"] == "preempt"
    assert clauses.tag('(a) "Cottage housing" means residential units on a lot.')["function"] == "define"
    t = clauses.tag("The application is deemed approved if the municipality does not act within 60 days.")
    assert t["reform_type"] == "permit_deadlines" and t["function"] == "deadline" and t["parameters"]["days"] == [60]
    assert clauses.tag("In a city with a population of at least 5,000 residents, duplex housing must be allowed.")["parameters"]["population"] == [5000]
    assert clauses.tag("Nothing here concerns housing.")["reform_type"] == "other"


def test_clause_text_is_verbatim_and_masked_states_get_no_lever(monkeypatch):
    from pipeline import no_inspection
    text = "Sec. 3. (1) A city must provide by ordinance for middle housing on all lots. (2) A city may not require parking for an accessory dwelling unit."
    prov = {"snapshot_date": "2026-10-18", "source_id": "wa_leg", "source_url": "https://lawfilesext.leg.wa.gov/x.pdf", "terms_ref": "pipeline/law/sources.json#wa_leg", "confidence": "official_text"}
    # live rule lifted (D-284): Washington gets its lever mapping
    live = clauses.records("WA", "WA:2023:HB1", "", text, "wa", 2023, True, prov)
    assert live[0]["lever"] == "missing_middle" and "lever_note" not in live[0]
    # the masking machinery, on the fixture rule (the D-157 list as it stood)
    monkeypatch.setenv(no_inspection.RULE_ENV, str(Path(__file__).resolve().parents[3] / "tests/fixtures/no_inspection_fixture.json"))
    for jur, lever_expected in (("WA", None), ("OR", "missing_middle")):
        recs = clauses.records(jur, f"{jur}:2023:HB1", "", text, "wa", 2023, True, prov)
        assert len(recs) == 2 and all(r["text"] in text for r in recs)
        assert recs[0]["lever"] == lever_expected and all(r["source"] == f"{jur}:2023:HB1" and r["year"] == 2023 and r["enacted"] for r in recs)
        assert ("lever_note" in recs[0]) == (jur == "WA")


def test_line_numbers_and_code_pages():
    assert states.strip_line_numbers(["(1) Except as provided 6", "any city must 7"]) == "(1) Except as provided 6 any city must 7"
    assert " ".join(states.strip_line_numbers(["RCW to read as follows: 1", "office estimates:2", "at least 25,000 3"]).split()) == "RCW to read as follows: office estimates: at least 25,000"
    cp = states.code_page((FX / "nh_rsa_674_73.html").read_text(), "RSA", "674:73")
    assert cp["heading"] == "Detached Accessory Dwelling Units" and states.years(cp["history"], "RSA") == [2016, 2025]
    assert states.years("En. Sec. 1, Ch. 502, L. 2023; amd. Sec. 1, Ch. 591, L. 2025.", "MCA") == [2023, 2025]


def test_reference_fixtures_are_reproducible(tmp_path, monkeypatch):
    from pipeline import no_inspection
    # the reference fixtures were built under the D-157 rule (WA and MT with no lever mapping): rebuilt on the fixture rule
    monkeypatch.setenv(no_inspection.RULE_ENV, str(Path(__file__).resolve().parents[3] / "tests/fixtures/no_inspection_fixture.json"))
    out = states.FIXTURE_OUT
    committed = {p.name: p.read_text() for p in out.glob("snapshot_*_fixture.json")}
    monkeypatch.setattr(states, "FIXTURE_OUT", tmp_path)
    states.cmd_fixture()
    assert {p.name: p.read_text() for p in tmp_path.glob("*.json")} == committed, "rerun `uv run python -m pipeline.law.states fixture`"
    tx = json.loads(committed["snapshot_tx_fixture.json"])
    assert tx["coverage"]["tier"] == "limited" and tx["records"]["clause"] == []


def test_renumbered_markers_split_and_nested_numbering_stays_whole():
    t = "(1) First rule applies here. (((2))) (3) Third rule after a renumbered marker. (4) Fourth rule."
    assert [l for l, _ in clauses.subsections(t)] == ["1", "3", "4"]
    t2 = "(a) A paragraph. (1) item one here. (2) item two here."
    assert clauses.subsections(t2) == [("", t2)], "a (1) under an (a) is not top level"
    t3 = "Section 110. Certain transmittals to governmental bodies.-- (1) First paragraph text. (2) Second paragraph text."
    assert clauses.subsections(t3)[0][0] == "intro"


def test_long_clauses_carry_a_split_note_and_lot_size_needs_a_lot_split():
    long = "(1) " + "A city may not require off-street parking for a duplex. " * 80
    cs = clauses.clauses_from(long, "single")
    assert cs and "split_note" in cs[0]
    assert clauses.tag("The subdivision or development is to be supplied with water.")["reform_type"] == "other"
    assert clauses.tag("A municipality shall allow a lot split into two lots.")["reform_type"] == "lot_size"
    assert clauses.tag("Developers may use below-grade areas for purposes such as parking.")["reform_type"] == "other"


def test_strip_line_numbers_tolerates_one_missing_number():
    assert " ".join(states.strip_line_numbers(["a line 1", "no number here", "third 3", "fourth 4"]).split()) == "a line no number here third fourth"
