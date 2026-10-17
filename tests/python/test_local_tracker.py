"""Local implementation tracker (W4, D-109): the committed Pennsylvania file is valid and its sources are allowed."""

import copy
import json
from pathlib import Path

from pipeline import local_tracker as lt

TRACKER = json.loads(Path("assumptions/local_implementation/42.json").read_text())


def test_committed_tracker_is_valid():
    assert lt.check(TRACKER) == []


def test_coverage_matches_rows():
    assert TRACKER["coverage"] == lt.coverage(TRACKER)
    assert TRACKER["coverage"]["municipalities_tracked"] == len(TRACKER["municipalities"])


def test_no_source_on_a_code_host():
    urls = [s["url"] for m in TRACKER["municipalities"] for s in m["sources"]]
    assert urls and not [u for u in urls if any(h in u for h in lt.FORBIDDEN_HOSTS)]


def test_check_catches_bad_rows():
    bad = copy.deepcopy(TRACKER)
    m = bad["municipalities"][0]
    m["sources"] = [{"url": "https://ecode360.com/x", "publisher": "x", "terms": "x", "retrieved": "2026-10-17"}]
    m["adu"]["status"], m["adu"]["occupancy"] = "adopted", "family_only"
    errs = lt.check(bad)
    assert any("not allowed" in e for e in errs) and any("family-only" in e for e in errs)
    bad["municipalities"].append(copy.deepcopy(bad["municipalities"][1]))
    assert any("listed twice" in e for e in lt.check(bad))


def test_weights_never_exceed_the_county():
    by_county: dict[str, int] = {}
    for m in TRACKER["municipalities"]:
        by_county[m["county"]] = by_county.get(m["county"], 0) + m["sf_detached"]
    assert all(v <= TRACKER["county_sf_detached"][c] for c, v in by_county.items())
