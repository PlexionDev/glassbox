"""D-428: no decision or experiment code (D-287, E-074, E-108c) in the visible text of any generated output: the briefs,
the dashboard output samples and the policy comparison under docs/generated, and their index. Codes stay in the record
(DECISIONS, EXPERIMENTS, commit messages); the generated documents are for staff and say what a code stands for in words."""

from __future__ import annotations

import html
import re
import subprocess
from pathlib import Path

import pytest

from pipeline.briefs import Lit, Num, segs_without_codes
from tools.brief_check import no_codes

ROOT = Path(__file__).resolve().parents[2]
CODE = re.compile(r"\b[DE]-\d{2,3}[a-z]?\b")


def _visible(text: str) -> str:
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<(style|script)\b.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return html.unescape(text)


def _outputs() -> list[str]:
    out = subprocess.run(["git", "ls-files", "docs/generated"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.split()
    return [f for f in out if f.endswith((".md", ".html"))]


def test_there_are_generated_outputs():
    files = _outputs()
    assert any("/outputs/" in f and f.endswith("memo.html") for f in files)
    assert any(f.endswith("/full.md") for f in files)


@pytest.mark.parametrize("rel", _outputs())
def test_no_code_in_a_generated_output(rel):
    found = CODE.findall(_visible((ROOT / rel).read_text()))
    assert not found, f"{rel} shows decision or experiment codes: {sorted(set(found))[:8]}"


@pytest.mark.parametrize("s, want", [
    ("Sensitivity (D-287): blind tests", "Sensitivity: blind tests"),
    ("part of the gap is measurement (E-074, D-099).", "part of the gap is measurement."),
    ("Alternative estimate (E-074, held, not adopted): with", "Alternative estimate (held, not adopted): with"),
    ("Refit (E-191, D-347; stopped): the rate stays", "Refit (stopped): the rate stays"),
    ("its capacity (E-097: homes per year)", "its capacity (homes per year)"),
    ("80% range 4,619 to 14,241", "80% range 4,619 to 14,241"),
])
def test_no_codes_rule(s, want):
    assert no_codes(s) == want


def test_brief_segments_drop_reference_codes_and_keep_figures():
    n = Num("2,508", "run", "/x", "sig3")
    segs = ["fell below its range (central ", n, "; ", Lit("ref", "D-099"), "); part of the gap is measurement (", Lit("ref", "E-074"), ")."]
    assert segs_without_codes(segs) == ["fell below its range (central ", n, "); part of the gap is measurement."]
    keep = ["Model and Assumptions ", Lit("ref", "limit 13"), "."]
    assert segs_without_codes(keep) == keep
