"""P3 dated rules register (D-248): validation/rules_register.json is complete, every sourced rule is cited with its
release-archive entry, the model's thresholds are all compared with the register, and the annual tables carry the
current year."""

import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pipeline import rules_build as B  # noqa: E402

REG = json.loads((ROOT / "validation/rules_register.json").read_text())


def test_structure():
    assert B.check(REG) == []


def test_every_citation_is_in_the_release_archive():
    shard = json.loads((ROOT / "validation/release_archive/rules_register.json").read_text())["releases"]
    have = {(r["sha256"], r["archive_path"]) for r in shard}
    for r in REG["rules"]:
        for c in r["sources"]:
            assert (c["sha256"], c["archive_path"]) in have, f"{r['id']}: {c['source']} not in the release archive"
            assert c["anchor_verified"] and len(c["anchor"].split()) < 15


def test_no_excluded_source():
    for s in REG["sources"].values():
        assert "fanniemae" not in s["url"] and "freddiemac" not in s["url"] and "iccsafe" not in s["url"] and "pacodeandbulletin" not in s["url"]


def test_current_year_loan_limits_present():
    y = dt.date.today().year
    for p in ("fhfa", "fha"):
        years = [t["year"] for t in REG["loan_limits"][p]["tables"]]
        assert y in years, f"{p} loan limits for {y} missing: run python -m pipeline.rules_register fetch && build"


def test_model_thresholds_point_at_rules_and_files():
    ids = {r["id"] for r in REG["rules"]}
    for t in REG["model_thresholds"]:
        assert t["rule"] is None or t["rule"] in ids
        f = t["where"].split(" ")[0]
        assert (ROOT / f).exists(), f
        if t["agrees"] is False:
            assert t["follow_up"] and ("P2" in t["follow_up"] or "P6" in t["follow_up"])


def test_not_sourced_listed_and_no_dates_invented():
    for r in REG["rules"]:
        if r["status"] == "not sourced":
            assert r["id"] in REG["not_sourced"] and not r["sources"] and r["effective_date"] is None


def test_anchors_reverified_when_the_fetched_texts_are_present():
    import pytest
    if not B.RAW.exists():
        pytest.skip("data/raw/rules_register not fetched (python -m pipeline.rules_register fetch)")
    texts = {}
    for r in REG["rules"]:
        for c in r["sources"]:
            texts.setdefault(c["source"], B._norm(B._text(c["source"])))
            assert B._norm(c["anchor"]) in texts[c["source"]], (r["id"], c["anchor"])
