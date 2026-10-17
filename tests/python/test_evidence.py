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
