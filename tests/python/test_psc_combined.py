"""D-369 (Paul, 2026-11-09): the Policy Scenario Comparison features the combined-bills finding (D-367).

- The bold headline says passing HB 2186 and SB 1346 together adds little beyond either one.
- A "Passing bills together" subsection carries the combined range and central for hb2186+sb1346, anchored to
  validation/combos/checks.json at the entry with that id, beside limit 84 (freeze-5: no decision or experiment
  code appears in the comparison's text).
- "What the Tool Cannot Say" points to limits 13, 33, 3, 4, 5 and 46 instead of restating them (D-271 precedent).
- Entries are looked up by id, never by position.
- The comparison's print rules (11pt, single-spaced, one-inch margins; D-426) are scoped to it by a body class (four-page limit, R16).
No network; reads committed files only.
"""

import json
import re
from pathlib import Path

import pytest

from pipeline import briefs

ROOT = Path(__file__).resolve().parents[2]
PSC = ROOT / "docs/POLICY_SCENARIO_COMPARISON.md"
CHECKS = ROOT / "validation/combos/checks.json"


def _index(cid: str) -> int:
    ids = [x["id"] for x in json.loads(CHECKS.read_text())["combinations"]]
    return ids.index(cid)


def test_comparison_carries_the_combined_bills_subsection():
    md = PSC.read_text()
    sources = json.loads(re.match(r"<!-- glassbox-sources: (.*?) -->\n", md).group(1))
    assert sources["combos"] == "validation/combos/checks.json"
    head = next(line for line in md.splitlines() if line.startswith("**The ADU bills lead."))  # Paul's ruling of 2026-12-10: the ADU bills lead
    assert "passing both adds little beyond either one, because in the model they reach mostly the same lots" in head
    # Paul's ruling of 2026-12-10: four results are not ranked, and transit is never named the largest
    assert "are not ranked" in head and "largest" not in md
    assert 'data-path="/adu_uptake/pooled/observed_over_estimated" data-rule="sig2">0.69<' in head
    part = md.split("### Passing bills together", 1)[1].split("\n## ", 1)[0]
    base = f"/combinations/{_index('hb2186+sb1346')}/typical/combined"
    for q in ("p10", "p50", "p90"):
        assert f'data-src="combos" data-path="{base}/{q}"' in part, q
    assert 'data-lit="ref">limit 84<' in part
    assert "cannot be added" in part
    clock = f"/combinations/{_index('hb2186+sb1346')}/typical/clock"
    for q in ("p10", "p50", "p90"):
        assert f'data-src="combos" data-path="{clock}/{q}"' in part, q
    plain = re.sub(r"<[^>]+>", "", part)
    assert "deemed-approval clause adds a separate" in plain and "not added in" in plain
    assert "Combined figures for bills generally likely run high" in plain
    assert "so that lean adds nothing here" in plain and "it likely runs low because" in plain
    cannot = md.split("## What the Tool Cannot Say", 1)[1]
    assert "are in its full brief and the Overview" in cannot
    for lim in ("limit 13", "limit 33", "limit 3", "limit 4", "limit 5", "limit 46"):
        assert f'data-lit="ref">{lim}<' in cannot, lim


def test_combo_lookup_is_by_id():
    doc = json.loads(CHECKS.read_text())
    c = briefs.Ctx({"combos": briefs.Src("combos", "validation/combos/checks.json", doc)})
    assert briefs.combo_ptr(c, "hb2186+sb1346") == f"/combinations/{_index('hb2186+sb1346')}/typical"
    with pytest.raises(briefs.BriefError, match="0 entries"):
        briefs.combo_ptr(c, "hb9999")


def _mutated_guard(tmp_path, change) -> None:
    doc = json.loads(CHECKS.read_text())
    change(doc, doc["combinations"][_index("hb2186+sb1346")])
    f = tmp_path / "checks.json"
    f.write_text(json.dumps(doc))
    c = briefs.Ctx({"combos": briefs.Src("combos", "validation/combos/checks.json", json.loads(f.read_text()))})
    briefs.combo_guard(c)


