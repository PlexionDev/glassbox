"""Evidence base (W1, D-106): meta-analysis arithmetic, stored results up to date, assumption pointers."""

from __future__ import annotations

import json
import math

import pytest

from pipeline import evidence as ev


def test_quantiles_match_tables():
    assert ev.norm_ppf(0.975) == pytest.approx(1.959964, abs=1e-6)
    assert ev.t_ppf(0.975, 1) == pytest.approx(12.7062, abs=1e-3)
    assert ev.t_ppf(0.975, 2) == pytest.approx(4.3027, abs=1e-3)
    assert ev.t_ppf(0.975, 10) == pytest.approx(2.2281, abs=1e-3)
    assert ev.t_ppf(0.025, 5) == pytest.approx(-2.5706, abs=1e-3)


def test_dl_by_hand():
    ys, ses = [0.1, 0.3, 0.35, 0.65], [0.1, 0.1, 0.15, 0.2]
    w = [1 / s**2 for s in ses]
    yfe = sum(a * b for a, b in zip(w, ys)) / sum(w)
    q = sum(a * (b - yfe) ** 2 for a, b in zip(w, ys))
    tau2 = (q - 3) / (sum(w) - sum(a * a for a in w) / sum(w))
    ws = [1 / (s**2 + tau2) for s in ses]
    mu = sum(a * b for a, b in zip(ws, ys)) / sum(ws)
    r = ev.dl_pool(ys, ses)
    assert r["fixed_effect"] == pytest.approx(yfe)
    assert r["tau2"] == pytest.approx(tau2)
    assert r["mu"] == pytest.approx(mu)
    assert r["i2"] == pytest.approx((q - 3) / q)
    half = ev.t_ppf(0.975, 2) * math.sqrt(tau2 + r["se"] ** 2)
    assert r["pi_high"] - r["mu"] == pytest.approx(half)


def test_dl_homogeneous_is_fixed_effect():
    r = ev.dl_pool([1.0, 1.0, 1.0], [0.1, 0.2, 0.3])
    assert r["tau2"] == 0 and r["i2"] == 0 and r["mu"] == pytest.approx(1.0)


def test_se_recovery():
    assert ev.study_se({"estimate": 2.0, "ci_low": 1.0, "ci_high": 4.0}, "log") == pytest.approx(math.log(4) / (2 * ev.Z975))
    assert ev.study_se({"estimate": 2.0, "ci_low": 1.0, "ci_high": 3.0}, "linear") == pytest.approx(1 / ev.Z975)
    assert ev.study_se({"estimate": 2.0, "t_stat": 4.0}, "linear") == pytest.approx(0.5)
    assert ev.study_se({"estimate": 2.0}, "linear") is None


def test_range_synthesis_quartiles():
    r = ev.range_synthesis([1, 2, 3, 4, 5])
    assert (r["min"], r["q1"], r["median"], r["q3"], r["max"]) == (1, 2, 3, 4, 5)


def test_implied_response_is_derivative_of_pencil_share():
    p, s, eps = 0.45, 0.57, 1e-6
    # share that pencils after a cost cut of eps (log): 1 - Phi(Phi^-1(1 - p) - eps / s)
    p_after = 1 - ev.norm_cdf(ev.norm_ppf(1 - p) - eps / s)
    assert ev.implied_response(p, s) == pytest.approx((p_after / p - 1) / eps, rel=1e-4)


def test_evidence_tables_up_to_date():
    assert ev.evidence_files(), "no evidence tables"
    assert ev.build(check=True) == 0


def test_every_key_parameter_points_to_its_table():
    params = ev.load_parameters()
    for f in ev.evidence_files():
        doc = json.loads(f.read_text())
        assert doc["studies"], f"{f.name}: no included studies"
        for pid in doc["glassbox_ids"]:
            p = params[pid]
            assert p.get("evidence_table") == f"validation/evidence/{f.name}", f"{pid} should point to {f.name}"
    for pid, p in params.items():
        if "evidence_table" in p:
            assert (ev.ROOT / p["evidence_table"]).exists(), f"{pid}: {p['evidence_table']} missing"


