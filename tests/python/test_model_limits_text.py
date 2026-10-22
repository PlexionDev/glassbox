"""D-222: the missing-middle limits stated to readers follow the Model and Assumptions limits text.

The briefs read limit titles and biases from docs/MODEL_AND_ASSUMPTIONS.md (pipeline.briefs.ma_limit); the law package's
impact appendix carries its own copy (packages/law/model-limits.json, the documented interface). This checks that every
limit the copy cites exists with the bias it states."""

from __future__ import annotations

import json
from pathlib import Path

from pipeline import briefs

ROOT = Path(__file__).resolve().parents[2]


def test_law_appendix_limits_match_the_model_limits_text():
    doc = json.loads((ROOT / "packages/law/model-limits.json").read_text())
    for kind in ("missing_middle", "procedure"):  # 'procedure' (D-274): limit 12 for the lever map's procedural rows
        _check_entry(doc[kind])


def _check_entry(entry: dict) -> None:
    for n, bias in entry["limits"].items():
        title, found = briefs.ma_limit(int(n))
        assert title, n
        if bias is not None:
            assert found.startswith(bias), (n, bias, found)
        assert f"limit {n}" in entry["text"], n
    # Every "(limit N, ... bias X)" stated in the text matches the map, so the prose cannot drift from it.
    import re
    for n, bias in re.findall(r"limit (\d+), (?:likely )?bias (\w+)", entry["text"]):
        assert entry["limits"][n] == bias, (n, bias)


def test_brief_limit_reader_quotes_the_titles():
    assert briefs.ma_limit(13)[1] == "over for narrower bills"
    assert briefs.ma_limit(5)[1] == "under"
    assert briefs.ma_limit(33)[0].startswith("Portland (Multnomah): negative measured change, inconclusive under the placebo-based test")