def test_combo_guard_passes_the_committed_file():
    c = briefs.Ctx({"combos": briefs.Src("combos", "validation/combos/checks.json", json.loads(CHECKS.read_text()))})
    assert briefs.combo_guard(c) == f"/combinations/{_index('hb2186+sb1346')}/typical"


@pytest.mark.parametrize("change", [
    lambda d, e: e.__setitem__("shared_lots", True),
    lambda d, e: d["adu_reach_nesting"].__setitem__("reach_max_excess", 1),
    lambda d, e: d["adu_reach_nesting"].__setitem__("flags_differ_only_by_reach_and_clock", False),
    lambda d, e: e["typical"]["combined"].__setitem__("p90", e["typical"]["combined"]["p90"] + 1),
    lambda d, e: e["typical"]["alone"]["sb1346"].__setitem__("p50", e["typical"]["combined"]["p50"]),
    lambda d, e: e["typical"]["alone"]["sb1346"].__setitem__("p50", int(0.8 * e["typical"]["alone"]["hb2186"]["p50"])),
], ids=["shared_lots", "reach_excess", "flags", "combined_not_hb2186", "not_above_sb1346", "sb1346_under_90pct"])
def test_combo_guard_refuses_a_mutated_copy(tmp_path, change):
    """D-369: the wording is refused when a temporary, mutated copy of checks.json no longer supports it."""
    with pytest.raises(briefs.BriefError, match="no longer matches"):
        _mutated_guard(tmp_path, change)


def test_comparison_print_spacing_is_scoped_to_it():
    """D-369, D-426: the comparison's print rules (11pt body text, single-spaced, one-inch margins on US Letter) apply to
    the comparison alone, through its body class and rules in its own file; the other generated pages carry neither."""
    html = (ROOT / briefs.PSC_HTML).read_text()
    assert '<body class="full comparison">' in html
    rule = re.search(r"@media print \{ body\.comparison \{ ([^}]*) \} \}", html)
    assert rule and rule.group(1).strip() == "font-size: 11pt; line-height: 1.2;", "the print rule is scoped to the comparison"
    assert "@page { size: Letter; margin: 1in; }" in html
    for other in (ROOT / "docs/generated").glob("*/*.html"):
        if other.name == "comparison.html":
            continue
        text = other.read_text()
        assert "body.comparison" not in text and 'class="full comparison"' not in text, other


def test_comparison_text_carries_no_decision_or_experiment_codes():
    """freeze-5 documents rule: no D- or E- code in the comparison's shown text (the generator drops them)."""
    text = re.sub(r"<[^>]+>", "", re.sub(r"<!--.*?-->", "", PSC.read_text(), flags=re.S))
    assert not re.search(r"\b[DE]-\d+", text)
    html = (ROOT / "docs/generated/policy-scenario-comparison/comparison.html").read_text()
    assert not re.search(r"\b[DE]-\d+", re.sub(r"<[^>]+>", "", html.split("<body", 1)[1]))


def test_code_filter_tidies_the_punctuation_it_leaves():
    L = briefs.Lit
    f = lambda segs: "".join(s if isinstance(s, str) else s.text for s in briefs.psc_without_codes(segs))
    assert f(["Sensitivity (", L("ref", "D-287"), "): blind"]) == "Sensitivity: blind"
    assert f(["Refit (", L("ref", "E-191"), ", ", L("ref", "D-347"), "; stopped): x"]) == "Refit (stopped): x"
    assert f(["(Model and Assumptions ", L("ref", "limit 84"), ", ", L("ref", "D-367"), ")."]) == "(Model and Assumptions limit 84)."
    assert f(["the ", L("ref", "E-058"), " back-test's)"]) == "the back-test's)"
    assert f(["(file.json, ", L("ref", "E-108b"), ")"]) == "(file.json)"


