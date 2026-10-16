"""Stage C effect estimation: the estimators recover known answers on synthetic data."""

import math

from pipeline import effect_estimation as E


def test_simplex_weights_recover_an_exact_blend():
    d1 = [1.0, 2.0, 3.0, 2.0, 1.0, 2.0]
    d2 = [2.0, 1.0, 1.0, 3.0, 2.0, 1.0]
    d3 = [5.0, 5.0, 0.0, 1.0, 4.0, 2.0]
    y = [0.7 * a + 0.3 * b for a, b in zip(d1, d2)]
    w = E.simplex_weights(y, [d1, d2, d3], iters=3000)
    assert abs(w[0] - 0.7) < 0.02 and abs(w[1] - 0.3) < 0.02 and w[2] < 0.02
    assert abs(sum(w) - 1) < 1e-9 and min(w) >= 0


def test_did_recovers_a_known_effect_with_parallel_trends():
    years = list(range(2010, 2020))
    ctrl = {f"c{i}": {y: 100.0 * (1.05 ** (y - 2010)) * (1 + 0.1 * i) for y in years} for i in range(5)}
    treated = {"t": {y: 50.0 * (1.05 ** (y - 2010)) * (1.2 if y >= 2017 else 1.0) for y in years}}
    r = E.did(treated, ctrl, years, 2016, [2017, 2018, 2019])
    # log(1+y) is close to log(y) at these levels: pre-trend ATTs ≈ 0, post ≈ log(1.2)
    assert all(abs(r["att_log_by_year"][y]) < 0.01 for y in range(2010, 2016))
    assert all(abs(r["att_log_by_year"][y] - math.log(1.2)) < 0.01 for y in (2017, 2018, 2019))
    actual = sum(treated["t"][y] for y in (2017, 2018, 2019))
    assert abs(r["effect_units"] - actual * (1 - 1 / 1.2)) / actual < 0.02


def test_synth_counterfactual_matches_a_donor_twin():
    pre, post = list(range(2000, 2010)), [2010, 2011]
    twin = {y: 10.0 + (y - 2000) for y in pre + post}
    other = {y: 30.0 - (y - 2000) for y in pre + post}
    treated = {y: 2 * v for y, v in twin.items()} | {2010: 2 * twin[2010] + 8, 2011: 2 * twin[2011] + 8}
    r = E.synth(treated, {"twin": twin, "other": other}, pre, post)
    assert r["weights"].get("twin", 0) > 0.95
    assert abs(r["effect_units"] - 16) < 1.0


def test_simplex_fit_reports_convergence():
    d1 = [1.0, 2.0, 3.0, 2.0, 1.0, 2.0]
    d2 = [2.0, 1.0, 1.0, 3.0, 2.0, 1.0]
    d3 = [5.0, 5.0, 0.0, 1.0, 4.0, 2.0]
    y = [0.7 * a + 0.3 * b for a, b in zip(d1, d2)]
    r = E.simplex_fit(y, [d1, d2, d3])
    assert r["converged"] and r["duality_gap"] <= E.FW_TOL and r["iterations"] < E.ITER
    assert abs(r["weights"][0] - 0.7) < 1e-3 and abs(r["weights"][1] - 0.3) < 1e-3
    capped = E.simplex_fit(y, [d1, d2, d3], iters=1)
    assert not capped["converged"]


def test_failed_placebos_are_dropped_not_scored_zero():
    donors = {"a": {1: 1.0}, "b": {1: 2.0}, "c": {1: 3.0}}
    fn = lambda t, rest, k: None if k == "b" else t[1]
    assert E.placebo_space(fn, donors) == [1.0, 3.0]


def test_count_ratio_recovers_a_known_rate_ratio():
    years = list(range(2010, 2020))
    ctrl = {f"c{i}": {y: 100.0 * (1.03 ** (y - 2010)) * (1 + 0.2 * i) for y in years} for i in range(4)}
    tr = {y: 20.0 * (1.03 ** (y - 2010)) * (1.5 if y >= 2017 else 1.0) for y in years}
    r = E.count_ratio(tr, ctrl, [2014, 2015, 2016], [2017, 2018, 2019], list(range(2010, 2017)))
    assert abs(r["rate_ratio"] - 1.5) < 0.02
    assert all(abs(v - 1) < 0.02 for v in r["pre_period_actual_over_counterfactual"].values())


