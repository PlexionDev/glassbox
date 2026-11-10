"""D-369 (Paul, 2026-11-09): the Policy Scenario Comparison features the combined-bills finding (D-367).

- The bold headline says passing HB 2186 and SB 1346 together adds little beyond either one.
- A "Passing bills together" subsection carries the combined range and central for hb2186+sb1346 and all four bills,
  each anchored to validation/combos/checks.json at the entry with that id, beside limit 84 and D-367.
- Entries are looked up by id, never by position.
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
    for cid in ("hb2186+sb1346", "hb2186+sb1346+hb2185+hb2155"):
        base = f"/combinations/{_index(cid)}/typical/combined"
        for q in ("p10", "p50", "p90"):
            assert f'data-src="combos" data-path="{base}/{q}"' in part, (cid, q)
    assert 'data-lit="ref">limit 84<' in part and 'data-lit="ref">D-367<' in part
    assert "cannot be added" in part and "not split by legislative district" in part


def test_combo_lookup_is_by_id():
    doc = json.loads(CHECKS.read_text())
    c = briefs.Ctx({"combos": briefs.Src("combos", "validation/combos/checks.json", doc)})
    assert briefs.combo_ptr(c, "hb2186+sb1346") == f"/combinations/{_index('hb2186+sb1346')}/typical"
    with pytest.raises(briefs.BriefError, match="0 entries"):
        briefs.combo_ptr(c, "hb9999")
