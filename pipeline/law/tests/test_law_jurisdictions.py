"""All 51 jurisdictions (LAW-MOTOR-BUILD.md L8; D-198): the config, the shared framework's parsers and honest tiers."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline.law import jurisdictions as J

HERE = Path(__file__).resolve().parent
CFG = J.load_config()
SOURCES = {s["id"]: s for s in json.loads((HERE.parent / "sources.json").read_text())["sources"]}


def test_config_covers_50_states_and_dc_once_each_with_an_adapter():
    js = CFG["jurisdictions"]
    assert len(js) == 51 and len({j["abbr"] for j in js}) == 51 and len({j["fips"] for j in js}) == 51
    assert any(j["abbr"] == "DC" for j in js)
    assert {j["adapter"] for j in js} <= {"pa", "nh", "generic", "limited"}
    assert [j["abbr"] for j in js if j["adapter"] in ("pa", "nh")] == ["NH", "PA"]


def test_every_limited_jurisdiction_is_explained_and_every_generic_source_was_reviewed():
    for j in CFG["jurisdictions"]:
        if j["adapter"] == "limited":
            assert len(j["limited"]["reason"]) > 40 and j["limited"].get("evidence"), j["abbr"]
        if j["adapter"] == "generic":
            s = SOURCES[j["source"]]
            assert s["access"] == "automated", j["abbr"]
            assert s["robots_result"].startswith("Checked 2026-10-18") or "Re-checked" in s["robots_result"] or s["id"] in ("wa_leg", "or_leg", "mt_leg", "me_leg"), j["abbr"]
            assert j["statutes"] and all(d.get("urls") or d.get("url") for d in j["statutes"])
            hosts = {u.split("/")[2] for d in j["statutes"] for u in (d.get("urls") or [d["url"]])}
            assert hosts <= set(s["hosts"]), j["abbr"]


def test_robots_quote_keeps_the_star_group_and_ai_agent_lines_only():
    txt = "User-agent: Foo\nDisallow: /x\n\nUser-agent: *\nCrawl-delay: 30\nDisallow: /a\n\nUser-agent: ClaudeBot\nDisallow: /\n"
    assert J.robots_quote(txt) == ["User-agent: *", "Crawl-delay: 30", "Disallow: /a", "User-agent: ClaudeBot", "Disallow: /"]


def test_split_sections_by_heading_pattern_scope_and_single_page():
    lines = ["Title 31", "31-23-301. Grant of power.", "(1) For the purpose of promoting health, safety, morals, or the general welfare", "31-23-302. Districts.",
             "Body of section three hundred two, long enough to keep.", "31-24-101. Other.", "Body of another article that the scope leaves out entirely."]
    got = J.split_sections(lines, {"id": "x", "split": r"^(31-2\d-\d+)\. (.+)$", "scope": r"^31-23-3"})
    assert [s["section"] for s in got] == ["31-23-301", "31-23-302"] and got[0]["heading"] == "Grant of power"
    page = ["Menu", "Home", "§4352. Zoning ordinances", "A municipality may adopt a zoning ordinance under its home rule authority.", "SECTION HISTORY", "PL 1989"]
    one = J.split_sections(page, {"id": "y", "single": r"^§(\d+)\. (.+)$", "start": r"^§\d+\. ", "end": r"^SECTION HISTORY"})
    assert one == [{"section": "4352", "heading": "Zoning ordinances", "text": "§4352. Zoning ordinances\nA municipality may adopt a zoning ordinance under its home rule authority."}]


def test_follow_links_stay_on_the_source_hosts_and_https():
    page = b'<a href="45-24-27.htm">x</a><a href="https://evil.example/45-24-28.htm">y</a><a href="45-24-27.htm">dup</a>'
    doc = {"follow": {"rx": r'href="([^"]*45-24-\d+\.htm)"'}}
    assert J.follow_links(page, doc, "https://webserver.rilegislature.gov/Statutes/TITLE45/45-24/INDEX.htm", ["webserver.rilegislature.gov"]) == [
        "https://webserver.rilegislature.gov/Statutes/TITLE45/45-24/45-24-27.htm"]
    tpl = {"follow": {"in": "text", "rx": r"§(8A-7-\d+)\. ", "template": "https://code.wvlegislature.gov/{1}/"}}
    assert J.follow_links(b"<p>\xc2\xa78A-7-1. Authority</p>", tpl, "https://code.wvlegislature.gov/8A-7/", ["code.wvlegislature.gov"]) == ["https://code.wvlegislature.gov/8A-7-1/"]


def test_tiers_are_honest():
    gen = {"adapter": "generic", "statute_scope": "x"}
    items = J.items_for(gen, [{"id": "a"}], [], 1, 1, None)
    assert items["zoning_enabling_statutes"]["status"] == "partial" and J.coverage_tier(items) == "partial"
    assert all(items[k]["status"] == "not_collected" for k in ("introduced_bills", "drafting_rules", "reach_map"))
    assert J.coverage_tier(J.items_for(gen, [], [], 0, 1, None)) == "limited", "a generic adapter that collected nothing is not presented as partial"
    lim = {"adapter": "limited", "limited": {"reason": "robots disallow"}}
    assert J.coverage_tier(J.items_for(lim, [], [], 0, 0, None)) == "limited"


def test_text_guard_cuts_navigation_and_annotations_and_refuses_what_remains():
    import pytest
    lines = ["§46-4 County zoning. (a) This section and any ordinance adopted under it shall apply.", "(b) More statute text here.", "Cross References", "Case Notes", "Some court case."]
    got = J.split_sections(lines, {"id": "h", "single": r"^§(46-4) (.+)$", "start": r"^§46-4 "})
    assert "Case Notes" not in got[0]["text"] and got[0]["text"].endswith("(b) More statute text here.")
    with pytest.raises(ValueError):
        J.split_sections(["§1. Title. A municipality may zone.", "body Forgot Password? here"], {"id": "x", "single": r"^§(\d+)\. (.+)$", "start": r"^§\d+\."})


def test_ai_agent_rule_blocks_named_ai_crawlers_and_content_signals():
    txt = "User-agent: *\nAllow: /\n\nUser-agent: Applebot\nDisallow: /\n"
    assert J.ai_agent_block(txt, ["https://x.gov/statutes/1"]), "Applebot governs Applebot-Extended"
    assert J.ai_agent_block("User-agent: *\nContent-signal: search=yes,ai-train=no\nAllow: /\n", ["https://x.gov/a"])
    assert J.ai_agent_block("User-agent: *\nDisallow: /private/\n", ["https://x.gov/statutes/1"]) == []
    g = J.access.Gate()
    g.robots_text["x.gov"] = txt
    import pytest
    with pytest.raises(PermissionError, match="not checked"):  # the Gate itself refuses (test_the_gate_refuses_an_ai_blocked_url_itself)
        J.ai_guarded_download(g, "s", "https://x.gov/statutes/1", Path("/nonexistent"))
    with pytest.raises(PermissionError, match="not (read|checked)"):
        J.ai_guarded_download(J.access.Gate(), "s", "https://y.gov/a", Path("/nonexistent"))


def test_no_editorial_note_or_site_text_in_any_stored_snapshot():
    """Over the real stored pages (data/law/<st>/latest.json, when acquired): no statute section holds a compiler's,
    reviser's or code editor's note, cross references, annotations or site text (pipeline/law/text_guard.json)."""
    import pytest
    from pipeline.law import guard
    root = HERE.parents[2] / "data" / "law"
    snaps = sorted(root.glob("*/latest.json"))
    if not snaps:
        pytest.skip("no stored snapshots (make law-data)")
    bad = []
    for latest in snaps:
        snap = json.loads((latest.parent / json.loads(latest.read_text())["snapshot"]).read_text())
        bad += [f"{s['id']}: {guard.forbidden(s['text'])!r}" for s in snap["records"]["statute_section"] if guard.forbidden(s["text"])]
        # a section cut mid-sentence (its closing cross-reference lost) ends on a dangling phrase
        bad += [f"{s['id']}: ends mid-sentence" for s in snap["records"]["statute_section"] if re.search(r"(pursuant to|ascribed to it in|\b(under|to|of|and|or|ORS|NRS)|,)\s*$", s["text"])]
        # a heading that starts lowercase or with ',' is a wrapped cross-reference taken for a section ('(a) ...' headings are
        # Maryland's first text line, kept)
        bad += [f"{s['id']}: heading {s['heading'][:30]!r}" for s in snap["records"]["statute_section"] if re.match(r"[a-z,]", s.get("heading") or "") and not re.match(r"through .* reserved", s.get("heading") or "")]
        # an NRS section ends with its history note, '(Added to NRS ...)' or '[...]': nothing may follow it
        if snap["jurisdiction"]["abbr"] == "NV":
            bad += [f"{s['id']}: text after the history note" for s in snap["records"]["statute_section"] if not re.search(r"[)\]]\s*$", s["text"])]
        # an Iowa section ends with its source note or Acts credits (or a repeal line); nothing may follow them
        if snap["jurisdiction"]["abbr"] == "IA":
            bad += [f"{s['id']}: text after the history note" for s in snap["records"]["statute_section"]
                    if not re.search(r"(\]|Acts, (?:\d(?:st|nd|rd|th) Ex, )?ch \d+, §\s?\d+[A-Z]?(?:\s*[,–-]\s*\d+[A-Z]?)*|Repealed by .+ \.)\s*$", s["text"])]
    assert bad == [], bad[:10]


def test_guard_cuts_editorial_markers_anywhere_in_a_line():
    from pipeline.law import guard
    assert guard.clean("§ 1. Title. Text of the law. [1967 c 119] PDF RCW") == "§ 1. Title. Text of the law. [1967 c 119]"
    assert guard.clean("108. Text.\n(108 added 2008)\nCompiler's Note: Section 6 of Act 39") == "108. Text.\n(108 added 2008)"
    assert guard.clean("414.1 Powers. Text. 2024 Acts, ch 1174 Referred to in §364.3") == "414.1 Powers. Text. 2024 Acts, ch 1174"
    assert guard.clean("76-2-301 Municipal zoning authorized\nMontana Code Annotated 2025\nBody.") == "76-2-301 Municipal zoning authorized\nBody."
    assert guard.forbidden("text\nNote: 197.012 was enacted") and guard.forbidden("Revisor's Note:")


def test_a_failed_acquisition_exits_non_zero_and_is_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(J, "STATUS", tmp_path / "acquire_status.json")
    def boom(*a, **k):
        raise RuntimeError("HTTP 503")
    monkeypatch.setattr(J, "acquire_one", boom)
    assert J.cmd_acquire("2026-10-19", {"AK"}) == 1
    st = json.loads((tmp_path / "acquire_status.json").read_text())["jurisdictions"]["AK"]
    assert st["ok"] is False and st["attempt_date"] == "2026-10-19" and "HTTP 503" in st["detail"]


def test_a_note_in_the_middle_of_a_section_is_excised_not_the_text_after_it():
    import pytest
    from pipeline.law import guard
    t = "4364-B. Accessory dwelling units\n1-A. First rule.\nRevisor's Note:\n(Subsection 1-A ... REALLOCATED)\n1-B. Second rule stays.\n2. Third rule stays."
    assert guard.clean(t) == "4364-B. Accessory dwelling units\n1-A. First rule.\n1-B. Second rule stays.\n2. Third rule stays."
    wi = "62.23(3)(b) (b) The commission may adopt.\nEffective date note NOTE: Par. (b) is amended.\nEffective date text (b) Future text.\n62.23(4) (4) Miscellaneous powers."
    assert guard.clean(wi) == "62.23(3)(b) (b) The commission may adopt.\n62.23(4) (4) Miscellaneous powers."
    with pytest.raises(guard.TextLoss):
        guard.clean("1. A rule.\nCompiler's Note: x\n" + "unlabelled statute text " * 400, "test")


def test_every_cut_marker_is_also_forbidden():
    import re
    from pipeline.law import guard
    for alt in ["NOTES:", "Reviser's note", "Reviser’s note", "Revisor's Note", "Compiler’s Note", "Cross references:", "Cross References", "Effective date note",
                "Referred to in §", "Similar provisions, see", "Similar provision on fireworks, see", "See Code editor", "See Preface to Oregon Revised Statutes", "PDF RCW",
                "Iowa Code 2026, Chapter 414", "Effective date text"]:
        assert guard.forbidden(f"text {alt} more"), alt
    assert guard.GUARD["cut_marker"] in guard.FORBID_SOURCE and guard.GUARD["line_start_marker"] in guard.FORBID_SOURCE


def test_an_ors_note_quoting_session_law_ends_the_section():
    from pipeline.law import guard
    t = ("197.022 Policy considerations. Text of the statute. [2005 c.22 §1]\nNote: Sections 2 and 5, chapter 217, Oregon Laws 2021, provide:\n"
         "Sec. 2. (1) As used in this section: quoted session law.\n(2) More quoted session law.\nSec. 5. Still quoted session law.")
    assert guard.clean(t) == "197.022 Policy considerations. Text of the statute. [2005 c.22 §1]"


def test_every_resumable_note_is_also_a_cut_marker():
    from pipeline.law import guard
    for alt in ["Revisor's Note", "Revisor’s Note", "Effective date note"]:
        assert guard.RESUMABLE.match(alt) and guard.CUT_MARKER.search(alt), alt


def test_trailing_headings_one_word_and_with_numbers_are_removed():
    from pipeline.law import guard
    for tail in ("LAND", "APPEALS", "OR MORE BUT LESS THAN 700,000"):
        assert guard.clean(f"278.0259 Rule.\n(1) Text here.\n{tail}") == "278.0259 Rule.\n(1) Text here.", tail
    assert guard.clean("Text.\nLast updated October 1, 2026 at 3:12 PM") == "Text." and guard.clean("Text.\nPage No. 3") == "Text."


def test_the_gate_refuses_an_ai_blocked_url_itself():
    import pytest
    g = J.access.Gate()
    src = {"id": "s", "hosts": ["x.gov"]}
    g.cleared["s"] = {"src": src, "entry": {}}
    txt = "User-agent: *\nAllow: /\n\nUser-agent: ClaudeBot\nDisallow: /\n"
    g.robots["x.gov"], g.robots_text["x.gov"] = J.access.parse_robots(txt), txt
    with pytest.raises(PermissionError, match="AI-agent rule"):
        g.allowed("s", "https://x.gov/statutes/1")


def test_the_gate_fails_closed_when_the_robots_text_is_missing():
    import pytest
    g = J.access.Gate()
    src = {"id": "s", "hosts": ["x.gov"]}
    g.cleared["s"] = {"src": src, "entry": {}}
    g.robots["x.gov"] = J.access.parse_robots("User-agent: *\nAllow: /\n")
    with pytest.raises(PermissionError, match="robots text"):
        g.allowed("s", "https://x.gov/statutes/1")


def test_iowa_editorial_references_after_the_acts_credits_are_removed():
    import pytest
    doc = json.loads((Path(J.__file__).parent / "jurisdictions.json").read_text())
    ia = next(d for j in doc["jurisdictions"] if j["abbr"] == "IA" for d in j["statutes"])
    body = "1. The board shall act within thirty days."
    for tail in ("Terms for additional members, see §414.25", "Nuisances in general, chapter 657", "Subsection 2 amended"):
        for hist in ("[C24, 27, § 6459; C81, §414.8 ] 2005 Acts, ch 66, §1", "2024 Acts, ch 1106, §1 ; 2025 Acts, ch 30, §71", "[ C81, §414.25 ] 2005 Acts, ch 66, §3, 4"):
            got = J.split_sections([f"414.8 Board of adjustment. {body} {hist} {tail}"], ia)
            assert got[0]["text"].endswith(hist.split()[-1]) and tail not in got[0]["text"], (hist, tail)
    got = J.split_sections([f"414.8 Board of adjustment. {body} 2007 Acts, 1st Ex, ch 1, §5 ; 2008 Acts, ch 2, §1 Subsection 2 amended"], ia)
    assert got[0]["text"].endswith("2008 Acts, ch 2, §1"), got  # extraordinary-session credits are part of the note
    got = J.split_sections([f"414.8 Board of adjustment. {body} 2005 Acts, ch 66"], ia)
    assert got[0]["text"].endswith("2005 Acts, ch 66"), got  # a credit the pattern does not read is kept, not cut with its note
    # a remainder that is statute text (long, or holding a sentence end: a credit cited inside the body): stop, do not drop it
    for text in (f"{body} 2005 Acts, ch 66, §1 " + "More statute text follows here " * 20,
                 f"{body} 2005 Acts, ch 66, §1, applies to appeals filed after July 1, 2005. 2. The board shall keep minutes. 2006 Acts, ch 10, §2",
                 f"{body} 2005 Acts, ch 66, §1 applies to the board of adjustment 2006 Acts, ch 10, §2"):
        with pytest.raises(ValueError, match="after the history note"):
            J.split_sections([f"414.8 Board of adjustment. {text}"], ia)


def test_nrs_subheadings_after_the_history_note_are_removed():
    doc = {"id": "NRS-278", "split": r"^NRS (278\.\d+)\s+([A-Z“\"].+)$", "after_history": r"\)\s*$"}
    for tail in (["DIVISIONS OF LAND", "Subdivision of Land: General Provisions"], ["Agency’s Powers"], ["Deed Restrictions in Unincorporated Areas", "of Certain Counties"],
                 ["Vacation or Abandonment of Streets, Easements or Maps;"], ["700,000", "OR MORE", "General Provisions"],
                 ["1973 NEVADA TAHOE REGIONAL PLANNING AGENCY", "Findings and Declaration of Policy"]):
        lines = ["NRS 278.3195 Rule.", "1. A governing body may act under this section.", "(Added to NRS by 2019,", "2531 )"] + tail
        got = J.split_sections(lines, doc)
        assert got[0]["text"].endswith("2531 )"), tail


def test_ai_agent_rule_at_the_second_follow_level_stops_the_jurisdiction(tmp_path, monkeypatch):
    """D-201: a refusal under the AI-agent rule on a second-level page re-raises, as at the first level."""
    import pytest
    monkeypatch.setattr(J, "ROOT", tmp_path)
    j = {"abbr": "ZZ", "adapter": "generic", "source": "zz", "statutes": [{"id": "D", "url": "https://zz.gov/c", "follow": {"pattern": "x", "follow": {"pattern": "y"}}}]}
    src = {"id": "zz", "hosts": ["zz.gov"]}

    class G:
        robots_text = {"zz.gov": ""}
        def check(self, s):
            return {}

    def dl(gate, sid, url, dest):
        if url.endswith("/l2"):
            raise PermissionError(f"{url}: AI-agent rule: robots meta tag")
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(b"<a>x</a>")
        return {"source_id": sid, "url": url, "path": dest.name, "bytes": 8, "sha256": "0" * 64, "retrieved_at": "t"}
    monkeypatch.setattr(J, "ai_guarded_download", dl)
    calls = {"n": 0}
    def links(body, doc, base, hosts):
        calls["n"] += 1
        return ["https://zz.gov/l1"] if calls["n"] == 1 else ["https://zz.gov/l2"]
    monkeypatch.setattr(J, "follow_links", links)
    monkeypatch.setattr(J, "REFERENCE", tmp_path / "ref.json")
    (tmp_path / "ref.json").write_text('{"states": []}')
    with pytest.raises(PermissionError, match="AI-agent rule"):
        J.acquire_one(j, {"sources": [src]}, G(), "2026-10-19")


def test_a_source_the_guard_refuses_is_recorded_as_not_acquired_not_as_a_failure(tmp_path, monkeypatch):
    """D-270: a crawl delay or a terms change the guard refuses (with no earlier snapshot to demote) is not a failed run."""
    from pipeline import source_access
    from pipeline.law import access
    monkeypatch.setattr(J, "STATUS", tmp_path / "acquire_status.json")
    monkeypatch.setattr(J, "ROOT", tmp_path)

    def refused(j, *a, **k):
        raise source_access.AccessRefused("robots Crawl-delay 120 s is longer than a run can honour") if j["abbr"] == "AK" else access.TermsChanged("terms changed since review")
    monkeypatch.setattr(J, "acquire_one", refused)
    assert J.cmd_acquire("2026-10-23", {"AK", "AZ"}) == 0
    st = json.loads((tmp_path / "acquire_status.json").read_text())["jurisdictions"]
    assert st["AK"]["refused_by_guard"].startswith("AccessRefused") and st["AZ"]["refused_by_guard"].startswith("TermsChanged")
    assert not st["AK"]["ok"] and st["AK"]["detail"].startswith("not acquired")
