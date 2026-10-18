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
    assert snap["fixture"] is True and snap["coverage"]["tier"] == "partial"
    assert snap["coverage"]["items"]["enacted_reforms"]["status"] == "not_collected"
    assert snap["coverage"]["items"]["drafting_rules"]["status"] == "partial"


def test_coverage_tier_rule_matches_the_law_package():
    it = lambda s: {"status": s, "note": ""}  # noqa: E731
    four = ("zoning_enabling_statutes", "enacted_reforms", "drafting_rules", "reach_map")
    assert pa.coverage_tier({**{k: it("present") for k in four}, "introduced_bills": it("present")}) == "full"
    assert pa.coverage_tier({**{k: it("present") for k in four}, "enacted_reforms": it("not_collected"), "introduced_bills": it("present")}) == "partial"
    assert pa.coverage_tier({**{k: it("limited") for k in four}, "introduced_bills": it("present")}) == "bills_only"
    assert pa.coverage_tier({**{k: it("limited") for k in four}, "introduced_bills": it("limited")}) == "limited"


ALLOWED = {"__future__", "argparse", "datetime", "hashlib", "html", "json", "re", "sys", "time", "pathlib", "urllib", "pypdf", "pytest", "ast", "pipeline"}


def test_law_acquisition_imports_only_stdlib_pypdf_and_the_outbound_guard():
    for f in (ROOT / "pipeline" / "law").rglob("*.py"):
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            for n in names:
                assert n.split(".")[0] in ALLOWED, f"{f}: imports {n}"
                if n.startswith("pipeline") and n not in ("pipeline", "pipeline.http") and not n.startswith("pipeline.law"):
                    raise AssertionError(f"{f}: imports model pipeline code {n}")
                if n == "pipeline" and isinstance(node, ast.ImportFrom):
                    assert all(a.name in ("http", "law") for a in node.names), f"{f}: from pipeline import {[a.name for a in node.names]}"
