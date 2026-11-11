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


def test_downturn_stress_is_the_e043_recession_path():
    """E-135 (D-173): cli/run.ts DOWNTURN_STRESS equals pipeline/stress_tests.py STRESSES['recession'] (changes from today)."""
    import re
    from pipeline import stress_tests as T
    src = (ROOT / "cli/run.ts").read_text()
    m = re.search(r"const DOWNTURN_STRESS = \{([^}]*)\} as const;", src)
    assert m, "DOWNTURN_STRESS not found in cli/run.ts"
    ts = {k.strip(): v.strip() for k, v in (kv.split(":") for kv in re.sub(r"creditShock: \[[^\]]*\],?", "", m.group(1)).split(",") if kv.strip())}
    credit = re.search(r"creditShock: \[([^\]]*)\]", m.group(1)).group(1).replace(" ", "")
    args = T.STRESSES["recession"]["args"]
    sets = {args[i + 1].split("=")[0]: float(args[i + 1].split("=")[1]) for i in range(len(args)) if args[i] == "--set"}
    assert float(ts["treasuryShiftPp"]) == sets["treasury_10y_shift_pp"]
    assert math.isclose(float(ts["riskPremiumUp"]), sets["risk_premium_small_builder"] - T._central("risk_premium_small_builder"), abs_tol=1e-9)
    assert math.isclose(float(ts["constructionSpreadUp"]), sets["construction_rate_spread"] - T._central("construction_rate_spread"), abs_tol=1e-9)
    assert float(ts["costToValueDriftPct"]) == sets["cost_to_value_drift_pct"]
    demand = dict(kv.split("=") for kv in args[args.index("--demand-shock") + 1].split(","))
    assert float(ts["jobs"]) == float(demand["jobs"]) and float(ts["lf"]) == float(demand["lf"])
    assert credit == args[args.index("--credit-shock") + 1]


def test_stress_label_is_the_same_everywhere():
    label = E.STRESS_LABEL
    assert label in E.INCREMENTS
    assert json.loads((ROOT / "validation/economy_conditions.json").read_text())["increments"] == E.INCREMENTS
    for doc in ("cli/run.ts", "docs/DECISIONS.md", "docs/MODEL_AND_ASSUMPTIONS.md", "CLAUDE.md"):
        assert label in (ROOT / doc).read_text() or label[0].upper() + label[1:] in (ROOT / doc).read_text(), doc
    # coordinator ruling after D-396: on screen the label carries no experiment code (the sources view keeps E-043)
    import re
    shown = re.sub(r" \((?:E|D)-\d{3}[a-z]?\)", "", label)
    ui = (ROOT / "app/src/components/GuidedAnswer.tsx").read_text()
    assert shown in ui or shown[0].upper() + shown[1:] in ui


def test_e135_runs_record_masks_the_no_inspection_states():
    runs = json.loads((ROOT / "validation/experiments/e135/runs.json").read_text())
    from pipeline import no_inspection
    for st in no_inspection.masked_fips():
        assert runs["states"][st] == {"masked_D157": True, "pass": runs["states"][st]["pass"]}  # pass/fail only
    assert runs["label"] == E.STRESS_LABEL
