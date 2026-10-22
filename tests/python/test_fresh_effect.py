"""Fresh-case effect estimator (pipeline/fresh_effect.py) and the synthetic-control guard (D-274): synthetic series only
(invented keys and numbers; no real place, no network, no outcome)."""

import math
import random

import pytest

from pipeline import effect_estimation as E
from pipeline import fresh_effect as F


def _panel(seed: int, n_donors: int = 40, effect: float = 0.5, years=range(2000, 2020), reform: int = 2016, twin: bool = False):
    """Donors share a common factor with 3% noise; the treated unit follows it (or, twin=True, equals donor d00 exactly
    before the reform) and is multiplied by (1 + effect) from the reform year on."""
    rng = random.Random(seed)
    years = list(years)
    f = {y: 1 + 0.4 * math.sin((y - 2000) / 3) + 0.02 * (y - 2000) for y in years}
    donors = {f"d{j:02d}": {y: 100 * (1 + 0.5 * j / n_donors) * f[y] * (1 + rng.gauss(0, 0.03)) for y in years} for j in range(n_donors)}
    base = donors["d00"] if twin else {y: 100 * f[y] * (1 + rng.gauss(0, 0.03)) for y in years}
    tr = {y: base[y] * ((1 + effect) if y >= reform else 1.0) for y in years}
    return donors, tr


def test_donor_cap_is_below_the_fit_years():
    assert [E.sc_donor_cap(n) for n in (6, 10, 16, 17, 20, 40)] == [3, 5, 8, 8, 10, 10]
    assert all(E.sc_donor_cap(n) < n for n in range(2, 60))


def test_nearest_path_donors_are_chosen_on_fit_years_only_ties_by_key():
    fit = list(range(2000, 2010))
    t = {y: 10.0 + y % 3 for y in fit} | {2010: 1e9}
    same = {y: 2 * v for y, v in t.items() if y in fit}
    pool = {"b": same | {2010: 0.0}, "a": dict(same) | {2010: 5.0}, "c": {y: 10.0 for y in fit} | {2010: 1.0}}
    assert list(E.nearest_path_donors(t, pool, fit, 2)) == ["a", "b"]  # equal paths: key order; 2010 is never read


def test_guard_makes_a_zero_pre_fit_fail_condition_a():
    """Unguarded, 40 donors over 13 fit years interpolate the treated path (pre-RMSPE near zero passes (a)); guarded,
    the blend has at most 6 donors, and an exact twin is flagged degenerate, so (a) fails and the ratio stays finite."""
    donors, tr = _panel(3, twin=True)
    pre, post = list(range(2000, 2013)), [2016, 2017, 2018, 2019]
    raw = E.synth_core(tr, donors, pre, post)
    assert raw["rmspe_pre"] < 1e-3
    kw = dict(sc_treated=tr, sc_donors=donors, sc_pre=pre, sc_post=post, did_treated={"t": tr}, did_controls=donors,
              did_groups={k: [k] for k in donors}, did_years=list(range(2000, 2020)), did_pre=list(range(2000, 2016)),
              base=[2013, 2014, 2015], scored=post, did_stat="mean_post_att")
    unguarded = E.run_variant(**kw)
    assert unguarded["conditions"]["a_synthetic_prefit"]["pass"]  # the review's finding: an exact fit passes (a)
    guarded = E.run_variant(**kw, sc_guard=E.SC_GUARD)
    a = guarded["conditions"]["a_synthetic_prefit"]
    assert not a["pass"] and any("interpolating" in r for r in a["degenerate_design"])
    d = guarded["synthetic_control"]["design"]
    assert d["degenerate"] and d["donors"] == E.sc_donor_cap(len(pre)) < len(pre)
    assert guarded["synthetic_control"]["post_pre_ratio"] is not None and math.isfinite(guarded["synthetic_control"]["post_pre_ratio"])
    assert guarded["synthetic_control"]["placebo_space"]["prefit_cut_rmspe"] >= E.SC_GUARD["placebo_cut_floor"]


def test_guard_flags_a_short_fit_window():
    donors, tr = _panel(5)
    kw = dict(sc_treated=tr, sc_donors=donors, sc_pre=list(range(2008, 2016)), sc_post=[2016], did_treated={"t": tr}, did_controls=donors,
              did_groups={k: [k] for k in donors}, did_years=list(range(2000, 2020)), did_pre=list(range(2000, 2016)),
              base=[2013, 2014, 2015], scored=[2016], did_stat="mean_post_att", sc_guard=E.SC_GUARD)
    a = E.run_variant(**kw)["conditions"]["a_synthetic_prefit"]
    assert not a["pass"] and any("fit window 8 years" in r for r in a["degenerate_design"])


