"""E-185 split check (D-315): the committed JSON matches a fresh recomputation from county ids and the protocol."""

from __future__ import annotations

import json
from pathlib import Path

from validation.accuracy import e185_split_check as S

ROOT = Path(__file__).resolve().parents[2]
SAVED = json.loads((ROOT / "validation/accuracy/e185_split_check.json").read_text())


def test_saved_matches_fresh_build():
    assert SAVED == S.build()


def test_split_covers_usable_list_once():
    geoids = [r["geoid"] for r in SAVED["counties"]]
    assert len(geoids) == len(set(geoids)) == SAVED["counts"]["usable"]
    assert SAVED["counts"]["test"] + SAVED["counts"]["development"] == SAVED["counts"]["usable"]
    assert all(r["half"] == ("test" if r["u"] < 0.5 else "development") for r in SAVED["counties"])


def test_rule_matches_registration_salt():
    assert "glassbox-partA-2026-10-25|" in SAVED["rule"]


def test_shortfall_reported_when_below_minimum():
    proto = json.loads((ROOT / "validation/protocol_v2.json").read_text())["eligible_lot_test"]["components"]
    for cid in ("A3", "A4"):
        below = SAVED["counts"]["test"] < proto[cid]["min_counties"]
        assert below == any(s["component"] == cid for s in SAVED["shortfalls"])
    assert SAVED["pass_possible"] is (not SAVED["shortfalls"])


def test_locked_ids_are_the_registered_ones():
    doc = (ROOT / "docs/ACCURACY-PARTA-REGISTRATION.md").read_text()
    for fam, ids in S.LOCKED_PA.items():
        assert ", ".join(ids) in doc, fam
