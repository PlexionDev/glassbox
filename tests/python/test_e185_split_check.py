"""E-185 split check (D-315): the committed JSON matches a fresh recomputation from county ids and the protocol."""

from __future__ import annotations

import json
from pathlib import Path

from validation.accuracy import e185_split_check as S

ROOT = Path(__file__).resolve().parents[2]
SAVED = json.loads((ROOT / "validation/accuracy/e185_split_check.json").read_text())


def test_saved_matches_fresh_build():
    fresh = S.build()
    saved_proto = SAVED["inputs"]["protocol"]
    if fresh["inputs"]["protocol"]["version"] != saved_proto["version"]:  # D-389: built under 2.3, archived byte for byte
        import hashlib
        arch = ROOT / "validation/protocol_archive" / f"protocol_v2_{saved_proto['version']}_{saved_proto['sha256'][:8]}.json"
        assert hashlib.sha256(arch.read_bytes()).hexdigest() == saved_proto["sha256"]
        fresh["inputs"]["protocol"] = saved_proto
    assert SAVED == fresh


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


def test_amendment_2_moves_locked_units_to_test():
    a = SAVED["amendment_2"]
    am = json.loads((ROOT / "validation/accuracy/e185_amendment_2.json").read_text())
    assert a["moved_to_test"] == ["42017", "42063"] == SAVED["locked_units_in_development"]["geoids"]
    assert a["counts"] == {"test": 8, "development": 3}
    assert a["test"] == am["split_as_amended"]["test"] and a["development"] == am["split_as_amended"]["development"]
    assert a["locked_units_left_in_development"] == [] and a["hoa_beta_fittable"] is False
    assert SAVED["pass_possible"] is False and all(s["test_counties_at_most"] == 8 for s in SAVED["shortfalls"])


def test_amendment_2_is_pre_score_linked_and_registration_checks_pass():
    import hashlib

    from pipeline import protocol_v2 as P

    am_path = ROOT / "validation/accuracy/e185_amendment_2.json"
    reg_path = ROOT / "validation/registrations/e185_registration.json"
    am, reg = json.loads(am_path.read_text()), json.loads(reg_path.read_text())
    entry = next(e for e in json.loads((ROOT / "validation/experiments.json").read_text())["experiments"] if e["id"] == "E-185")
    link = entry["amendment_before_score"]["amendment_2"]
    assert link["file"] == "validation/accuracy/e185_amendment_2.json"
    assert link["sha256"] == hashlib.sha256(am_path.read_bytes()).hexdigest()
    assert am["registration_sha256"] == hashlib.sha256(reg_path.read_bytes()).hexdigest()
    assert am["nothing_scored"] and not am["gating_thresholds_changed"] and entry["decision"] in ("pending", "closed unscored")  # D-390: closed, never scored
    amended = {**reg, "holdout": am["holdout_as_amended"]}
    proto = P.load_protocol()
    assert P.check_registration(reg) == [] and P.check_registration(amended) == []
    assert P.check_eligible_lot_test(amended, proto) == []