def test_estimate_from_series_passes_a_clean_case_and_fails_a_twin():
    donors, tr = _panel(1)
    pre, scored = list(range(2000, 2016)), [2016, 2017, 2018, 2019]
    r = F.estimate_from_series(tr, donors, pre, scored, 2016)
    assert r["result_label"] == E.EFFECT, r["gate"]["failed_conditions"]
    for v in r["variants"].values():
        d = v["synthetic_control"]["design"]
        assert not d["degenerate"] and d["donors"] < d["fit_years"]
        assert v["synthetic_control"]["rmspe_pre_index"] >= E.SC_GUARD["rmspe_floor"]
    assert r["variants"]["anticipation_free"]["synthetic_control"]["fit_years"] == [2000, 2014]
    assert r["synthetic_placebo_time"]["fake_reform"] == 2012 and r["synthetic_placebo_time"]["use"].startswith("reported only")
    donors, tr = _panel(1, twin=True)
    r = F.estimate_from_series(tr, donors, pre, scored, 2016)
    assert r["result_label"] == E.INCONCLUSIVE
    assert "a_synthetic_prefit" in r["gate"]["failed_conditions"]["main"]


def test_pool_uses_pre_period_rows_only_with_its_rules():
    pre = list(range(2000, 2005))
    t = {y: 20.0 for y in pre}
    cands = {"k1": {y: 21.0 for y in pre}, "k2": {y: 40.0 for y in pre}, "k3": {y: 4.0 for y in pre},  # k3 under the floor
             "k4": {y: 20.0 for y in pre[1:]},  # incomplete
             "k5": {y: 19.0 for y in pre}, "k6": {y: 20.0 for y in pre}}
    rows = F.pool(t, cands, pre, drop={"k6"}, cap=2)
    assert [r["key"] for r in rows] == ["k1", "k5"]
    assert all(set(r) == {"key", "pre_mean", "log_distance"} for r in rows)


def test_exclusions_refuse_a_draft_or_an_unchecked_entry_and_apply_the_window():
    pre, scored = list(range(2000, 2018)), [2019, 2020]
    with pytest.raises(SystemExit, match="status"):
        F.excluded_reforms({"status": "draft", "reforms": []}, pre, scored)
    with pytest.raises(SystemExit, match="not checked"):
        F.excluded_reforms({"reforms": [{"id": "x", "in_force_from": 2016, "verified": False, "citation": ""}]}, pre, scored)
    rs = [{"id": "early", "in_force_from": 2005, "in_force_to": 2010, "verified": True, "citation": "c"},
          {"id": "recent", "in_force_from": 2016, "in_force_to": 2016, "verified": True, "citation": "c"},
          {"id": "scored", "in_force_from": 2020, "in_force_to": None, "verified": True, "citation": "c"}]
    assert [r["id"] for r in F.excluded_reforms({"reforms": rs}, pre, scored)] == ["recent", "scored"]


def test_the_committed_exclusion_list_is_a_draft_until_checked():
    import json
    doc = json.loads(F.EXCLUSIONS.read_text())
    assert "status" in doc  # a draft: the donor build refuses it, whatever its entries say
    # an entry is marked verified only with a citation and an archived official source (D-274 follow-up)
    assert all(r["citation"] and r.get("sources") and all(s["sha256"] for s in r["sources"]) for r in doc["reforms"] if r["verified"] is True)
    with pytest.raises(SystemExit):
        F.excluded_reforms(doc, list(range(2000, 2018)), [2019])


def test_region_series_refuses_outcome_years_before_any_download():
    case = {"id": "synthetic_case", "reform_date": "2018-06-01", "place": {"structure": "2-4"}}
    with pytest.raises(SystemExit, match="outcome years"):
        F.region_series(case, ("Midwest", "mw"), [2016, 2017, 2018])


def test_variants_and_window():
    case = {"reform_date": "2021-08-05", "outcome": {"years": [2022, 2025]}}
    ry, pre, scored = F.reform_window(case)
    assert (ry, pre[0], pre[-1], scored) == (2021, 2000, 2020, [2022, 2023, 2024, 2025])
    v = F.variants(ry, pre)
    assert v["main"]["base"] == [2018, 2019, 2020] and v["anticipation_free"]["base"] == [2017, 2018, 2019]
    assert v["main"]["sc_fit"][-1] == 2020 and v["anticipation_free"]["sc_fit"][-1] == 2019


def test_treated_series_refuses_a_missing_year_and_the_record_is_tied_to_the_case():
    series = {"k1": {2000: 3.0, 2001: 4.0}, "k2": {2001: 1.0}}
    assert F.treated_series(series, ["k1", "k2"], [2000, 2001], "c") == {2000: 3.0, 2001: 5.0}
    with pytest.raises(SystemExit, match="no BPS row in \\[2002\\]"):
        F.treated_series(series, ["k1"], [2000, 2001, 2002], "c")
    case = {"id": "c", "reform_date": "2018-12-18", "outcome": {"years": [2019, 2023]}, "place": {"geoid": "9900100"}}
    rec = {"case_id": "c", "spec_sha256": F.sha256_file(F.SPEC), "exclusions_sha256": F.sha256_file(F.EXCLUSIONS), "reform_year": 2018,
           "pre_period": [2000, 2017], "scored_years": [2019, 2023], "treated": {"geoid": "9900100"}, "pool": [{"key": "x"}]}
    F.check_donor_record(rec, case)
    with pytest.raises(SystemExit, match="does not match the case file"):
        F.check_donor_record(rec, {**case, "reform_date": "2019-03-01"})
    with pytest.raises(SystemExit, match="exclusion"):
        F.check_donor_record({**rec, "exclusions_sha256": "0" * 64}, case)
