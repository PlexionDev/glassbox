"""Neutrality (D-228): no generated document names a sponsor's party.

Sponsors appear by name, district and official link only. The test scans every generated document (briefs, the
Policy Scenario Comparison, run files, bill definitions and rules, app bundles and display rules, law-package
fixtures) for a party label beside a sponsor ("Rep. A (R)", "Sen. B (D-Lancaster)", "Rep. C, R-12") and for party
names anywhere.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCANNED = ["docs/generated", "docs/POLICY_SCENARIO_COMPARISON.md", "docs/MODEL_AND_ASSUMPTIONS.md", "docs/MODEL_ASSUMPTIONS_OVERVIEW.md",
           "bills/definitions", "bills/rules", "app/public/bundles", "app/display_rules.json", "app/src", "app/lib",
           "packages/law/fixtures", "packages/law/model-limits.json"]
SUFFIXES = {".md", ".html", ".json", ".yaml", ".yml", ".txt", ".ts", ".tsx"}
TITLE = r"(?:Rep\.|Sen\.|Representative|Senator)\s+[A-Z][^()\n<]{0,60}?"
BESIDE_SPONSOR = re.compile(TITLE + r"(?:\(\s*(?:[DRI]|Dem|Rep|Ind)\b\.?(?:\s*[-–—,)]|\s*$)|,\s*[DRI]\s*[-–—]\s*\w)")
PARTY_WORDS = re.compile(r"\b(?:Democrat\w*|Republican\w*|GOP|Independent Party)\b")


def files() -> list[Path]:
    out: list[Path] = []
    for rel in SCANNED:
        p = ROOT / rel
        out += [p] if p.is_file() else sorted(f for f in p.rglob("*") if f.is_file() and f.suffix in SUFFIXES)
    return out


def offences(text: str) -> list[str]:
    text = re.sub(r"<[^>]+>", "", text)  # a name wrapped in a link or span still counts
    return [m.group(0) for m in BESIDE_SPONSOR.finditer(text)] + [m.group(0) for m in PARTY_WORDS.finditer(text)]


def test_patterns_catch_party_labels_and_spare_district_and_maths():
    for bad in ["Rep. John Doe (R)", "Rep. John Doe (D, House District 38)", "Sen. Jane Roe (D-Lancaster)", "Rep. A. Smith (R-12)", "Rep. Ann Lee, D-7",
                "Sen. Bo Kim (I)", "sponsored by a Republican", "Rep. <a href=\"x\">Scott</a> (D)",
                "Sen. Jane Roe (D–Lancaster)", "Rep. John Doe (D.)"]:
        assert offences(bad), bad
    for ok in ["Rep. John Inglis (House District 38)", "Sen. Greg Rothman (Senate District 34)", "uplift = P(R) ÷ P − 1",
               "decision (D-228)", "Rep. Ann Lee (Decision D-175 reading)"]:
        assert not offences(ok), ok


def test_no_generated_document_carries_a_party_label():
    found = {str(f.relative_to(ROOT)): hits for f in files() if (hits := offences(f.read_text(errors="replace")))}
    assert not found, f"party labels in generated documents (neutrality rule, D-228): {found}"