def test_transit_is_never_the_first_row():
    """Paul's ruling of 2026-12-10: transit is never ranked as the largest effect. No results table in the two submission
    documents opens with the transit-oriented benchmark; the comparison's first results table is the ADU headline."""
    for f in ("docs/POLICY_SCENARIO_COMPARISON.md", "docs/MODEL_ASSUMPTIONS_OVERVIEW.md"):
        md = re.sub(r"<[^>]+>", "", (ROOT / f).read_text())
        tables = re.findall(r"((?:^\|.*\n)+)", md, re.M)
        assert tables, f
        for tb in tables:
            rows = [ln for ln in tb.splitlines() if ln.startswith("|") and not ln.startswith("| ---")]
            head = rows[0].split("|")[1].strip().lower()
            # results tables only (a literature test table may open with the Chicago transit study)
            if len(rows) > 1 and head in ("result", "scenario", "benchmark", "headline result", "benchmark (by central)"):
                assert "transit" not in rows[1].split("|")[1].lower(), f"{f}: a table opens with transit: {rows[1][:80]}"
    md = re.sub(r"<[^>]+>", "", PSC.read_text())
    first = next(tb for tb in re.findall(r"((?:^\|.*\n)+)", md, re.M))
    assert first.splitlines()[2].startswith("| ADU benchmark |"), first[:200]


# Paul's ruling of 2026-12-10: the four Pennsylvania bills died at the end of the 2025 to 2026 session, and no document
# calls them pending or in committee. Dated history is excluded: the decision, experiment and AI-use logs record what
# was true on their dates. "pending rerun" (an estimate waiting for a rerun) is not a bill status.
DEAD_BILLS = re.compile(r"\b(?:HB ?2186|SB ?1346|HB ?2185|HB ?2155)\b")
STALE_STATUS = re.compile(r"\bin committee\b|\bpending\b(?! rerun)(?!['\"])", re.I)
HISTORY = {"DECISIONS.md", "EXPERIMENTS.md", "AI-USE-LOG.md"}


def test_no_document_calls_the_dead_bills_pending():
    files = [ROOT / "CLAUDE.md", ROOT / "README.md"] + sorted(p for p in (ROOT / "docs").glob("*.md") if p.name not in HISTORY)
    hits = []
    for f in files:
        for i, line in enumerate(f.read_text().splitlines(), 1):
            for m in DEAD_BILLS.finditer(line):
                near = line[max(0, m.start() - 150):m.end() + 150]
                if STALE_STATUS.search(near):
                    hits.append(f"{f.relative_to(ROOT)}:{i}: {near[:160]}")
                    break
    assert not hits, "\n".join(hits)
    claude = (ROOT / "CLAUDE.md").read_text()
    for bill in ("HB 2186", "SB 1346", "HB 2185", "HB 2155"):
        row = next(ln for ln in claude.splitlines() if ln.startswith(f"| **{bill}**"))
        assert "died at the end of the 2025 to 2026 session; analyzed as a proposal" in row, bill


def test_every_dead_bill_has_its_outcome_in_the_data():
    """Paul's ruling of 2026-12-10: the status is data the app reads. All four bills carry the outcome in their definitions
    and in the app's bills bundle (built by node packages/law/src/cli.ts starter-variants)."""
    died = "died at the end of the 2025 to 2026 session; analyzed as a proposal"
    status = json.loads((ROOT / "app/public/bundles/pa/bills.json").read_text())["bill_status"]
    for bill in ("HB 2186", "SB 1346", "HB 2185", "HB 2155"):
        assert status.get(bill, {}).get("outcome") == died, f"bills.json: {bill}"
        d = json.loads((ROOT / "bills/definitions" / f"{bill.replace(' ', '').lower()}.json").read_text())
        assert d["status"].get("outcome") == died, f"definition: {bill}"
