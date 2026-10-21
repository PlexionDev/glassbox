"""Every brief says how its scenario was tested (D-228); scenarios with no back-test say so."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / "docs/generated"
NOT_BACK_TESTED = ["pa-tod", "pa-parking", "pa-fee", "pa-lever-approval-clock", "pa-lever-commercial-by-right",
                   "pa-lever-manufactured-housing", "pa-lever-office-conversion", "pa-lever-single-stair"]


def line_of(brief: str, doc: str) -> str:
    lines = [ln for ln in (GEN / brief / doc).read_text().splitlines() if ln.startswith("How tested:")]
    assert len(lines) == 1, f"{brief}/{doc}: expected one 'How tested' line, found {len(lines)}"
    return lines[0]


def test_every_brief_and_full_brief_has_one_tested_line():
    briefs = sorted(p.parent.name for p in GEN.glob("*/brief.md"))
    assert len(briefs) >= 16
    for b in briefs:
        line_of(b, "brief.md")
        line_of(b, "full.md")


def test_untested_scenarios_say_not_back_tested():
    for b in NOT_BACK_TESTED:
        for doc in ("brief.md", "full.md"):
            assert "not back-tested" in line_of(b, doc), (b, doc)


def test_retrocast_lines_name_the_display_rule_cases():
    from pipeline.briefs import RETRO_NAMES
    mechs = json.loads((ROOT / "app/display_rules.json").read_text())["confidence"]["validation"]["mechanisms"]
    for b, mech in (("pa-adu", "adu"), ("pa-missing-middle", "missing_middle"), ("pa-hb2185", "missing_middle")):
        line = line_of(b, "brief.md")
        for case in mechs[mech]["retrocasts"]:
            assert RETRO_NAMES[case] in line, (b, case)


def test_lever_lines_follow_humming_criterion_eight():
    """No lever brief claims an outcome check the lever library does not record (D-228 review)."""
    rows = next(c for c in json.loads((ROOT / "validation/humming.json").read_text())["criteria"] if c["id"] == 8)["levers"]
    oos = {r["file"]: r["out_of_sample"] for r in rows}
    from pipeline.briefs import LEVER_FILES
    for block, f in LEVER_FILES.items():
        b = "pa-lever-" + block.removesuffix("_scenario").replace("_", "-")
        if not (GEN / b).exists():
            continue
        line = line_of(b, "brief.md")
        assert "out-of-sample comparison" not in line
        if oos[f] == "none":
            assert "no out-of-sample check" in line, b
    src = {r["file"]: r["out_of_sample_source"] for r in rows}
    assert "in-sample" in src[LEVER_FILES["commercial_by_right_scenario"]]
    assert "an in-sample Florida check exists" in line_of("pa-lever-commercial-by-right", "brief.md")
    line = line_of("pa-lever-lot-size-cap", "brief.md")
    assert line.startswith("How tested: the split channel's mechanism was back-tested on revised historical data around Houston")  # D-245 wording
    assert "the new-subdivision channel is not back-tested" in line and "not out of sample" in line