def test_no_restricted_source_in_included_studies():
    """The Rules Gate's restricted-source patterns (tools/rules/config.yaml), plus the Mercatus Center."""
    import re

    import yaml

    cfg = yaml.safe_load((ev.ROOT / "tools/rules/config.yaml").read_text())
    pats = [re.compile(p["pattern"], re.IGNORECASE) for p in cfg["restricted_patterns"]] + [re.compile("mercatus", re.IGNORECASE)]
    for f in ev.evidence_files():
        for s in json.loads(f.read_text())["studies"]:
            blob = json.dumps(s, ensure_ascii=False)
            assert not any(p.search(blob) for p in pats), f"{f.name}:{s['id']} cites a restricted source"
        # the excluded list may not name them either (Rules Gate R12 on JSON); docs/EVIDENCE-BASE.md names them
        excl = json.dumps(json.loads(f.read_text()).get("excluded", []), ensure_ascii=False)
        assert not any(p.search(excl) for p in pats[:-1]), f"{f.name}: excluded list names a restricted source"


def test_compare_rules():
    lit = {"min": 1.0, "q1": 2.0, "median": 3.0, "q3": 4.0, "max": 5.0}
    ok = ev.compare({"min": 1.5, "central": 3.0, "max": 4.5}, lit, "range")
    assert not ok["deviates"] and ok["glassbox_central_vs_literature"] == "inside"
    below = ev.compare({"min": 0.2, "central": 0.5, "max": 1.5}, lit, "range")
    assert below["deviates"] and below["glassbox_central_vs_literature"] == "below" and len(below["flags"]) == 3
    narrow = ev.compare({"min": 2.9, "central": 3.0, "max": 3.1}, lit, "range")
    assert narrow["flags"] == [f for f in narrow["flags"] if "narrower" in f] and len(narrow["flags"]) == 1
    edge = ev.compare({"min": 3.0, "central": 5.0, "max": 7.0}, lit, "range")  # boundaries count as inside
    assert not any("excludes" in f or "outside" in f for f in edge["flags"])


def test_log_scale_pool_and_back_transform():
    studies = [{"id": f"s{i}", "estimate": e, "ci_low": e / 2, "ci_high": e * 2} for i, e in enumerate([1.0, 2.0, 4.0])]
    doc = {"key": "T", "studies": studies, "syntheses": [{"group": "g", "method": "random_effects_dl", "scale": "log", "studies": ["s0", "s1", "s2"], "why": ""}]}
    r = ev.synthesize(doc, {})["syntheses"][0]["result"]
    assert r["mu_display"] == pytest.approx(2.0, rel=1e-6)  # geometric mean of symmetric log estimates
    assert r["ci_low_display"] < 2.0 < r["ci_high_display"] and "pi_low_display" in r


def test_pool_needs_three():
    doc = {"key": "T", "studies": [{"id": "a", "estimate": 1, "se": 0.1}, {"id": "b", "estimate": 2, "se": 0.1}],
           "syntheses": [{"group": "g", "method": "random_effects_dl", "studies": ["a", "b"], "why": ""}]}
    with pytest.raises(ValueError):
        ev.synthesize(doc, {})


def test_glassbox_range_from_yaml_and_multiply():
    params = ev.load_parameters()
    g = ev.glassbox_range({"id": "tod_five_year_share_of_stock", "multiply": 100}, params)
    d = params["tod_five_year_share_of_stock"]["distribution"]
    assert (g["min"], g["central"], g["max"]) == pytest.approx((d["min"] * 100, d["mode"] * 100, d["max"] * 100))


def test_glassbox_range_reported_at_run_time():
    g = ev.glassbox_range({"reported": {"min": 0.2, "central": 0.4, "max": 0.6, "how": "run block"}}, {})
    assert (g["min"], g["central"], g["max"], g["how"]) == (0.2, 0.4, 0.6, "run block")


def test_implied_response_matches_model_central():
    """The model reports the finite-cut response (run.ts); at the fee benchmark's small cut it is close to the marginal one."""
    params = ev.load_parameters()
    p, s = params["share_penciling_now"]["value"], params["yield_dispersion"]["value"]
    cut = 0.05  # 5% cost cut, finite: same formula as pencilAfterCostRatio in model/src/benchmarks.ts
    p_after = 1 - ev.norm_cdf(ev.norm_ppf(1 - p) - math.log(1 / (1 - cut)) / s)
    finite = (p_after / p - 1) / cut
    assert ev.implied_response(p, s) == pytest.approx(finite, rel=0.1)
