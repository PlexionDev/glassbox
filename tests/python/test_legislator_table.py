"""D-531 (lane f7/handon; house member item 6): the legislator's one-table comparison.

One row per reform, one sentence each, a label before every figure, and a line on which clauses add the most homes.
Paul's rulings hold: the ADU bills lead with "likely high"; missing middle, fees, parking and transit sit in their own
table with their exact labels, never ranked against the bills or each other, and transit is never ranked largest."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline import briefs
from pipeline import deliverable_pages as dp

ROOT = Path(__file__).resolve().parents[2]
MD = ROOT / briefs.LEGISLATOR_DIR / f"{briefs.LEGISLATOR_STEM}.md"


def _text() -> str:
    return re.sub(r"<[^>]+>", "", MD.read_text())


def _rows(section: str) -> list[list[str]]:
    return [[c.strip() for c in ln.strip("|").split("|")] for ln in section.splitlines() if ln.startswith("| ") and "---" not in ln][1:]


def test_bills_lead_and_scenarios_carry_their_exact_labels_unranked():
    t = _text()
    lead, scen = t.index("## The ADU bills lead"), t.index("## Scenarios (not ranked against the bills or each other")
    assert lead < scen
    adu_rows = _rows(t[lead:scen])
    assert [r[0] for r in adu_rows][:2] == ["HB 2186", "SB 1346"]
    assert all(r[1] == "Likely high" for r in adu_rows)
    assert "0.69 times the estimate" in t[lead:scen]
    labels = json.loads((ROOT / "app/display_rules.json").read_text())["result_labels"]["labels"]
    rows = _rows(t[scen:])
    want = [labels["missing_middle"], labels["missing_middle"], labels["fees"], labels["parking"], labels["tod"]]
    assert [r[1] for r in rows] == want
    assert rows[-1][0].startswith("Transit-oriented")  # never first, and no ranking words anywhere
    assert not re.search(r"\b(rank(ed)? (first|largest|1)|largest effect|biggest)\b", t, re.I)
    for r in adu_rows + rows:  # one sentence each, in the ruled range words
        assert r[2].count(". ") == 0 and r[2].endswith("."), r[2]
        assert "in four of every five of the model's simulated futures" in r[2] or "Not available" in r[2]
    assert not re.search(r"[–—]|80%|\bP(10|50|90)\b", t)


def test_clause_line_ranks_only_the_bills_parts_from_the_run_file():
    t = _text()
    line = next(p for p in t.split("\n\n") if p.startswith("Which clauses add the most homes."))
    run = json.loads((ROOT / "docs/generated/runs/pa_hb2186.json").read_text())
    parts = run["adu_all_types_scenario"]["parts_on_shared_lots"]
    order = sorted(briefs.ADU_PARTS, key=lambda kv: -parts[kv[0]]["five_year_total"]["p50"])
    pos = [line.index(name) for _, name in order]
    assert pos == sorted(pos)
    assert "deemed-approval clause" in line and "Scenarios below are not ranked here." in line
    # coordinator ruling: each kind carries its range; heavily overlapping neighbours are said to be in no certain order
    for key, name in order:
        f = parts[key]["five_year_total"]
        assert name + " (about " in line and line.count(" and ") >= 1
        assert all(isinstance(f[k], (int, float)) for k in ("p10", "p50", "p90"))
    tri = [tuple(parts[k]["five_year_total"][x] for x in ("p10", "p50", "p90")) for k, _ in order]
    heavy = [briefs.heavy_overlap(tri[i], tri[i + 1]) for i in range(len(tri) - 1)]
    assert line.count("(ranges overlap heavily; order not certain)") == sum(
        1 for i, h in enumerate(heavy) if h and (i == 0 or not heavy[i - 1]))


def test_heavy_overlap():
    assert briefs.heavy_overlap((2031, 3905, 6940), (1245, 2303, 4049))
    assert not briefs.heavy_overlap((1245, 2303, 4049), (507, 1000, 1867))
    assert briefs.heavy_overlap((507, 1000, 1867), (502, 935, 1681))


def test_listed_as_a_one_page_printed_document():
    assert dp.ONE_PAGE["legislator-table"] == f"{briefs.LEGISLATOR_DIR}/{briefs.LEGISLATOR_STEM}.html"
    assert all(v == 1 for v in dp.ONE_PAGE_LIMITS.values())
    rec = json.loads((ROOT / dp.RECORD).read_text())
    one = rec["one_page_documents"]
    assert set(one) == set(dp.ONE_PAGE)
    for name, d in one.items():
        assert d["pages"] == 1 and d["limit"] == 1 and d["within_limit"] is True, name
        assert d["source_sha256"] == dp.sha256_file(ROOT / d["source"]), f"{d['source']} changed since the record: run make deliverable-record"


def test_no_sort_across_reforms_and_transit_never_first():
    """Coordinator check: the only ordering by figure is the ADU kinds inside HB 2186; the reform rows are in a fixed
    order, so transit stays last even though its central figure is the largest scenario figure in Pennsylvania."""
    import inspect
    src = inspect.getsource(briefs.legislator_table)
    assert src.count("sorted(") == 1 and "sorted(ADU_PARTS" in src and ".sort(" not in src
    t = _text()
    scen = t.index("## Scenarios (not ranked")
    rows = _rows(t[scen:])
    assert rows[-1][0].startswith("Transit-oriented") and not rows[0][0].startswith("Transit")
    central = [int(re.search(r"about ([\d,]+) more homes", r[2], re.I).group(1).replace(",", "")) for r in rows]
    assert central != sorted(central, reverse=True)  # the rows are in their fixed order, not sorted by figure
    names = [r[0].split(" (")[0] for r in rows]
    assert names == ["HB 2185", "Missing-middle benchmark", "Fee benchmark", "HB 2155 and the parking benchmark", "Transit-oriented benchmark"]
    lead = _rows(t[t.index("## The ADU bills lead"):scen])
    assert not any("Transit" in r[0] for r in lead)
