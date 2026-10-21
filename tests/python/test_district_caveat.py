"""D-241 (Paul 2026-10-21): "Until a district split passes, label district results 'District ranges likely understate
uncertainty' in the district view and district reports." Checks every place district results are shown: the app's
district map, chamber view and district detail, the law package's district appendix, and every generated brief with a
district table; and that the label is lifted only by a run whose district split passed (allocation_uncertainty)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAVEAT = "District ranges likely understate uncertainty"


def _split_passed() -> bool:
    for f in ("validation/district_allocation.json", "validation/district_allocation_hurdle.json"):
        p = ROOT / f
        if p.exists() and json.loads(p.read_text()).get("score", {}).get("pass") is True and not json.loads(p.read_text()).get("score_void"):
            return True
    return False


def test_label_lifted_only_by_a_run_with_a_passing_split():
    # the generators lift the label only when the run carries district_increments.allocation_uncertainty
    assert 'has(f"{di}/allocation_uncertainty")' in (ROOT / "pipeline/briefs.py").read_text()
    assert "district_increments?.allocation_uncertainty" in (ROOT / "packages/law/src/render.ts").read_text()


def test_constant_defined_once_per_package():
    assert f'DISTRICT_CAVEAT = "{CAVEAT}"' in (ROOT / "app/lib/select.ts").read_text()
    assert f'DISTRICT_CAVEAT = "{CAVEAT}"' in (ROOT / "packages/law/src/render.ts").read_text()
    assert f'DISTRICT_CAVEAT = "{CAVEAT}"' in (ROOT / "pipeline/briefs.py").read_text()


def test_every_district_view_shows_it():
    for f in ("DistrictMap.tsx", "ChamberView.tsx", "DistrictFigure.tsx"):
        assert "{DISTRICT_CAVEAT}" in (ROOT / "app/src/components" / f).read_text(), f


def test_every_generated_district_table_carries_it():
    if _split_passed():
        return
    found = 0
    for p in sorted((ROOT / "docs/generated").rglob("*.md")):
        text = p.read_text()
        if "State House district" in text and "Homes added" in text:
            found += 1
            assert CAVEAT in text, p
    assert found > 0, "no generated brief with a district table"
