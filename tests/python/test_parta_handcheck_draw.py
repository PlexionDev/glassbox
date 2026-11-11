"""E-185 amendment 3 (D-321): the A1/A2 draw is fixed now, refuses to run before the scoring commit, and its sheets
never show the stack's verdict."""

from __future__ import annotations

import pytest

from pipeline.parta import handcheck_draw as H

DC = {"42001": "suburban", "42015": "rural", "42101": "urban"}


def _ids(g, n):
    return [f"{g}:{i}" for i in range(1, n + 1)]


def test_refuses_before_scoring_commit():
    with pytest.raises(H.ScoringLocked):
        H.main()


def test_order_and_allocation():
    assert H.order(["42015:10", "42001:9", "42015:2"]) == ["42001:9", "42015:2", "42015:10"]
    assert H.order(["42015:b", "42015:a10", "42015:a2"]) == ["42015:a10", "42015:a2", "42015:b"]
    a = H.allocate({"rural": 50, "suburban": 30, "urban": 20}, 100)
    assert a == {"rural": 50, "suburban": 30, "urban": 20}
    a = H.allocate({"rural": 1, "suburban": 1000, "urban": 1}, 100)
    assert sum(a.values()) == 100 and a["rural"] <= 1 and a["urban"] <= 1
    assert sum(H.allocate({"rural": 5, "suburban": 3, "urban": 0}, 100).values()) == 8


def test_draw_is_deterministic_and_blind():
    pools = {"3": {"removed": _ids("42001", 300) + _ids("42015", 200)}, "4": {"removed": []}}
    kept = _ids("42101", 900) + _ids("42015", 900)
    a, b = H.draw(pools, kept, DC), H.draw(pools, kept, DC)
    assert a == b
    assert len(a["key"]["3"]["removed"]) == 100 and len(a["key"]["3"]["kept"]) == 400
    assert a["key"]["4"]["result"].startswith("INSUFFICIENT EVIDENCE") and "4" not in a["sheets"]
    rows = a["sheets"]["3"]
    assert len(rows) == 500 and all(set(r) == {"lot", "county"} for r in rows)  # no pool, no verdict
    assert [r["lot"] for r in rows] != a["key"]["3"]["removed"] + a["key"]["3"]["kept"]  # shuffled


def test_amendment_3_is_pre_score_linked_and_fixes_the_code():
    import hashlib
    import json
    from pathlib import Path

    from pipeline import protocol_v2 as P

    root = Path(__file__).resolve().parents[2]
    am_path = root / "validation/accuracy/e185_amendment_3.json"
    am = json.loads(am_path.read_text())
    e = next(x for x in json.loads((root / "validation/experiments.json").read_text())["experiments"] if x["id"] == "E-185")
    link = e["amendment_before_score"]["amendment_3"]
    assert link["sha256"] == hashlib.sha256(am_path.read_bytes()).hexdigest() and e["decision"] in ("pending", "closed unscored")  # D-390: closed, never scored
    assert am["rule"]["code"]["sha256"] == hashlib.sha256((root / am["rule"]["code"]["path"]).read_bytes()).hexdigest()
    reg_path = root / "validation/registrations/e185_registration.json"
    assert am["registration_sha256"] == hashlib.sha256(reg_path.read_bytes()).hexdigest()
    for prev in am["previous_amendments"]:
        assert prev["sha256"] == hashlib.sha256((root / prev["file"]).read_bytes()).hexdigest()
    assert P.check_registration(json.loads(reg_path.read_text())) == []
    assert am["rule"]["seed"] == H.SEED and H.SAMPLE == {"removed": 100, "kept": 400}
