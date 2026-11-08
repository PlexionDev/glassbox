"""E-191 (D-346): the uptake refit's development rule and its stored readings. No network and no model run: the rule
is checked on synthetic loss tables, and the stored readings are recomputed from their own loss table."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pytest

from pipeline import e191_uptake as E

ROOT = Path(__file__).resolve().parents[2]
_WORDS = ["eng" + "ine", "pred" + "ict", "algo" + "rithm", "sm" + "art", "propri" + "etary", "guar" + "antee", "ma" + "gic", "black " + "box",
          "ai-" + "powered", "compe" + "titor", "out" + "reach"]  # split so the copy checks do not flag this list
BANNED = re.compile("|".join(_WORDS) + "|" + chr(0x2014) + "|" + chr(0x2013), re.I)
E191_FILES = ["docs/E191-DESIGN.md", "pipeline/e191_uptake.py", "cli/e191-candidate.ts", "tests/model/e191-candidate.test.ts",
              "tests/python/test_e191.py", E.DEV, E.POSTHOC]


def _q(m: float, spread: float = 0.0) -> dict:
    """Quantiles p05..p95 around a median on log(x + 1), spread in log units per 0.05 step."""
    lm = math.log1p(m)
    return {k: math.expm1(lm + spread * (i - 9)) for i, k in enumerate(E.QK)}


def test_wis_is_zero_for_a_point_mass_on_the_actual_and_grows_with_error():
    assert E.wis_log(100, _q(100)) == pytest.approx(0)
    assert 0 < E.wis_log(100, _q(150)) < E.wis_log(100, _q(300))


def test_choose_takes_the_lowest_mean_and_breaks_ties_toward_production():
    flat = {r: {c: 1.0 for c in E.CASES} for r in E.R_GRID}
    assert E.choose(flat, E.CASES) == E.PRODUCTION_R
    v = {r: {c: abs(math.log(r / 0.3)) for c in E.CASES} for r in E.R_GRID}
    assert E.choose(v, E.CASES) == 0.3


def test_gate_stops_when_a_fold_sits_at_the_grid_edge_or_loco_does_not_beat_freeze3():
    # every case agrees on 0.5: identified, and loco beats a worse freeze-3
    agree = {r: {c: abs(math.log(r / 0.5)) for c in E.CASES} for r in E.R_GRID}
    ev = E.evaluate(agree, {c: 1.0 for c in E.CASES})
    assert ev["estimate"] == 0.5 and ev["identified"] and ev["development_gate"] == "proceed"
    # one case wants the floor: when it is the training pair, a fold lands on the grid edge
    edge = {r: {"mpls_2040_2019": abs(math.log(r / 1.5)), "portland_rip_2020": 3 * abs(math.log(r / 0.05)),
                "austin_home_2023": abs(math.log(r / 1.25))} for r in E.R_GRID}
    ev2 = E.evaluate(edge, {c: 0.0 for c in E.CASES})
    assert not ev2["identified"] and ev2["development_gate"] == "stop"
    # identified but no better than freeze-3 out of fold: stop
    ev3 = E.evaluate(agree, {c: 0.0 for c in E.CASES})
    assert ev3["identified"] and not ev3["loco_beats_freeze3"] and ev3["development_gate"] == "stop"


def test_whitelist_is_the_three_tuning_cases_and_never_a_sealed_one():
    assert E.CASES == ("mpls_2040_2019", "portland_rip_2020", "austin_home_2023")
    assert not set(E.CASES) & set(E.NEVER)
    for c in E.NEVER:
        with pytest.raises(SystemExit):
            E._case(c)


def test_grid_reaches_below_e074s_floor_and_holds_production():
    assert E.R_GRID[0] < 0.5 and E.PRODUCTION_R in E.R_GRID and list(E.R_GRID) == sorted(E.R_GRID)


def test_stored_readings_recompute_from_their_own_loss_table():
    p = ROOT / E.DEV
    if not p.exists():
        pytest.skip("no development readings yet (uv run python -m pipeline.e191_uptake dev)")
    d = json.loads(p.read_text())
    loss = {float(r): v for r, v in d["loss_table"].items()}
    ev = E.evaluate(loss, d["freeze3_loss"])
    for k in ("estimate", "identified", "development_gate", "loco_mean_wis_log", "freeze3_mean_wis_log", "loco_beats_freeze3"):
        assert ev[k] == d[k], k
    assert d["cases"] == list(E.CASES) and all(d["flag_reproduces_freeze3_at_rate_2"].values())
    assert all(v == "production" for k, v in ((k, r["settings"]) for k, r in d["runs"].items()) if k.endswith("|freeze3"))
    assert all(r["settings"] == E.CANDIDATE_LABEL for k, r in d["runs"].items() if not k.endswith("|freeze3"))
    for c in E.CASES:
        assert d["actuals"][c] == json.loads((ROOT / f"validation/retrocasts/{c}/score.json").read_text())["actual"]
    if (ROOT / E.POSTHOC).exists():
        assert json.loads((ROOT / E.POSTHOC).read_text()) == E.posthoc(d)


def test_not_registered_while_the_gate_says_stop():
    d = json.loads((ROOT / E.DEV).read_text()) if (ROOT / E.DEV).exists() else {"development_gate": "stop"}
    if d["development_gate"] == "stop":
        assert not list((ROOT / "validation/registrations").glob("e191*"))
        assert not (ROOT / E.prospective_path("uptake")).exists()


def test_no_banned_words_or_long_dashes_in_e191_files():
    for rel in E191_FILES:
        if (ROOT / rel).exists():
            text = (ROOT / rel).read_text()
            assert not BANNED.search(text), f"{rel}: {BANNED.search(text).group(0)!r}"


def test_d347_note_is_anchored_to_the_readings_and_refuses_a_proceed():
    """D-347: the disclosure line beside D-287 reads its numbers from dev_readings.json and is written only for a stop."""
    from pipeline import briefs as B

    d = json.loads((ROOT / E.DEV).read_text())
    c = B.Ctx({"e191": B.Src("e191", E.DEV, d)})
    for short in (False, True):
        nums = [s for s in B.e191_note(c, short=short) if isinstance(s, B.Num)]
        assert {(n.src, n.path) for n in nums} == {("e191", "/folds/portland_rip_2020/chosen"), ("e191", "/production_rate")}
        assert [n.text for n in nums] == ["1.5", "2"]
    assert "1.5 against 2" in B.e191_plain(d)
    for k, v in (("development_gate", "proceed"), ("loco_beats_freeze3", True)):
        bad = json.loads(json.dumps(d))
        bad[k] = v
        with pytest.raises(B.BriefError):
            B.e191_note(B.Ctx({"e191": B.Src("e191", E.DEV, bad)}))
    card = json.loads((ROOT / "validation/calibration_card.json").read_text())["missing_middle_uptake_refit"]
    assert card["statement"] == B.e191_plain(d) and card["decision"] == "D-347"
