"""D-171, D-362: the Model & Assumptions Overview stays within its 25-page limit.

No PDF of the Overview is built in tests (pandoc is not a dependency), so the limit is checked the way D-171 sized it:
plain words (comments and tags removed) at 500 words a page, with room left for tables. The Policy Scenario
Comparison's 4 pages are checked on its PDF by the Rules Gate (R16, tools/rules/config.yaml)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORDS_PER_PAGE, PAGES, TABLE_ALLOWANCE = 500, 25, 0.9  # a tenth of the pages left for table overhead


def words(rel: str) -> int:
    s = (ROOT / rel).read_text()
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    return len(re.sub(r"<[^>]+>", "", s).split())


def test_overview_within_twenty_five_pages():
    n = words("docs/MODEL_ASSUMPTIONS_OVERVIEW.md")
    assert n <= WORDS_PER_PAGE * PAGES * TABLE_ALLOWANCE, f"Overview is {n} words, about {n / WORDS_PER_PAGE:.1f} pages before tables"
