"""D-369 (Paul, 2026-11-09): the Policy Scenario Comparison features the combined-bills finding (D-367).

- The bold headline says passing HB 2186 and SB 1346 together adds little beyond either one.
- A "Passing bills together" subsection carries the combined range and central for hb2186+sb1346, anchored to
  validation/combos/checks.json at the entry with that id, beside limit 84 and D-367.
- "What the Tool Cannot Say" points to limits 33, 3, 4, 5 and 46 instead of restating them (D-271 precedent).
- Entries are looked up by id, never by position.
- The comparison's print line spacing (1.38) is scoped to it by a body class (four-page limit, R16).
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
    head = next(line for line in md.splitlines() if line.startswith("**Relative to current law"))
    assert "together adds little beyond passing either one, because they reach mostly the same lots" in head
    part = md.split("### Passing bills together", 1)[1].split("\n## ", 1)[0]
    base = f"/combinations/{_index('hb2186+sb1346')}/typical/combined"
    for q in ("p10", "p50", "p90"):
        assert f'data-src="combos" data-path="{base}/{q}"' in part, q
    assert 'data-lit="ref">limit 84<' in part and 'data-lit="ref">D-367<' in part
    assert "cannot be added" in part
    cannot = md.split("## What the Tool Cannot Say", 1)[1]
    assert "stated in the missing-middle full brief and the Model and Assumptions Overview" in cannot
    for lim in ("limit 33", "limit 3", "limit 4", "limit 5", "limit 46"):
        assert f'data-lit="ref">{lim}<' in cannot, lim


def test_combo_lookup_is_by_id():
    doc = json.loads(CHECKS.read_text())
    c = briefs.Ctx({"combos": briefs.Src("combos", "validation/combos/checks.json", doc)})
    assert briefs.combo_ptr(c, "hb2186+sb1346") == f"/combinations/{_index('hb2186+sb1346')}/typical"
    with pytest.raises(briefs.BriefError, match="0 entries"):
        briefs.combo_ptr(c, "hb9999")


def test_comparison_print_spacing_is_scoped_to_it():
    """D-369: the tighter print line spacing (1.38, still single-spaced) applies to the comparison alone, through its
    body class and a rule carried only in its file; type size and the shared stylesheet are unchanged."""
    html = (ROOT / briefs.PSC_HTML).read_text()
    assert f'<body class="full {briefs.PSC_CLASS}">' in html
    assert briefs.PSC_PRINT_CSS in html and f"body.{briefs.PSC_CLASS} " in briefs.PSC_PRINT_CSS
    assert "line-height: 1.38" in briefs.PSC_PRINT_CSS and "font" not in briefs.PSC_PRINT_CSS
    assert briefs.PSC_PRINT_CSS not in briefs.CSS and "comparison" not in briefs.CSS
    for other in (ROOT / "docs/generated").glob("*/full.html"):
        text = other.read_text()
        assert briefs.PSC_PRINT_CSS not in text and f"class=\"full {briefs.PSC_CLASS}\"" not in text, other
