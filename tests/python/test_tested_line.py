"""Every brief says how its scenario was tested (D-228); scenarios with no back-test say so."""

from __future__ import annotations

from pathlib import Path

GEN = Path(__file__).resolve().parents[2] / "docs/generated"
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
        assert "not back-tested" in line_of(b, "brief.md"), b


def test_lot_size_cap_names_houston_and_its_untested_channel():
    line = line_of("pa-lever-lot-size-cap", "brief.md")
    assert "Houston" in line and "new-subdivision channel is not back-tested" in line
