"""E-128 (D-158): pooled older-owner release ranges — components, quantiles, county term, humming rows."""

import math

from pipeline import humming as H
from pipeline import release_backtest as R


def _rows(by_state):
    return [{"state": s, "e": x} for s, xs in by_state.items() for x in xs]


def test_components_between_and_within():
    c = R.components(_rows({"A": [-0.15, -0.05, -0.15, -0.05], "B": [0.05, 0.15, 0.05, 0.15]}))
    assert abs(c["within"] - 4 * 0.05**2 * 2 / 6) < 1e-12
    assert abs(c["tau2"] - (0.02 - c["within"] / 4)) < 1e-12  # variance of the two state means (0.02) minus within / n
    assert abs(c["mu"]) < 1e-12
    assert R.components(_rows({"A": [-0.1, 0.1], "B": [-0.1, 0.1]}))["tau2"] == 0.0  # floored
    assert abs(sum(w for _, w in c["resid"]) - 2) < 1e-12  # states weighted equally


def test_retention_and_triangular():
    r = {"65_74": 0.02, "75_84": 0.04, "85_plus": 0.16}
    assert abs(R.retention("65_74_to_75_84", r, None) - 0.98**5 * 0.96**5) < 1e-12
    assert abs(R.retention("75_plus_to_85_plus", r, 1.0) - 0.96**5 * 0.84**5) < 1e-12
    assert abs(R.retention("75_plus_to_85_plus", r, 0.0) - 0.84**10) < 1e-12
    d = {"min": 1.0, "mode": 2.0, "max": 4.0}
    assert R.tri_q(0.0, d) == 1.0 and abs(R.tri_q(1.0, d) - 4.0) < 1e-12 and abs(R.tri_q(1 / 3, d) - 2.0) < 1e-12
    assert abs(R.wquantile([0.0, 1.0], [1.0, 1.0], 0.5) - 0.5) < 1e-12


def test_county_term_widens_and_zero_term_matches_shared_draws():
    dists = {b: {"min": 0.8 * m, "mode": m, "max": 1.2 * m} for b, m in R.REFERENCE.items()}
    shared = R.model_errors("65_74_to_75_84", dists, {}, None)
    zero = R.model_errors("65_74_to_75_84", dists, {"65_74": 0.0, "75_84": 0.0}, None)
    wide = R.model_errors("65_74_to_75_84", dists, {"65_74": 0.2, "75_84": 0.2}, None)
    assert shared == zero
    q = lambda m, p: R.quantile(m, p)
    assert q(wide, 0.9) - q(wide, 0.1) > q(shared, 0.9) - q(shared, 0.1)
    assert abs(q(shared, 0.5)) < 0.01  # centred on the reference modes


def test_fit_recovers_a_shift_on_synthetic_counties():
    # every county retains exp(0.05) times the reference share: the fitted modes release fewer homes, the county term ~0
    rows = {"65_74_to_75_84": [], "75_plus_to_85_plus": []}
    for s in ("A", "B", "C"):
        for i in range(30):
            jitter = 0.002 * ((i % 5) - 2)
            base = R.retention("65_74_to_75_84", R.REFERENCE, None)
            rows["65_74_to_75_84"].append({"geoid": f"{s}{i}", "state": s, "o10": 10000, "o20": round(10000 * base * math.exp(0.05 + jitter)), "w": None})
            w = 0.6
            base = R.retention("75_plus_to_85_plus", R.REFERENCE, w)
            rows["75_plus_to_85_plus"].append({"geoid": f"{s}{i}", "state": s, "o10": 10000, "o20": round(10000 * base * math.exp(jitter)), "w": w})
    f = R.fit_pooled(rows, ["A", "B", "C"])
    assert f["rates"]["65_74"]["mode"] < R.REFERENCE["65_74"] and f["rates"]["75_84"]["mode"] < R.REFERENCE["75_84"]
    assert abs(f["components"]["65_74_to_75_84"]["mu"] - 0.05) < 0.002
    assert f["county_sd"]["65_74"] < 0.05
    m = R.model_errors("65_74_to_75_84", f["rates"], f["county_sd"], None)
    assert abs(R.quantile(m, 0.5) - 0.05) < 0.01


def test_humming_release_rows_use_holdout_ranges():
    rows = [{"geoid": f"{s}{i}", "state": s, "e": 0.0, "lo80": -1.0 if i < 8 else 0.5, "hi80": 1.0, "lo50": -0.5 if i < 5 else 0.5, "hi50": 0.5}
            for s in ("04", "12") for i in range(10)]
    rel = {"cohorts": {"65_74_to_75_84": {"counties": 20, "by_state": {}, "share_of_counties_within_model_range": 0.5}},
           "holdout": {"mechanism": "test", "cohorts": {"65_74_to_75_84": rows}}}
    (row,) = H.release_rows(rel)
    assert row["coverage_80"] == 0.8 and row["coverage_50"] == 0.5 and row["n_independent_cases"] == 2
    assert row["status_80"] == "met" and row["status_50"] == "met" and row["ci95_80"][0] is not None
    (old,) = H.release_rows({"cohorts": rel["cohorts"]})
    assert old["coverage_50"] is None and old["coverage_80"] == 0.5


def test_sym2_shape_is_symmetric_and_recentred():
    # E-132 (D-166): two-parameter symmetric relative triangle; the combined draws' median is recentred on mu
    d = R._sym([0.0, 0.0], 0.02)
    assert abs(d["mode"] - 0.02) < 1e-12 and abs((d["max"] - d["mode"]) - (d["mode"] - d["min"])) < 1e-12
    rows = {"65_74_to_75_84": [], "75_plus_to_85_plus": []}
    for s, shift in (("A", 0.03), ("B", 0.07), ("C", 0.05)):
        for i in range(30):
            jitter = 0.03 * ((i % 7) - 3) / 3
            base = R.retention("65_74_to_75_84", R.REFERENCE, None)
            rows["65_74_to_75_84"].append({"geoid": f"{s}{i}", "state": s, "o10": 10000, "o20": round(10000 * base * math.exp(shift + jitter)), "w": None})
            base = R.retention("75_plus_to_85_plus", R.REFERENCE, 0.6)
            rows["75_plus_to_85_plus"].append({"geoid": f"{s}{i}", "state": s, "o10": 10000, "o20": round(10000 * base * math.exp(jitter)), "w": 0.6})
    f = R.fit_pooled(rows, ["A", "B", "C"], "sym2")
    for b in ("65_74", "75_84", "85_plus"):
        r = f["rates"][b]
        assert abs((r["max"] - r["mode"]) - (r["mode"] - r["min"])) < 1e-9
    fit = f["components"]["65_74_to_75_84"]["fit"]
    assert fit["converged"] and "recentre_multiplier" in fit
    m = R.model_errors("65_74_to_75_84", f["rates"], f["county_sd"], None, kx=30, kz=15)
    assert abs(R.quantile(m, 0.5) - f["components"]["65_74_to_75_84"]["mu"]) < 0.002
