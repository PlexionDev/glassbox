"""Pennsylvania adapter: parsers, the fixture snapshot and the package boundary (LAW-MOTOR-BUILD.md L2; D-186)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from pipeline.law import pa, text

HERE = Path(__file__).resolve().parent
FX = HERE / "fixtures"
ROOT = HERE.parents[2]
CURATED = json.loads((HERE.parent / "pa_curated.json").read_text())


def test_consolidated_sections_split_by_heading_and_keep_history_notes():
    secs = {s["section"]: s for s in text.consolidated_sections((FX / "t1_extract.txt").read_text())}
    assert set(secs) == {"1701", "1925", "1991"}
    assert secs["1701"]["chapter"] == "17" and secs["1925"]["chapter"] == "19"
    assert "60 days" in secs["1701"]["text"]
    toc = "TABLE OF CONTENTS\n§ 101. Short title.\nCHAPTER 1\n§ 101. Short title.\nThis title is cited as X.\n(Dec. 1, 2000, P.L.1, No.1, eff. 60 days)\n§ 102. Not in contents.\nbody\n"
    got = text.consolidated_sections(toc)
    assert [s["section"] for s in got] == ["101"] and "§ 102" in got[0]["text"], "a heading the contents do not list is body text"
    assert got[0]["effective"] == "Dec. 1, 2000, P.L.1, No.1, eff. 60 days"


def test_unconsolidated_sections_keep_the_body_entry_not_the_contents_list():
    t = "Section 18. Limitations.\nARTICLE II.\nSection 18. Limitations.--No city shall\nexceed.\n"
    got = text.mpc_sections(t)
    assert len(got) == 1 and got[0]["heading"] == "Limitations" and "No city" in got[0]["text"]
    mpc = text.mpc_sections((FX / "mpc_extract.txt").read_text())
    assert mpc[0]["section"] == "107" and mpc[0]["chapter"] == "I"


def test_bill_cites():
    assert text.bill_cites("adding a section to read: § 307. Prohibiting occupancy limits. see 68 Pa.C.S. § 5103 (relating", "53 Pa.C.S.") == ["307"]
    assert text.bill_cites("Section 1. Section 107(b) of the act is amended. Section 603 of the act", "MPC") == ["1", "107", "603"]
    assert text.bill_cites("6302. Permitted use by right. 6303 . Application. § 6303 . Application. § 6305 . Restrictions", "53 Pa.C.S.") == ["6303", "6305"]
    assert text.bill_cites("As defined under 68 Pa.C.S. § 5103. Also 53 Pa.C.S. § 6301.", "53 Pa.C.S.") == ["6301"]
    assert text.bill_cites("Section 1101-A of the act", "MPC") == ["1101-A"]


def test_bill_page_parse():
    page = (FX / "hb2186_page.html").read_text()
    m = pa.parse_bill_page(page, "HB 2186", CURATED)
    assert m["pns"] == [2842, 3173, 3373]
    assert m["title"].startswith("An Act amending Title 53") and m["session"] == "2025-2026 Regular Session"
    assert m["prime"] and len(m["history"]) >= 5 and m["history"][0]["version"] == "PN 2842" and m["history"][-1]["version"] == "PN 3373"


def test_fixture_snapshot_is_reproducible_and_honest(tmp_path, monkeypatch):
    committed = pa.FIXTURE_OUT.read_text()
    monkeypatch.setattr(pa, "FIXTURE_OUT", tmp_path / "s.json")
    pa.cmd_fixture()
    assert (tmp_path / "s.json").read_text() == committed, "rerun `uv run python -m pipeline.law.pa fixture`"
    snap = json.loads(committed)
    assert snap["fixture"] is True and snap["coverage"]["tier"] == "partial", "the fixture holds a few sections only"
    assert snap["coverage"]["items"]["enacted_reforms"]["status"] == "present"
    assert snap["coverage"]["items"]["drafting_rules"]["status"] == "present"
    assert "limited" in snap["coverage"]["items"]["drafting_rules"]["note"] and "robots" in snap["coverage"]["items"]["drafting_rules"]["note"]
    assert "D-186" in snap["coverage"]["reading"] and "Paul" not in json.dumps(snap) and "ruling" not in json.dumps(snap)
    lrb = next(r for r in snap["records"]["drafting_rule"] if r["id"] == "PA:pa_lrb_drafting_manual")
    assert lrb["status"] == "limited" and lrb["provenance"]["source_id"] == "lrb_drafting_manual"


def test_drafting_conventions_cite_the_enacted_acts_they_were_observed_in():
    snap = json.loads(pa.FIXTURE_OUT.read_text())
    conv = [r for r in snap["records"]["drafting_rule"] if "observed_in" in r]
    assert {r["rule_type"] for r in conv} == {"title", "amendment_marking", "format", "effective_date", "severability"}
    for r in conv:
        assert r["observed_in"] == ["PA:2021:Act97"], r["id"]
        assert r["citation"]["code"] in ("bill", "1 Pa.C.S.")
    acts = [b for b in snap["records"]["bill"] if b["enacted"]]
    assert [a["number"] for a in acts] == ["SB 208"] and all(c["enacted"] for c in snap["records"]["clause"] if c["source"] == "PA:2021:Act97")


def test_tier_is_full_when_all_four_items_are_present_per_the_ruling():
    items = {"zoning_enabling_statutes": {"status": "present"}, "enacted_reforms": {"status": "present"}, "drafting_rules": {"status": "present"},
             "reach_map": {"status": "present"}, "introduced_bills": {"status": "present"}}
    assert pa.coverage_tier(items) == "full"
    rules = [{"rule_type": t, "status": "present"} for t in pa.CORE_DRAFTING[:-1]] + [{"rule_type": "other", "status": "limited"}]
    assert pa.drafting_item(rules)["status"] == "partial", "a core type without a present rule keeps drafting rules partial"


def test_every_mpc_act_since_2016_must_be_curated():
    secs = [{"code": "MPC", "text": "(509 amended Dec. 22, 2021, P.L.469, No.97) (x amended Jan. 1, 2030, P.L.1, No.9) (y amended 1992, P.L.815, No.131)"}]
    assert pa.uncurated_acts(secs, CURATED) == [(2030, 9)]
