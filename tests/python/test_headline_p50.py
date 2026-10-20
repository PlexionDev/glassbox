"""D-230 (Paul, 2026-10-19): every published headline is the median (P50) of the simulation draws, never the result at
the inputs' stated central values. Checked on the committed briefs, the Policy Scenario Comparison and the app's
bundle builder."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANCHOR = re.compile(r'<span class="n" data-src="(\w+)" data-path="([^"]+)"')
PUBLISHED = sorted((ROOT / "docs/generated").glob("*/*.md")) + [ROOT / "docs/POLICY_SCENARIO_COMPARISON.md"]


def _paths(text: str):
    return [(m.group(1), m.group(2)) for m in ANCHOR.finditer(text)]


def test_headline_sentences_cite_draw_percentiles_only():
    """The bold headline of every brief: its homes figures are the run's P10, P50 and P90."""
    seen = 0
    for f in PUBLISHED:
        for line in f.read_text().splitlines():
            if not line.startswith("**") or "likely to be permitted" not in line:
                continue
            seen += 1
            for src, p in _paths(line):
                if src == "run" and ("five_year" in p or "increment" in p):
                    assert re.search(r"/p(10|50|90)$", p), f"{f.name}: headline cites {p}"
            assert re.search(r'data-path="[^"]+/p50"', line), f"{f.name}: headline has no P50"
    assert seen >= 10


def test_central_estimate_is_always_the_p50():
    """'central estimate' / '(central N)' in any published text is the P50 of the draws."""
    for f in PUBLISHED:
        for m in re.finditer(r'[Cc]entral(?: estimate)?\s*(?:\(<span class="k"[^>]*>[^<]*</span>\))?\s*<span class="n" data-src="\w+" data-path="([^"]+)"', f.read_text()):
            assert m.group(1).endswith("p50"), f"{f.name}: 'central' cites {m.group(1)}"


def test_no_published_number_is_a_central_input_value():
    """Nothing published cites a value computed at the stated central inputs (kept in runs only as a labelled diagnostic)."""
    for f in PUBLISHED:
        for src, p in _paths(f.read_text()):
            if src == "med":  # the inputs' stated central values, shown beside their draw medians by design (D-230)
                continue
            assert "central_input_diagnostics" not in p and not p.endswith("_central"), f"{f.name}: {p}"
            assert "/glassbox_range/central" not in p, f"{f.name}: {p} (the model's value is its draw median)"
            if "/central/" in p or p.endswith("/central"):
                assert p.startswith("/long_range_context/"), f"{f.name}: {p}"  # the central release-speed variant, labelled


def test_app_bundles_read_no_central_input_value():
    src = (ROOT / "app/scripts/build-bundles.ts").read_text()
    assert "glassbox_range.central" not in src and "_central" not in src and "central_input_diagnostics" not in src
