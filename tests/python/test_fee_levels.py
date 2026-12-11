"""D-4xx (docs lane): Pennsylvania's documented fee range beside every fee benchmark result (Paul, 2026-12-10) comes from
validation/fee_levels.json, which must match its build from assumptions/fees_pooled.json."""
import json
from pathlib import Path

from pipeline.fee_levels import build

ROOT = Path(__file__).resolve().parents[2]


def test_fee_levels_current():
    assert json.loads((ROOT / "validation/fee_levels.json").read_text()) == build()


def test_fee_range_beside_fee_results():
    psc = (ROOT / "docs/POLICY_SCENARIO_COMPARISON.md").read_text()
    ov = (ROOT / "docs/MODEL_ASSUMPTIONS_OVERVIEW.md").read_text()
    for text in (psc, ov):
        assert "Pennsylvania's documented fees run about $" in text and 'data-src="fl" data-path="/pa_low"' in text
