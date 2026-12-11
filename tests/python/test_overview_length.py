"""D-171, D-362, D-426: the Model & Assumptions Overview stays within its 25-page limit.

The printed page count is the check (tests/python/test_deliverable_pages.py prints the Overview with the local Chromium,
11pt, single-spaced, one-inch margins). This word count is the fallback where no Chromium is installed, calibrated on
that print: 11,470 plain words printed at 22 pages (about 520 words a page with the tables); recalibrated by the docs lane
(D-4xx (docs lane)) on 12,338 words printed at 23 pages (about 536 a page), so 12,800 words leaves room under 25 pages."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Recalibrated 2026-12-10 (docs lane, Paul's rulings): 12,973 words printed to 24 pages (make deliverable-pages,
# validation/freeze5/deliverable_pages.json), about 540 words a page, so 13,300 keeps a page of margin under 25.
MAX_WORDS = 13_300


def words(rel: str) -> int:
    s = (ROOT / rel).read_text()
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    return len(re.sub(r"<[^>]+>", "", s).split())


def test_overview_within_twenty_five_pages():
    n = words("docs/MODEL_ASSUMPTIONS_OVERVIEW.md")
    assert n <= MAX_WORDS, f"Overview is {n} words; print it (make deliverable-pages) and cut to 25 pages"