def _panel(seed: int, treated_pattern, effect: float, n_donors: int = 40):
    """Donors share a common factor with 3% idiosyncratic noise; the treated unit follows `treated_pattern` before 2016
    and is multiplied by (1 + effect) from 2016 on."""
    import random
    rng = random.Random(seed)
    years = list(range(2000, 2020))
    f = {y: 1 + 0.4 * math.sin((y - 2000) / 3) + 0.02 * (y - 2000) for y in years}
    donors = {f"d{j:02d}": {y: 100 * (1 + 0.5 * j / n_donors) * f[y] * (1 + rng.gauss(0, 0.03)) for y in years} for j in range(n_donors)}
    tr = {y: 100 * treated_pattern(y, f[y]) * (1 + rng.gauss(0, 0.03)) * ((1 + effect) if y >= 2016 else 1.0) for y in years}
    return years, donors, tr


def _gate_for(years, donors, tr):
    pre, post = list(range(2000, 2016)), [2016, 2017, 2018, 2019]
    variants = {name: E.run_variant(sc_treated=tr, sc_donors=donors, sc_pre=list(range(2000, b[-1] + 1)), sc_post=post,
                                    did_treated={"t": tr}, did_controls=donors, did_groups={k: [k] for k in donors},
                                    did_years=years, did_pre=pre, base=b, scored=post, did_stat="mean_post_att")
                for name, b in {"main": [2013, 2014, 2015], "early": [2012, 2013, 2014]}.items()}
    return E.gate(variants), variants


def test_gate_passes_a_clean_case():
    years, donors, tr = _panel(1, lambda y, fy: fy, effect=0.5)
    g, v = _gate_for(years, donors, tr)
    assert g["label"] == E.EFFECT, g["failed_conditions"]
    assert v["main"]["synthetic_control"]["convergence"]["converged"]
    assert v["main"]["synthetic_control"]["effect_scored_units"] > 0 and v["main"]["did"]["effect_scored_units"] > 0


def test_gate_labels_a_poor_fit_case_inconclusive():
    # the treated unit's own pre-period swings (±35%) follow no donor: the synthetic control cannot fit it
    years, donors, tr = _panel(2, lambda y, fy: fy * (1 + 0.35 * (-1) ** y), effect=0.5)
    g, v = _gate_for(years, donors, tr)
    assert g["label"] == E.INCONCLUSIVE
    assert "a_synthetic_prefit" in g["failed_conditions"]["main"]
    assert v["main"]["conditions"]["a_synthetic_prefit"]["value"] > E.GATE["sc_rmspe_pre_max"]
    assert g["label"] == "inconclusive — no attribution"


def test_gate_fails_b_on_a_pre_trend_alone():
    # the treated unit grows 4% a year faster than the donors before the reform: the DiD pre-trend check fails
    years, donors, tr = _panel(4, lambda y, fy: fy * (1.04 ** (y - 2000)), effect=0.15)
    g, v = _gate_for(years, donors, tr)
    assert g["label"] == E.INCONCLUSIVE
    assert "b_did_pretrend" in g["failed_conditions"]["main"]


def test_gate_fails_c_with_too_few_eligible_placebos():
    years, donors, tr = _panel(1, lambda y, fy: fy, effect=0.5, n_donors=6)
    g, v = _gate_for(years, donors, tr)
    assert g["label"] == E.INCONCLUSIVE
    assert v["main"]["conditions"]["c_placebo_rank"]["synthetic_eligible"] < E.GATE["placebo_min_eligible"]
    assert "c_placebo_rank" in g["failed_conditions"]["main"]


def test_count_ratio_zero_post_counts_rank_as_extreme_not_dropped():
    years = list(range(2010, 2020))
    zero_post = {y: (10.0 if y < 2017 else 0.0) for y in years}
    ctrl = {"c": {y: 50.0 for y in years}}
    assert E.count_ratio(zero_post, ctrl, [2014, 2015, 2016], [2017, 2018, 2019], [2010])["log_rate_ratio"] == float("-inf")
    assert E.pctile([float("-inf")], 0.5) == 1.0
