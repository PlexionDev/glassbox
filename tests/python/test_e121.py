"""E-121 (D-155): the price-to-cost signal and its fit, on synthetic data (no network, no shared data)."""

import math

import pytest

from pipeline import e121_price_cost as E


def _series(years, value, units):
    return {y: (value(y), units(y)) for y in years}


def test_signal_is_the_lag_year_ratio_against_its_15_year_mean():
    years = range(1990, 2006)
    hpi = {y: 100 * 1.05 ** (y - 1990) for y in years}
    # cost grows 3% a year, so log ratio rises 0.0195 a year; deviation of the last year from the 15-year mean = 7 steps
    ser = {"42001": _series(years, lambda y: 1000 * 1.03 ** (y - 1990) * 10, lambda y: 10)}
    s = E.group_signal(ser, hpi, 2004, "test")
    step = math.log(1.05) - math.log(1.03)
    assert s["x"] == pytest.approx(7 * step)
    assert s["n_per_year"] == 10 and s["counties"] == 1


def test_index_base_and_cost_level_cancel():
    years = range(1990, 2006)
    hpi = {y: 100 + 3 * (y - 1990) for y in years}
    a = E.group_signal({"42001": _series(years, lambda y: 5000 + 40 * y, lambda y: 5)}, hpi, 2004, "t")
    b = E.group_signal({"42001": _series(years, lambda y: 3 * (5000 + 40 * y), lambda y: 5)}, {y: 7 * v for y, v in hpi.items()}, 2004, "t")
    assert a["x"] == pytest.approx(b["x"])


def test_fixed_composition_and_missing_years():
    years = range(1990, 2005)
    hpi = {y: 100.0 for y in years}
    full = _series(years, lambda y: 100.0, lambda y: 1)
    part = {y: (1e9, 1) for y in years if y != 1995}  # a county missing a year is left out of every year
    s = E.group_signal({"42001": full, "42003": part}, hpi, 2004, "t")
    assert s["counties"] == 1 and s["x"] == pytest.approx(0.0)
    assert E.group_signal({"42001": full}, {y: 100.0 for y in years if y != 2000}, 2004, "t") is None


def test_sealed_county_years_refused_in_an_aggregate():
    years = range(2004, 2019)
    ser = {"26081": _series(years, lambda y: 100.0, lambda y: 1)}  # Kent County MI, sealed from 2018
    with pytest.raises(SystemExit, match="sealed county-years"):
        E.group_signal(ser, {y: 100.0 for y in years}, 2018, "t")


def test_candidate_median_is_the_year_weighted_drift():
    m, ym = 50.0, [10.0, 10.0, 10.0, 10.0, 10.0]
    assert E.cand_median(m, ym, 0.0) == m
    g = 0.02
    assert E.cand_median(m, ym, g) == pytest.approx(m * sum(math.exp(g * h) for h in range(1, 6)) / 5)
    assert E.cand_median(0.0, ym, g) == 0.0


def test_fit_folds_leave_overlapping_windows_out():
    assert E.fit_sets(2007) == [2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019]
    assert E.fit_sets(2012) == [2005, 2006, 2007, 2017, 2018, 2019]
    assert all(abs(o - 2015) >= 5 for o in E.fit_sets(2015))


def test_best_beta_recovers_a_drift_and_ties_to_zero():
    rows = []
    for i, x in enumerate([-0.3, -0.1, 0.1, 0.3] * 5):
        g = 0.1 * x
        ym = [10.0] * 5
        a = sum(10 * math.exp(g * h) for h in range(1, 6))
        rows.append({"o": 2012, "g": f"42{i:03d}", "s": "42", "a": a, "m": 50.0, "ym": ym})
    xs = {"2012": {r["g"]: x for r, x in zip(rows, [-0.3, -0.1, 0.1, 0.3] * 5)}}
    tab = E.abs_err_table(rows, xs)
    b, _ = E.best_beta(tab, {"42"}, [2012])
    assert b == pytest.approx(0.1)
    flat = [{**r, "a": 50.0} for r in rows]
    zero = {"2012": {r["g"]: 0.0 for r in rows}}
    assert E.best_beta(E.abs_err_table(flat, zero), {"42"}, [2012])[0] == 0.0  # every beta ties: smallest |beta|


def test_coverage_uses_exact_cluster_counts():
    hr = {"cells": {"county|total|origin=2010": {"n": 3, "clusters": {"01": [2, 0, 0, 0, 0, 1, 0, 0, 2, 2] + [0] * 10, "02": [1, 0, 0, 0, 0, 0, 0, 0, 1, 1] + [0] * 10}}}}
    assert E.coverage(hr, "county", 0.8) == pytest.approx(1.0)
    assert E.coverage(hr, "county", 0.5) == pytest.approx(1 / 3)


def test_backtest_refuses_cycle_drift_output_under_validation(tmp_path):
    import subprocess
    root = E.ROOT
    f = tmp_path / "d.json"
    f.write_text('{"by_origin": {"2012": {}}}')
    p = subprocess.run(["node", "cli/baseline-backtest.ts", "--origins", "2012", "--cycle-drift", str(f), "--out", "validation/x_e121.json"],
                       cwd=root, capture_output=True, text=True)
    assert p.returncode != 0 and "may not be written under validation" in (p.stderr + p.stdout)


def _rows(bias):
    rows = []
    for s in ["01", "02", "04"]:
        for o in E.ORIGINS:
            for i, t in enumerate(E.TYPES):
                m = 100.0
                a = (m + 1) * math.exp(bias + 0.01 * i) - 1
                rows.append({"o": o, "g": f"{s}{i:03d}", "s": s, "t": t, "a": a, "m": m, "last3": 100.0})
    return rows


def _hr(cov80, cov50):
    cl = lambda n: [n] + [0] * 3 + [round(n * cov50)] + [0] * 2 + [round(n * cov80)] + [0] * 11
    cells = {f"{lvl}|total|origin={o}": {"clusters": {s: cl(10) for s in ["01", "02", "04"]}} for lvl in ["county", "state"] for o in E.ORIGINS}
    rows = [[o, s, 1000, 0, 1000 * math.exp(-0.1), 0, 0, 0, 900, 0, 0] for o in E.ORIGINS for s in ["01", "02", "04"]]
    return {"cells": cells, "state_rows": rows}


def test_evaluate_gate_logic_on_synthetic_rows():
    retro = [{"case": c, "candidate": n, "is_over_actual": 1.0, "inside_80": True} for c in E.CASES for n in ["C0", E.NAME]]
    prod, cand = {"rows": _rows(0.3)}, {"rows": _rows(0.0)}
    hp, hc = _hr(0.8, 0.5), _hr(0.8, 0.5)
    hc["state_rows"] = [[*r[:4], 1000.0, *r[5:]] for r in hp["state_rows"]]
    res = E.evaluate(prod, cand, hp, hc, retro)
    g = res["gates"]
    assert g["T1_pooled_bias"] and g["N1_coverage_80_county_and_state"] and g["N2_coverage_50_county_and_state"] and g["N3_bias_by_county_type"]
    assert res["state"]["gain"] > 0 and res["state"]["mae_last1"] == pytest.approx(abs(math.log(1001 / 901)), abs=1e-4)
    worse = E.evaluate(cand, prod, hc, hp, retro)
    assert not worse["gates"]["T1_pooled_bias"] and not worse["gates"]["N3_bias_by_county_type"]
