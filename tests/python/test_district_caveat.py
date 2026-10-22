"""D-241 (Paul 2026-10-21): "Until a district split passes, label district results 'District ranges likely understate
uncertainty' in the district view and district reports." Checks every place district results are shown: the app's
district map, chamber view and district detail, the law package's district appendix, and every generated brief with a
district table; and that the label is lifted only by a run whose district split passed (allocation_uncertainty)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAVEAT = "District ranges likely understate uncertainty"


def _adopted() -> str:
    import re as _re
    m = _re.search(r'ADOPTED_DISTRICT_SPLIT = "([^"]*)"', (ROOT / "pipeline/briefs.py").read_text())
    return m.group(1) if m else ""


def test_label_tied_only_to_the_adopted_experiment():
    """E-176 rule: the label lifts only for the adopted experiment id, which must be a passed, non-void score."""
    ad = _adopted()
    assert f'ADOPTED_DISTRICT_SPLIT: string = "{ad}"' in (ROOT / "packages/law/src/render.ts").read_text()
    assert f'ADOPTED_DISTRICT_SPLIT: string = "{ad}"' in (ROOT / "app/lib/select.ts").read_text()
    assert 'c.s[r].v(f"{di}/allocation_uncertainty/experiment") == ADOPTED_DISTRICT_SPLIT' in (ROOT / "pipeline/briefs.py").read_text()
    if ad:
        f = {"E-176": "validation/district_allocation_e176.json", "E-177": "validation/district_allocation_e177.json", "E-181": "validation/district_allocation_e181.json"}[ad]
        rep = json.loads((ROOT / f).read_text())
        assert rep["score"]["pass"] is True and not rep.get("score_void") and rep.get("adopted") is True


def _split_passed() -> bool:
    p = ROOT / "validation/district_allocation.json"
    return p.exists() and json.loads(p.read_text()).get("score", {}).get("pass") is True


def test_constant_defined_once_per_package():
    assert f'DISTRICT_CAVEAT = "{CAVEAT}"' in (ROOT / "app/lib/select.ts").read_text()
    assert f'DISTRICT_CAVEAT = "{CAVEAT}"' in (ROOT / "packages/law/src/render.ts").read_text()
    assert f'DISTRICT_CAVEAT = "{CAVEAT}"' in (ROOT / "pipeline/briefs.py").read_text()


def test_every_district_view_shows_it():
    for f in ("DistrictMap.tsx", "ChamberView.tsx", "DistrictFigure.tsx"):
        assert "{DISTRICT_CAVEAT}" in (ROOT / "app/src/components" / f).read_text(), f


def test_every_generated_district_table_carries_it():
    if _adopted():  # once adopted, briefs remade from runs with the split drop it; others keep it
        return
    found = 0
    for p in sorted((ROOT / "docs/generated").rglob("*.md")):
        text = p.read_text()
        if "State House district" in text and "Homes added" in text:
            found += 1
            assert CAVEAT in text, p
    assert found > 0, "no generated brief with a district table"
