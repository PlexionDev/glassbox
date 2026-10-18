"""E-134 (D-169): economic conditions built from the held-out back-test (pipeline/economy_conditions.py)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from pipeline import economy_conditions as E

ROOT = Path(__file__).resolve().parents[2]


def test_error_sign_quantile_and_centring():
    assert E.le(110, 99) > 0 and E.le(90, 99) < 0  # + = model too low
    xs = [0.0, 1.0, 2.0, 3.0, 4.0]
    assert E.quant(xs, 0) == 0 and E.quant(xs, 1) == 4 and E.quant(xs, 0.5) == 2 and math.isclose(E.quant(xs, 0.1), 0.4)
    s, w = E.conditioned([0.3, -0.1, 0.5, 0.1, 0.2])
    assert s == 0.2 and w == sorted(w) and w[2] == 0


def test_leave_one_state_out_uses_other_states_only():
    # State "b" is far off; with it held out, "a"'s rows are scored on "c" alone and vice versa.
    rows = [{"s": s, "o": 2006, "t": "rural", "a": a, "m": 100} for s, a in [("a", 50), ("a", 52), ("c", 51), ("c", 49), ("b", 400), ("b", 410)]]
    r = E.loso(rows)
    assert r["overall"]["n_rows"] == 6 and set(r) >= {"overall", "rural", "statewide_level_reported"}
    assert r["suburban"] == {"n_rows": 0}
    # Held-out "b" is scored on a and c (around 0.5x the median), so it falls outside its 80% range.
    assert r["rural"]["coverage_80"] < 1


def test_build_refuses_rows_that_are_not_the_committed_ones(tmp_path):
    bad = tmp_path / "rows.json"
    bad.write_text(json.dumps({"settings": {"sealed_excluded": {"county_years_dropped": 1}}, "rows": []}))
    with pytest.raises(SystemExit, match="not the committed E-108b rows"):
        E.build(bad)


def test_committed_check_passes_and_matches_the_registered_gates():
    chk = json.loads((ROOT / "validation/experiments/e134/check.json").read_text())
    assert chk["G2_construction"]["pass"] and chk["G3_leave_one_state_out"]["pass"]
    cyc = json.loads((ROOT / "validation/baseline_cycle_bias.json").read_text())
    assert chk["G2_construction"]["rows_file_sha256"] == cyc["rows_file_sha256"]
    for c, w in (("downturn", "bust"), ("expansion", "expansion")):
        assert chk["G2_construction"]["phases"][c]["reproduced"]["overall"] == cyc["windows"][w]["overall"]["median_signed_log_error"]
        g = chk["G3_leave_one_state_out"]["results"][c]
        assert 0.75 <= g["overall"]["coverage_80"] <= 0.85 and abs(g["overall"]["median_signed_log_error"]) <= 0.05
        assert all(0.70 <= g[t]["coverage_80"] <= 0.90 and abs(g[t]["median_signed_log_error"]) <= 0.10 for t in E.TYPES)


def test_framing_sentence_is_the_same_everywhere():
    f = json.loads((ROOT / "validation/economy_conditions.json").read_text())["framing"]
    assert f == E.FRAMING
    card = json.loads((ROOT / "validation/calibration_card.json").read_text())["economy_conditions"]
    assert card["text"] == f
    for doc in ("docs/MODEL_AND_ASSUMPTIONS.md", "CLAUDE.md"):
        assert f in (ROOT / doc).read_text(), doc
    disclosure = "The baseline ran high in the 2005–2009 bust and low in the 2010s expansion; see D-168."
    assert disclosure in card["cycle_bias_disclosure"] and disclosure in (ROOT / "docs/MODEL_AND_ASSUMPTIONS.md").read_text()


def test_runs_record_masks_the_no_inspection_states():
    p = ROOT / "validation/experiments/e134/runs.json"
    runs = json.loads(p.read_text())
    from pipeline import no_inspection
    for st in no_inspection.masked_fips():
        assert runs["states"][st] == {"masked_D157": True, "pass": runs["states"][st]["pass"]}  # pass/fail only
    assert runs["G4_pass"] and all(v["pass"] for v in runs["states"].values())
