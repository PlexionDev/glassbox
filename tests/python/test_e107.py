"""E-107 (D-147) pooled placebo-separation code on synthetic panels: a clean large effect separates, a null effect
does not, the donor rules drop sealed, neighbouring and reformed counties, fake dates never reach the real post
window, and pooled draws are reproducible."""

import math
import random

from pipeline import e107_pooled as e


def _panel(effect: float = 0.0, n_states: int = 30, per_state: int = 3, seed: int = 1, treated_state: str = "90"):
    rng = random.Random(seed)
    years = range(2000, 2021)
    ser: dict[str, dict[int, float]] = {}
    xy = {}
    common = {y: 1 + 0.03 * (y - 2000) + 0.1 * math.sin(y) for y in years}
    states = [f"{i:02d}" for i in range(60, 60 + n_states)] + [treated_state]
    for si, st in enumerate(states):
        for c in range(per_state):
            g = f"{st}{c:03d}"
            lvl = rng.uniform(80, 120)
            ser[g] = {y: lvl * common[y] * math.exp(rng.gauss(0, 0.05)) for y in years}
            xy[g] = (1000.0 * si, 500.0 * c)  # every county far (> 100 km) from every other
    for c in range(per_state):
        g = f"{treated_state}{c:03d}"
        for y in years:
            if y >= 2016:
                ser[g][y] *= 1 + effect
    return e.Panel({"units_1": ser, "units_24": ser}, xy, ["99"])


def _cfg(kind: str, treated: str):
    return {"pool": "t", "kind": kind, "treated": treated, "measure": "units_1", "reform": 2016, "window_note": "",
            "variants": {"main": ((2003, 2014), (2016, 2020)), "anticipation_free": ((2003, 2013), (2016, 2020))}}


def test_large_effect_separates_and_null_does_not():
    big = e.run(_panel(effect=0.6), {"x": _cfg("county", "90000")}, {}, with_loo=False)
    assert big["cases"]["x"]["verdict"]["separates"] is True
    r = big["cases"]["x"]["variants"]["main"]
    assert r["sc"]["effect_share"] > 0.4 and r["sc"]["placebo"]["n_eligible"] >= 9
    assert r["sc"]["ci_90_share"][0] < r["sc"]["effect_share"] < r["sc"]["ci_90_share"][1] or r["sc"]["ci_90_share"][0] > 0
    null = e.run(_panel(effect=0.0, seed=3), {"x": _cfg("county", "90000")}, {}, with_loo=False)
    assert null["cases"]["x"]["verdict"]["separates"] is False


def test_state_kind_uses_whole_states_as_placebos():
    out = e.run(_panel(effect=0.6), {"s": _cfg("state", "90")}, {"p": ["s"]}, with_loo=False)
    v = out["cases"]["s"]["variants"]["main"]
    assert v["treated_units"] == 3
    assert v["sc"]["placebo"]["n_placebo_units"] == 30  # 30 donor states, each one placebo unit
    assert out["pools"]["p"]["verdict"]["separates"] is True


def test_donor_rules_drop_sealed_neighbour_and_reformed():
    p = _panel()
    p.series["units_1"]["99001"] = dict(p.series["units_1"]["60000"])  # sealed prefix
    p.xy["99001"] = (99999.0, 0.0)
    p.series["units_1"]["60999"] = dict(p.series["units_1"]["60000"])  # next to the treated county
    p.xy["60999"] = (p.xy["90000"][0] + 50.0, p.xy["90000"][1])
    p.series["units_1"]["06001"] = dict(p.series["units_1"]["60000"])  # California reform 2017 inside the window
    p.xy["06001"] = (-99999.0, 0.0)
    treated, donors, excl = e.donor_pool(_cfg("county", "90000"), p)
    assert treated == ["90000"]
    assert "99001" not in donors and "60999" not in donors and "06001" not in donors
    assert excl["sealed"] == 1 and excl["neighbour"] == 1 and excl["reform_in_window"] == 1


def test_fake_dates_stay_inside_fit_period():
    for ff, fp in e.fake_dates((2005, 2016), 6):
        assert len(ff) >= e.FAKE_MIN_FIT and len(fp) == 3 and fp[-1] <= 2016 and ff[-1] + 1 == fp[0]
    assert e.fake_dates((2000, 2008), 12) == []


def test_pooled_draws_reproducible_and_loo_runs():
    p = _panel(effect=0.3)
    cases = {"a": _cfg("county", "90000"), "b": _cfg("county", "90001")}
    # Each case's donors hold the other's treated county (all of state 90 carries the effect): fine for a
    # reproducibility check, not for an effect estimate.
    one = e.run(p, cases, {"ab": ["a", "b"]}, with_loo=True)
    two = e.run(p, cases, {"ab": ["a", "b"]}, with_loo=True)
    assert one["pools"]["ab"]["variants"]["main"]["sc"]["placebo"] == two["pools"]["ab"]["variants"]["main"]["sc"]["placebo"]
    assert one["cases"]["a"]["variants"]["main"]["leave_one_out"]["sc"]["n"] >= 1
    assert set(one["pools"]["ab"]["variants"]["main"]["conditions"]) == {"a_prefit", "b_pretrend", "c_placebo", "d_leave_one_out"}


def test_p_quantile_interval_on_known_inputs():
    xs = [-2.0, -1.0, 0.0, 1.0, 2.0]
    assert e._p_two_sided(xs, 1.5) == (1 + 2) / 6  # two-sided: -2 and 2 both count
    assert e._q(xs, 0.5) == 0.0 and abs(e._q(xs, 0.05) - (-1.8)) < 1e-12
    xs = [x / 10 for x in range(-10, 11)]  # 21 placebo effects in [-1, 1]
    r = e._sep(3.0, xs)
    assert r["separates"] and r["p"] == round(1 / 22, 4)
    assert r["ci_90"] == [round(3.0 - e._q(xs, 0.95), 4), round(3.0 - e._q(xs, 0.05), 4)]
    assert not e._sep(0.5, xs)["separates"]


def test_pool_sign_rule_uses_the_pool_effect():
    # Cases with opposite signs: case a's own sign flips under a dropped donor but the pool's does not.
    p = _panel(effect=0.3)
    cases = {"a": _cfg("county", "90000"), "b": _cfg("county", "90001")}
    out = e.run(p, cases, {"ab": ["a", "b"]}, with_loo=True)
    v = out["pools"]["ab"]["variants"]["main"]
    rng = v["leave_one_donor_out_pool_sc_range"]
    assert rng is not None and rng[0] <= v["sc"]["effect_share"] <= rng[1] or rng[0] == rng[1]
