"""Protocol v2 (D-260): scoring helpers recover known answers; the adequacy check and the registration check enforce
validation/protocol_v2.json; and every registration made from now on in this repository passes (the scan)."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import shutil
import subprocess
import sys

import pytest

from pipeline import experiments
from pipeline import protocol_v2 as P

PROTO = P.load_protocol()


def q(p10, p25, p50, p75, p90):
    return {0.1: p10, 0.25: p25, 0.5: p50, 0.75: p75, 0.9: p90}


# --------------------------------------------------------------------------- the protocol file


def test_protocol_file_declares_the_approved_thresholds():
    assert PROTO["version"] == "2.4" and PROTO["decision"] == "D-260" and PROTO["amended_by"].startswith("D-294")
    assert "D-303" in PROTO["amended_by"] and "D-389" in PROTO["amended_by"] and PROTO["cross_section"]["decision"].startswith("D-389")
    assert "D-297" in PROTO["amended_by"] and PROTO["eligible_lot_test"]["decision"].startswith("D-297")
    assert PROTO["calibration"]["target_80"] == [0.75, 0.85]
    assert PROTO["response_gate"]["min_gain"] == 0.05
    assert PROTO["dependence"]["block_years"] >= 5
    assert PROTO["results"] == ["PASS", "FAIL", "INSUFFICIENT EVIDENCE"]
    m = PROTO["minimum_counts"]
    assert m["time_series"]["independent_periods"] == 4 and m["reform_episodes"]["held_out_episodes"] == 8
    assert m["calibration_group"] == {"rows": 100, "clusters": 10, "independent_periods": 3}
    assert m["scoreboard_b"] == {"episodes": 6, "states": 4}
    assert set(PROTO["labels"]) >= {"historical_forecast", "conditional_hindcast", "sensitivity_test"}


def test_sealing_lists_match_the_repository_rules():
    noi = json.loads((P.ROOT / "validation/no_inspection.json").read_text())
    # D-284 lifted the no-inspection rule and version 2.1 (D-294) empties the protocol's masked list to match; the
    # sealed cases, the Raleigh and Grand Rapids case counties, the seal guard and the locked set stay sealed
    assert PROTO["sealing"]["masked_state_fips"] == [] and not noi["states"]
    fresh = json.loads((P.ROOT / "validation/retrocasts/fresh_cases.json").read_text())
    ids = {c["id"] for c in fresh["cases"]} | {r["id"] for r in fresh["reserve"]}
    assert ids <= set(PROTO["sealing"]["sealed_cases"])
    assert {"validation/locked_test_set.json", "validation/sealed_county_years.json"} <= set(PROTO["sealing"]["files"])
    counties = {c["geoid"]: c["case"] for c in PROTO["sealing"]["sealed_counties"]}
    assert counties == {"37183": "raleigh_missing_middle_2021", "37063": "raleigh_missing_middle_2021",
                        "26081": "grand_rapids_housing_now_2018"}
    guard = {r["prefix"]: r["case_id"] for r in json.loads((P.ROOT / "validation/sealed_county_years.json").read_text())["counties"]}
    assert all(guard.get(g) == c for g, c in counties.items())  # the same cases the seal guard lists
    for e in PROTO["reform_episode_catalog"]["episodes"]:
        if e["id"] in PROTO["sealing"]["sealed_cases"]:
            assert e["status"] == "sealed", e["id"]
    audited = {e["id"]: e["status"] for e in PROTO["reform_episode_catalog"]["episodes"]
               if e["id"] in ("wa_seattle_adu_2019", "wa_hb1110_2023", "charlotte_udo_2023")}
    assert audited == {"wa_seattle_adu_2019": "seen", "wa_hb1110_2023": "seen", "charlotte_udo_2023": "seen"}
    # D-303: the back-test rule applied to the seven remaining candidates labels all seven seen; none is left
    cat = {e["id"]: e for e in PROTO["reform_episode_catalog"]["episodes"]}
    for i in SEVEN:
        assert cat[i]["status"] == "seen" and cat[i]["note"].startswith("audit D-303"), i
    assert not [e for e in cat.values() if e["status"] in ("candidate", "candidate_qualified")]
    eho = PROTO["reform_episode_catalog"]["eligible_held_out"]
    assert (eho["count"], eho["states"], eho["decision"]) == (0, 0, "D-303")


SEVEN = ["hi_adu_2015", "buffalo_green_code_2017", "vt_act179_2020", "ut_hb82_2021", "bloomington_plexes_2021",
         "or_sb1051_2018", "ct_pa21_29_2021"]


def test_the_seven_are_covered_by_a_fitted_backtest_window():
    """D-303: each relabelled episode's area has county rows in the baseline back-test at an origin whose five-year
    window contains a post-reform year. Reads origins and geography codes only, never a value."""
    bt = json.loads((P.ROOT / "validation/baseline_backtest.json").read_text())
    have = {(r["o"], str(r["g"]), str(r["s"])) for r in bt["rows"]}
    area = {"hi_adu_2015": lambda g, s: s == "15", "buffalo_green_code_2017": lambda g, s: g == "36029",
            "vt_act179_2020": lambda g, s: s == "50", "ut_hb82_2021": lambda g, s: s == "49",
            "bloomington_plexes_2021": lambda g, s: g == "18105",
            "or_sb1051_2018": lambda g, s: s == "41" and g != "41051", "ct_pa21_29_2021": lambda g, s: s == "09"}
    cat = {e["id"]: e for e in PROTO["reform_episode_catalog"]["episodes"]}
    for i in SEVEN:
        ry = cat[i]["reform_year"]
        hits = [o for o in bt["settings"]["origins"] if set(range(o + 1, o + 6)) & set(range(ry + 1, 2026))
                and any(oo == o and area[i](g, s) for oo, g, s in have)]
        assert hits and {2018, 2019} <= set(hits), i


def test_registrations_are_checked_against_the_protocol_version_they_cite():
    """D-294: version 2.0 is archived byte for byte; a registration citing it is checked against it, and a
    registration citing an unknown version or hash fails."""
    arch = P.ROOT / "validation/protocol_archive/protocol_v2_2.0_b63de86a.json"
    old_sha = "b63de86aa3594cfa8d63d571b9ca08dd8bb0fd1f450100908da6bc61399fcc05"
    import hashlib
    assert hashlib.sha256(arch.read_bytes()).hexdigest() == old_sha
    old = json.loads(arch.read_text())
    assert old["version"] == "2.0" and old["sealing"]["masked_state_fips"] == ["53", "37", "26", "30"]
    e181 = json.loads((P.ROOT / "validation/registrations/e181_registration.json").read_text())
    assert e181["protocol_version"] == "2.0" and P.check_registration(e181) == []
    assert any("archived" in e for e in P.check_registration(e181 | {"protocol_sha256": "0" * 64}))
    assert any("archived" in e for e in P.check_registration(e181 | {"protocol_version": "1.9"}))


def test_pre_v2_registrations_are_exactly_the_files_registered_before_d243():
    listed = set(PROTO["pre_v2_registrations"])
    assert all((P.ROOT / f).exists() for f in listed)
    found = {f.relative_to(P.ROOT).as_posix() for f in (P.ROOT / "validation").rglob("*.json")
             if ("prereg" in f.name or "registration" in f.name) and not f.name.endswith("_timestamp.json")  # timestamp records are not registrations (the scan skips them too)
             and not f.relative_to(P.ROOT).as_posix().startswith("validation/episode_search/")}  # episode-search registrations register a search, not an experiment (D-300)
    assert found - listed == set(P.registration_files())
    assert "validation/episode_search/search_registration.json" not in P.registration_files()


# --------------------------------------------------------------------------- scoring


def test_wis_decomposition_known_values():
    s = P.wis(0.0, q(0, 0, 0, 0, 0))
    assert s == {"width": 0.0, "under": 0.0, "over": 0.0, "wis": 0.0}
    # Actual at the median, inside both ranges: width only.
    f = math.log1p
    r = P.wis(9.0, q(4, 6, 9, 12, 19))
    width = (0.25 * (f(12) - f(6)) + 0.1 * (f(19) - f(4))) / 2.5
    assert r["under"] == r["over"] == 0 and abs(r["wis"] - width) < 1e-12
    # Actual above every quantile: forecast too low, all penalty is `under`.
    hi = P.wis(99.0, q(4, 6, 9, 12, 19))
    assert hi["over"] == 0 and hi["under"] > 0
    assert abs(hi["wis"] - (hi["width"] + hi["under"] + hi["over"])) < 1e-12
    expect_under = ((f(99) - f(12)) + (f(99) - f(19)) + 0.5 * (f(99) - f(9))) / 2.5
    assert abs(hi["under"] - expect_under) < 1e-12
    lo = P.wis(0.0, q(4, 6, 9, 12, 19))
    assert lo["under"] == 0 and lo["over"] > 0


def test_wis_equals_the_interval_score_form():
    # WIS = (0.5 |y - m| + sum alpha/2 IS_alpha) / (K + 0.5), IS from the eval contract formula.
    y, qq = 30.0, q(2, 5, 8, 14, 20)
    f = math.log1p

    def is_(a, l, u):
        return (f(u) - f(l)) + (2 / a) * max(0, f(l) - f(y)) + (2 / a) * max(0, f(y) - f(u))

    ref = (0.5 * abs(f(y) - f(8)) + 0.25 * is_(0.5, 5, 14) + 0.1 * is_(0.2, 2, 20)) / 2.5
    assert abs(P.wis(y, qq)["wis"] - ref) < 1e-12
    assert abs(P.interval_score_80_log(y, 2, 20) - is_(0.2, 2, 20)) < 1e-12


def test_score_rows_shares_and_zeros():
    rows = [{"y": 0, "q": q(0, 0, 0, 1, 2)}, {"y": 0, "q": q(1, 1, 2, 3, 4)}, {"y": 50, "q": q(1, 2, 3, 4, 5)},
            {"y": 3, "q": q(1, 2, 3, 4, 5)}]
    s = P.score_rows(rows)
    assert s["n"] == 4 and s["share_below_p10"] == 0.25 and s["share_above_p90"] == 0.25 and s["coverage_80"] == 0.5
    assert s["zeros"] == {"n": 2, "share": 0.5, "coverage_80": 0.5, "share_median_zero": 0.25}
    assert abs(s["wis"] - (s["wis_width"] + s["wis_under"] + s["wis_over"])) < 1e-12


def test_quantiles_follow_the_contract_interpolation():
    qs = P.quantiles_from_draws([float(i) for i in range(11)])
    assert qs[0.1] == 1.0 and qs[0.5] == 5.0 and qs[0.25] == 2.5


def test_scoreboard_b_measurement_model():
    draws = [0.0] * 4000
    # No bias, no error: the estimate is scored against the model's own effect.
    s = P.score_b_episode([1.0] * 100, 1.0, 0.0, 0.0, 1.0, seed=1)
    assert s["wis"] == 0 and s["inside_80"]
    # Sampling error widens the distribution: an estimate one se away is inside the 80% range.
    s = P.score_b_episode(draws, 1.0, 1.0, 0.0, 0.0, seed=2)
    assert s["inside_80"]
    # Bias bound M x delta: with M = 2 and delta = 1 the draws reach about +-2 even with no sampling error.
    d = P.effect_estimate_draws(draws, 0.0, 1.0, 2.0, seed=3)
    assert 1.9 < max(d) <= 2.0 and -2.0 <= min(d) < -1.9


# --------------------------------------------------------------------------- dependence


def test_independent_periods_of_the_contract_test_sets():
    assert P.independent_periods(list(range(2005, 2021)), 5, 5) == 4  # cycle_bias
    assert P.independent_periods([2010, 2011, 2012, 2013, 2014, 2016, 2018, 2019], 5, 5) == 2  # backtest_loo
    assert P.independent_periods([2012] + list(range(2014, 2022)), 3, 5) == 2  # T3 / T3b


def test_block_bootstrap_rules():
    rows = [{"origin": o, "v": float(o % 3)} for o in range(2005, 2021) for _ in range(3)]
    stat = lambda rs: sum(r["v"] for r in rs) / len(rs)
    with pytest.raises(ValueError):
        P.block_bootstrap(rows, stat, 4, 10, 1)
    a = P.block_bootstrap(rows, stat, 5, 50, 7)
    assert a == P.block_bootstrap(rows, stat, 5, 50, 7) and len(a) == 50


def test_lomeo_drops_overlapping_windows():
    macro = PROTO["dependence"]["macro_episodes"]
    rows = [{"origin": o} for o in (2005, 2006, 2019, 2020)]
    # Windows 2006-2010, 2007-2011, 2020-2024, 2021-2025: the 2010s expansion is untouched.
    assert P.lomeo(rows, len, 5, macro) == {"M2006": 2, "M2020": 2, "M2022": 2}


# --------------------------------------------------------------------------- verdicts


def paired(delta, n_o=16, per=20, seed=0):
    import random

    rng = random.Random(seed)
    rows = []
    for o in range(2005, 2005 + n_o):
        for i in range(per):
            b = 1 + rng.random()
            rows.append({"origin": o, "state": f"s{i % 12}", "bench": b, "cand": b * (1 + delta) + rng.gauss(0, 0.01)})
    return rows


def test_noninferiority_pass_fail_insufficient_and_d211_beside():
    ok = P.noninferiority(paired(0.0), 0.01, horizon=5, adequate=True, seed=1)
    assert ok["result"] == P.PASS and ok["upper_bound"] < 0.01 and "d211" in ok
    bad = P.noninferiority(paired(0.05), 0.01, horizon=5, adequate=True, seed=1)
    assert bad["result"] == P.FAIL and bad["d211"]["result"] == "fail"
    thin = P.noninferiority(paired(0.0), 0.01, horizon=5, adequate=False, seed=1)
    assert thin["result"] == P.INSUFFICIENT


def episodes(gain, n=8):
    return [{"id": f"e{i}", "reform_year": 2014 + i, "post_years": [2015 + i, 2016 + i, 2017 + i],
             "bench": 2.0 + 0.1 * i, "cand": (2.0 + 0.1 * i) * (1 - gain)} for i in range(n)]


def test_gain_gate():
    g = P.gain_gate(episodes(0.10), adequate=True, seed=1)
    assert g["primary_gain"]["result"] == P.PASS and g["gain_above_zero"]["result"] == P.PASS
    small = P.gain_gate(episodes(0.03), adequate=True, seed=1)
    assert small["primary_gain"]["result"] == P.FAIL and small["gain_above_zero"]["result"] == P.PASS
    worse = P.gain_gate(episodes(-0.02), adequate=True, seed=1)
    assert worse["gain_above_zero"]["result"] == P.FAIL
    assert P.gain_gate(episodes(0.10), adequate=False, seed=1)["primary_gain"]["result"] == P.INSUFFICIENT


def test_calibration_and_combine():
    sup = {"rows": 300, "clusters": 20, "independent_periods": 4}
    c = P.calibration({"pooled": sup | {"coverage_80": 0.80}, "urban": sup | {"coverage_80": 0.84},
                       "thin": {"rows": 40, "clusters": 3, "independent_periods": 4, "coverage_80": 0.5}})
    assert c["result"] == P.PASS and c["groups"]["thin"]["result"] == P.INSUFFICIENT
    c = P.calibration({"pooled": sup | {"coverage_80": 0.80}, "rural": sup | {"coverage_80": 0.72}})
    assert c["result"] == P.FAIL
    assert P.calibration({"pooled": {"rows": 50, "clusters": 5, "independent_periods": 4, "coverage_80": 0.8}})["result"] == P.INSUFFICIENT
    assert P.combine([P.PASS, P.INSUFFICIENT]) == P.INSUFFICIENT and P.combine([P.INSUFFICIENT, P.FAIL]) == P.FAIL
    assert P.combine([P.PASS, P.PASS]) == P.PASS


# --------------------------------------------------------------------------- adequacy and registration


STATES40 = [f"{i:02d}" for i in range(1, 57) if f"{i:02d}" not in PROTO["sealing"]["masked_state_fips"]][:40]
SEALED_COUNTIES = sorted(c["geoid"] for c in PROTO["sealing"]["sealed_counties"])


def good_reg() -> dict:
    eps = [{"id": f"synthetic_{i}", "states": [f"{90 + i}"], "reform_year": y, "post_years": [y + 1, y + 2, y + 3],
            "status": "candidate"} for i, y in enumerate([2014, 2015, 2016, 2017, 2018, 2019, 2020, 2021])]
    reg = {
        "protocol": P.PROTOCOL_PATH, "protocol_version": PROTO["version"], "protocol_sha256": P.protocol_sha256(),
        "experiment": "E-179", "registered": "2026-10-21", "label": "conditional_hindcast",
        "supplied_paths": ["Treasury 10-year annual means after the origin"], "vintage_label": "revised-history diagnostic",
        "gate": "response_layer", "scoreboards": ["A"], "gating": ["A"], "candidate": "P6", "benchmark": "P5",
        "test_set": {"outcome": "BPS units by type", "origins": list(range(2000, 2021)), "horizon_years": 5,
                     "last_outcome_year": 2025, "rows": 30000, "state_fips": STATES40, "excluded_counties": SEALED_COUNTIES,
                     "groups": {"1": {"rows": 8000, "clusters": 40}, "rural": {"rows": 9000, "clusters": 38}}},
        "holdout": {"unit": "reform_episode", "episodes": eps, "states": [e["states"][0] for e in eps]},
        "margins": {"wis_county": {"value": 0.01, "scale": "relative"}, "wis_state": {"value": 0.03, "scale": "relative"},
                    "bias": {"value": 0.02, "scale": "absolute"}, "cov_county": {"value": 2, "scale": "absolute"},
                    "mix_county": {"value": 0.01, "scale": "relative"}},
        "noninferiority": [{"id": "totals_c", "metric": "wis", "subset": "all_years", "level": "county", "margin": "wis_county"},
                           {"id": "totals_s", "metric": "wis", "subset": "all_years", "level": "state", "margin": "wis_state"},
                           {"id": "bias", "metric": "bias", "subset": "all_years", "level": "county", "margin": "bias"},
                           {"id": "cov", "metric": "coverage", "subset": "all_years", "level": "county", "margin": "cov_county"},
                           {"id": "mix", "metric": "wis", "subset": "building_type", "level": "county", "margin": "mix_county"}],
        "seed": 179, "development": {"episodes": ["ca_adu_2017"], "states": ["42"]}, "place_specific_exceptions": [],
    }
    reg["adequacy"] = P.adequacy(reg)
    return reg


def test_good_registration_passes_and_pass_is_possible():
    reg = good_reg()
    assert reg["adequacy"]["pass_possible"] is True
    assert P.check_registration(reg) == []


@pytest.mark.parametrize("drop", ["protocol", "margins", "holdout", "label", "vintage_label", "development", "adequacy"])
def test_registration_fails_without_required_fields(drop):
    reg = good_reg()
    del reg[drop]
    assert P.check_registration(reg)


def test_registration_check_rules():
    def errs(mut):
        r = good_reg()
        mut(r)
        return P.check_registration(r)

    assert any("protocol" in e for e in errs(lambda r: r.update(protocol="validation/eval_contract.json")))
    assert any("sha256" in e for e in errs(lambda r: r.update(protocol_sha256="0" * 64)))
    assert any("supplied_paths" in e for e in errs(lambda r: r.update(supplied_paths=[])))
    assert any("supplies no realized path" in e for e in errs(lambda r: r.update(label="historical_forecast")))
    assert any("report_only" in e for e in errs(lambda r: r.update(label="sensitivity_test", supplied_paths=[])))
    assert any("margin" in e for e in errs(lambda r: r["margins"].pop("mix_county")))
    assert any("cap" in e for e in errs(lambda r: r["margins"]["mix_county"].update(value=0.04)))
    assert any("scale" in e for e in errs(lambda r: r["margins"]["bias"].update(scale="relative")))
    assert any("level" in e for e in errs(lambda r: r["noninferiority"][3].update(level="retrocast")))
    assert any("sealed counties" in e and "37183" in e for e in errs(lambda r: r["test_set"].pop("excluded_counties")))
    assert any("sealed county" in e for e in errs(lambda r: r["development"].update(counties=["26081"])))
    assert any("seen" in e for e in errs(lambda r: r["holdout"]["episodes"][0].update(id="wa_seattle_adu_2019", reform_year=2019, status="seen")))
    assert any("sealed case" in e for e in errs(lambda r: r["development"]["episodes"].append("montana_sb323_duplexes_2023")))
    assert any("not valid" in e or "post_years" in e for e in errs(lambda r: r["holdout"]["episodes"][1].update(post_years=[2014, 2015, 2016])))

    def sealed_held(r):
        r["holdout"]["episodes"][2].update(id="spokane_boca_2022", states=[53], reform_year=2022, status="sealed")
    assert any("P9" in e for e in errs(sealed_held))
    assert any("reform year" in e for e in errs(lambda r: r["holdout"]["episodes"][0].update(id="hi_adu_2015", reform_year=2016)))
    assert P.check_registration({"label": ["x"], "margins": "m", "place_specific_exceptions": "abc"})
    assert any("sealed case" in e for e in errs(lambda r: r["development"]["episodes"].append("raleigh_missing_middle_2021")))
    assert any("place-specific" in e for e in errs(lambda r: r.update(place_specific_exceptions=[{"category": "local_tweak"}])))
    assert any("building_type" in e for e in errs(lambda r: r.update(noninferiority=r["noninferiority"][:4])))
    assert any("state level" in e for e in errs(lambda r: r["noninferiority"].pop(1)))

    def tuning_held(r):
        r["holdout"]["episodes"][0] |= {"id": "portland_rip_2020", "status": "tuning"}
    assert any("tuning" in e for e in errs(tuning_held))

    def sealed_held(r):
        r["holdout"]["episodes"][0] |= {"id": "grand_rapids_housing_now_2018", "status": "sealed"}
    assert any("P9" in e for e in errs(sealed_held))
    # Changing the structure after the adequacy check was stored is caught.
    assert any("does not match" in e for e in errs(lambda r: r["test_set"].update(origins=[2010, 2011])))


def test_adequacy_says_pass_impossible_for_a_p2_item7_shaped_test():
    """Three in-sample city retrocasts with overlapping windows (P2 item 7, D-251) can never pass."""
    reg = good_reg()
    reg["holdout"]["episodes"] = [
        {"id": c, "states": [s], "reform_year": y, "post_years": [y + 1, y + 2, y + 3], "status": "tuning"}
        for c, s, y in (("mpls_2040_2019", "27", 2019), ("portland_rip_2020", "41", 2020), ("austin_home_2023", "48", 2023))]
    reg["adequacy"] = P.adequacy(reg)
    assert reg["adequacy"]["pass_possible"] is False
    assert any("PASS is impossible" in e for e in P.check_registration(reg))


def test_adequacy_reads_structure_only():
    reg = good_reg()
    with_outcomes = copy.deepcopy(reg) | {"outcomes": {"anything": 1}, "forecasts": [1, 2, 3]}
    assert P.adequacy(with_outcomes) == reg["adequacy"]


def test_adequacy_of_todays_catalog_for_the_response_comparison():
    """The repository's reform catalog under version 2.3 (D-303): no eligible held-out episode, so the reform-episode
    minimum is unmet, 0 of 8; holding out the seven former candidates leaves them all out as seen."""
    reg = good_reg()
    eligible = [e for e in PROTO["reform_episode_catalog"]["episodes"] if e["status"] in ("candidate", "candidate_qualified")]
    assert eligible == [] and PROTO["reform_episode_catalog"]["eligible_held_out"]["count"] == 0
    seven = [e for e in PROTO["reform_episode_catalog"]["episodes"] if e["id"] in SEVEN]
    reg["holdout"]["episodes"] = [e | {"post_years": list(range(e["reform_year"] + 1, 2026))} for e in seven]
    res = P.adequacy(reg)
    ep = next(c for c in res["components"] if c["component"] == "reform_episodes")
    assert ep["counts"]["held_out_episodes"] == {"have": 0, "need": 8} and ep["can_meet_minimums"] is False
    assert res["pass_possible"] is False
    assert sum("status seen cannot be held out" in n for n in ep["notes"]) == 7
    assert any("seen" in e for e in P.check_registration(reg))



# --------------------------------------------------------------------------- the repository scan (automatic check)


def test_every_registration_in_the_repository_passes_protocol_v2():
    assert P.scan() == []


def make_repo(tmp_path):
    (tmp_path / "validation").mkdir()
    shutil.copy(P.ROOT / P.PROTOCOL_PATH, tmp_path / P.PROTOCOL_PATH)
    for f in PROTO["pre_v2_registrations"]:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("{}")
    (tmp_path / "validation/experiments.json").write_text(json.dumps({"experiments": [{"id": "E-178", "role": "validation"}]}))
    return tmp_path


def test_scan_catches_unregistered_v2_experiments_and_bad_files(tmp_path):
    root = make_repo(tmp_path)
    assert P.scan(root) == []
    log = {"experiments": [{"id": "E-178", "role": "validation"}, {"id": "E-179", "role": "validation", "registered": "2026-10-22"}]}
    (root / "validation/experiments.json").write_text(json.dumps(log))
    assert any("E-179" in e and "protocol" in e for e in P.scan(root))
    (root / "validation/experiments.json").write_text(json.dumps({"experiments": []}))
    (root / "validation/retrocasts/new_case").mkdir(parents=True)
    (root / "validation/retrocasts/new_case/prereg.json").write_text(json.dumps({"experiment": "E-180"}))
    assert any("new_case/prereg.json" in e for e in P.scan(root))
    (root / "validation/retrocasts/new_case/prereg_timestamp.json").write_text("{}")
    assert not any("prereg_timestamp" in e for e in P.scan(root))


def test_experiments_prereg_refuses_without_a_registration(tmp_path, monkeypatch):
    monkeypatch.setattr(experiments, "STORE", tmp_path / "experiments.json")
    monkeypatch.setattr(experiments, "DOC", tmp_path / "EXPERIMENTS.md")
    (tmp_path / "experiments.json").write_text(json.dumps({"experiments": [{"id": "E-178"}]}))
    args = ["experiments", "prereg", "--stage", "P5", "--title", "t", "--hypothesis", "h", "--role", "validation",
            "--expected", "e", "--rule", "r"]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as ex:
        experiments.main()
    assert "registration" in str(ex.value)
    reg = good_reg()
    reg["margins"].pop("mix_county")
    path = tmp_path / "reg.json"
    path.write_text(json.dumps(reg))
    monkeypatch.setattr(sys, "argv", args + ["--registration", str(path)])
    with pytest.raises(SystemExit) as ex:
        experiments.main()
    assert "protocol v2 check failed" in str(ex.value)
    assert json.loads((tmp_path / "experiments.json").read_text())["experiments"] == [{"id": "E-178"}]


def test_cli_scan_runs_clean():
    r = subprocess.run([sys.executable, "-m", "pipeline.protocol_v2", "scan"], cwd=P.ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_bias_and_coverage_noninferiority():
    import random

    rng = random.Random(3)
    rows = [{"origin": o, "state": f"s{i % 12}", "cand": rng.gauss(0, 0.3), "bench": rng.gauss(0, 0.3)}
            for o in range(2005, 2021) for i in range(30)]
    r = P.noninferiority(rows, 0.02, metric="bias", horizon=5, adequate=True, seed=1)
    assert r["metric"] == "bias" and r["result"] in (P.PASS, P.FAIL) and not math.isnan(r["d211"]["se"])
    shifted = [x | {"cand": x["cand"] + 0.2} for x in rows]
    assert P.noninferiority(shifted, 0.02, metric="bias", horizon=5, adequate=True, seed=1)["result"] == P.FAIL
    cov = [{"origin": o, "state": "s", "cand": int(rng.random() < 0.6), "bench": int(rng.random() < 0.8)}
           for o in range(2005, 2021) for _ in range(40)]
    c = P.noninferiority(cov, 2, metric="coverage", horizon=5, adequate=True, seed=1)
    assert c["point"] > 10 and c["result"] == P.FAIL
    short = [x for x in rows if x["origin"] < 2010]
    assert P.noninferiority(short, 0.5, metric="bias", horizon=5, adequate=True, seed=1)["result"] == P.INSUFFICIENT


def test_shock_subset_adequacy_is_counted_on_its_own_origins():
    reg = good_reg()
    reg["noninferiority"].append({"id": "rate", "metric": "wis", "subset": "rate_shock", "level": "county", "margin": "wis_county"})
    assert P.adequacy(reg)["pass_possible"] is False  # no subset counts declared
    reg["test_set"]["subsets"] = {"rate_shock": {"origins": [1992, 1993, 2020, 2021], "rows": 5000, "states": 40}}
    comp = next(c for c in P.adequacy(reg)["components"] if c["component"] == "time_series:rate_shock")
    assert comp["counts"]["independent_periods"]["have"] == 2 and not comp["can_meet_minimums"]


def test_gain_gate_fails_small_gain_even_when_lomeo_cannot_run():
    eps = [e | {"post_years": [2023, 2024, 2025]} for e in episodes(0.02)]
    g = P.gain_gate(eps, adequate=True, seed=1)
    assert g["primary_gain"]["result"] == P.FAIL and g["gain_above_zero"]["result"] == P.INSUFFICIENT
    assert P.combine([g["primary_gain"]["result"], g["gain_above_zero"]["result"]]) == P.FAIL


def test_scoreboard_b_result_applies_the_trend_sensitivity_rule():
    eps = [{"id": f"e{i}", "model_draws": [0.0] * 500, "estimate": 0.5, "se": 0.1, "delta": 0.5} for i in range(6)]
    inside = lambda sc: P.PASS if all(s["inside_80"] for s in sc.values()) else P.FAIL
    r = P.scoreboard_b_result(eps, inside, seed=1)
    assert r["by_multiple"][0]["result"] == P.FAIL and r["by_multiple"][2]["result"] == P.PASS
    assert r["result"] == P.INSUFFICIENT and r["sensitive_to_trend"]
    steady = P.scoreboard_b_result([e | {"estimate": 0.0} for e in eps], inside, seed=1)
    assert steady["result"] == P.PASS and not steady["sensitive_to_trend"]


def test_empty_rows_and_sealed_scoreboard_b_estimates():
    assert P.noninferiority([], 0.01, horizon=5, adequate=True, seed=1)["result"] == P.INSUFFICIENT
    reg = good_reg()
    reg["scoreboard_b_estimates"] = [{"episode": "spokane_boca_2022", "states": [53]}]
    assert any("scoreboard B" in e for e in P.check_registration(reg))
    reg = good_reg() | {"blind_test": "yes"}
    assert any("blind_test" in e for e in P.check_registration(reg))


def test_scan_checks_a_fresh_pre_registrations_nested_v2_block(tmp_path):
    """D-270: prereg.json keeps D-083's top-level label "fresh"; its v2 registration is `registration_v2`."""
    root = make_repo(tmp_path)
    d = root / "validation/retrocasts/fresh_case"
    d.mkdir(parents=True)
    (d / "prereg.json").write_text(json.dumps({"label": "fresh", "case_id": "fresh_case"}))
    assert any("fresh_case/prereg.json" in e for e in P.scan(root))  # no nested block: checked whole, fails
    reg = good_reg()
    (d / "prereg.json").write_text(json.dumps({"label": "fresh", "case_id": "fresh_case", "registration_v2": reg}))
    assert P.scan(root) == []
    bad = {**reg, "label": "fresh"}
    (d / "prereg.json").write_text(json.dumps({"label": "fresh", "registration_v2": bad}))
    assert any("fresh_case/prereg.json" in e and "label" in e for e in P.scan(root))


def test_version_2_1_is_archived_and_its_registrations_still_verify():
    """D-297: version 2.2 archives 2.1 byte for byte, as D-294 archived 2.0."""
    import hashlib
    arch = P.ROOT / "validation/protocol_archive/protocol_v2_2.1_3c854d15.json"
    sha = hashlib.sha256(arch.read_bytes()).hexdigest()
    assert sha.startswith("3c854d15")
    old = json.loads(arch.read_text())
    assert old["version"] == "2.1" and "eligible_lot_test" not in old
    reg = good_reg() | {"protocol_version": "2.1", "protocol_sha256": sha}
    reg.pop("adequacy", None)
    assert not [e for e in P.check_registration(reg) if "protocol" in e and ("version" in e or "SHA" in e)]


def test_version_2_2_is_archived_and_the_three_registrations_verify_against_their_versions():
    """D-303: version 2.3 archives 2.2 byte for byte; E-181 (2.0), E-184 (2.1) and E-185 (2.2) verify against them."""
    import hashlib
    arch = P.ROOT / "validation/protocol_archive/protocol_v2_2.2_a894f5ed.json"
    sha = hashlib.sha256(arch.read_bytes()).hexdigest()
    assert sha == "a894f5ed57aaba549c1ff22eec6854fb1756dffc3720579b210f746a02de102c"
    old = json.loads(arch.read_text())
    assert old["version"] == "2.2" and "eligible_held_out" not in old["reform_episode_catalog"]
    assert {e["id"]: e["status"] for e in old["reform_episode_catalog"]["episodes"]}["hi_adu_2015"] == "candidate"
    for exp, ver in (("e181", "2.0"), ("e184", "2.1"), ("e185", "2.2")):
        reg = json.loads((P.ROOT / f"validation/registrations/{exp}_registration.json").read_text())
        assert reg["protocol_version"] == ver and P.check_registration(reg) == [], exp


def test_e185_registration_is_checked_under_2_2_and_unscored():
    reg = json.loads((P.ROOT / "validation/registrations/e185_registration.json").read_text())
    assert reg["experiment"] == "E-185" and reg["protocol_version"] == "2.2" and P.check_registration(reg) == []
    assert "nothing scored" in reg["status"]
    entry = next(e for e in json.loads((P.ROOT / "validation/experiments.json").read_text())["experiments"] if e["id"] == "E-185")
    assert entry["registration"] == "validation/registrations/e185_registration.json" and "after" not in entry
    assert entry["decision"] in ("pending", "closed unscored")  # D-390: closed unscored, never scored


def test_eligible_lot_test_is_machine_checked():
    reg = json.loads((P.ROOT / "validation/registrations/e185_registration.json").read_text())

    def errs(mut):
        r = json.loads(json.dumps(reg))
        mut(r)
        return P.check_eligible_lot_test(r, PROTO)
    assert errs(lambda r: None) == []
    assert any("exactly" in e for e in errs(lambda r: r["eligible_lot_test"]["components"].pop()))
    assert any("gating" in e for e in errs(lambda r: r["eligible_lot_test"]["components"][0].update(gating=False)))
    assert any("protocol_thresholds" in e for e in errs(lambda r: r["eligible_lot_test"]["components"][0]["protocol_thresholds"].update(point_min=0.8)))
    assert any("low <= central" in e for e in errs(lambda r: r["judgment_values"]["values"][0].update(low=0.9)))
    assert any("judgment_values" in e for e in errs(lambda r: r.pop("judgment_values")))
    old = json.loads((P.ROOT / "validation/protocol_archive/protocol_v2_2.1_3c854d15.json").read_text())
    assert any("2.2" in e for e in P.check_eligible_lot_test(reg, old))


def test_eligible_lot_result_applies_the_thresholds():
    county = lambda m, lo, mid, hi: {"measured": m, "p10": lo, "p50": mid, "p90": hi}
    good = {"A1": {"hazards": {"checked": 100, "correct": 92}}, "A2": {"hazards": {"checked": 400, "missed": 8}},
            "A3": {"hoa": [county(0.2, 0.1, 0.22, 0.3)] * 8 + [county(0.5, 0.1, 0.2, 0.3)] * 2},
            "A4": [county(1000, 900, 1050, 1100)] * 9 + [county(1000, 1100, 1200, 1300)]}
    r = P.eligible_lot_result(good, PROTO)
    assert r["result"] == P.PASS, r
    assert P.wilson(92, 100)[0] > 0.75 and P.wilson(8, 400)[1] < 0.10
    assert P.eligible_lot_result(good | {"A1": {"hazards": {"checked": 100, "correct": 80}}}, PROTO)["result"] == P.FAIL
    assert P.eligible_lot_result(good | {"A1": {"hazards": {"checked": 20, "correct": 20}}}, PROTO)["result"] == P.INSUFFICIENT
    assert P.eligible_lot_result(good | {"A4": good["A4"][:9]}, PROTO)["result"] == P.INSUFFICIENT
    assert P.eligible_lot_result(good | {"A2": {"hazards": {"checked": 400, "missed": 30}}}, PROTO)["result"] == P.FAIL
    assert P.eligible_lot_result({}, PROTO)["result"] == P.INSUFFICIENT


def test_e185_amendment_1_is_pre_score_and_touches_judgment_values_only():
    """D-299 item 4: a dated amendment file with its own SHA-256; the registration is unchanged and no gating part moves."""
    am_path = P.ROOT / "validation/accuracy/e185_amendment_1.json"
    reg_path = P.ROOT / "validation/registrations/e185_registration.json"
    am, reg = json.loads(am_path.read_text()), json.loads(reg_path.read_text())
    entry = next(e for e in json.loads((P.ROOT / "validation/experiments.json").read_text())["experiments"] if e["id"] == "E-185")
    block = entry["amendment_before_score"]
    assert block["file"] == "validation/accuracy/e185_amendment_1.json"
    assert block["sha256"] == hashlib.sha256(am_path.read_bytes()).hexdigest()
    assert am["registration_sha256"] == hashlib.sha256(reg_path.read_bytes()).hexdigest()
    assert am["nothing_scored"] and not am["gating_thresholds_changed"] and entry["decision"] in ("pending", "closed unscored")  # D-390: closed, never scored
    amended = {**reg, "judgment_values": am["judgment_values_as_amended"]}
    assert P.check_registration(amended) == [] and P.check_eligible_lot_test(amended, PROTO) == []
    old = {v["id"]: v for v in reg["judgment_values"]["values"]}
    new = {v["id"]: v for v in am["judgment_values_as_amended"]["values"]}
    assert set(old) == set(new) and all(new[i]["central"] == old[i]["central"] for i in old)
    moved = {i for i in old if (old[i]["low"], old[i]["high"]) != (new[i]["low"], new[i]["high"])}
    assert moved == {c["id"] for c in am["changed"]}
    for k in am["kept_with_label"]:
        assert new[k["id"]]["basis"].startswith("convention (±40%, D-299), no published range found")


# --------------------------------------------------------------------------- version 2.4: one-period cross-section (D-389)


def cs_reg(a_states=12, b_states=12, urban_clusters=10) -> dict:
    """A one-period cross-section registration with two state tranches (synthetic counts only)."""
    sts = [f"{i:02d}" for i in range(1, 57) if f"{i:02d}" not in {"42"}][: a_states + b_states]
    grp = lambda n: {"rural": {"rows": 300, "clusters": n}, "urban": {"rows": 150, "clusters": urban_clusters}}
    reg = good_reg() | {
        "gate": "cross_section", "label": "historical_forecast", "supplied_paths": [], "noninferiority": [], "margins": {},
        "holdout": {"unit": "state", "episodes": [], "states": []}, "development": {"episodes": [], "states": []},
        "test_set": {"design": P.CROSS_SECTION, "outcome": "synthetic", "origins": [2025], "horizon_years": 1,
                     "last_outcome_year": 2026, "rows": 2000, "state_fips": sts, "groups": {},
                     "tranches": {"A": {"state_fips": sts[:a_states], "rows": 1000, "groups": grp(a_states)},
                                  "B": {"state_fips": sts[a_states:], "rows": 1000, "groups": grp(b_states)}}},
        "cross_section_test": {"components": [{"id": "skill", "metric": "brier_skill", "gating": True, "rule": ">= 0.02"}]},
    }
    reg.pop("adequacy")
    reg["adequacy"] = P.adequacy(reg)
    return reg


def test_cross_section_registration_passes_with_adequate_tranches():
    reg = cs_reg()
    assert reg["adequacy"]["pass_possible"] is True
    names = [c["component"] for c in reg["adequacy"]["components"]]
    assert "cross_section:A" in names and "cross_section:B:urban" in names
    assert not any(c["component"] == "time_series" for c in reg["adequacy"]["components"])  # no 4-period rule
    assert P.check_registration(reg) == []


def test_cross_section_thin_tranche_or_group_makes_a_pass_impossible():
    for reg in (cs_reg(b_states=9), cs_reg(urban_clusters=9)):
        assert reg["adequacy"]["pass_possible"] is False
        assert any("PASS is impossible" in e for e in P.check_registration(reg))


def test_cross_section_fields_are_required():
    reg = cs_reg()
    for mut, needle in ((lambda r: r["test_set"].pop("design"), "design"),
                        (lambda r: r["test_set"].update(origins=[2024, 2025]), "one origin"),
                        (lambda r: r["cross_section_test"]["components"][0].update(gating=False), "gating component"),
                        (lambda r: r.pop("cross_section_test"), "components"),
                        (lambda r: r["test_set"]["tranches"]["B"]["state_fips"].append(r["test_set"]["tranches"]["A"]["state_fips"][0]), "in tranches")):
        r = copy.deepcopy(reg)
        mut(r)
        assert any(needle in e for e in P.check_cross_section(r, PROTO)), needle
    old = json.loads((P.ROOT / "validation/protocol_archive/protocol_v2_2.3_38356196.json").read_text())
    assert any("2.4" in e for e in P.check_cross_section(reg, old))


def test_version_2_3_is_archived_and_its_registrations_still_verify():
    """D-389: version 2.4 archives 2.3 byte for byte; E-189 (2.3) verifies against it."""
    arch = P.ROOT / "validation/protocol_archive/protocol_v2_2.3_38356196.json"
    sha = hashlib.sha256(arch.read_bytes()).hexdigest()
    assert sha == "383561961faa1376d35610ca6eee51dd9023fdad13f0df8fde75a316dc99f002"
    old = json.loads(arch.read_text())
    assert old["version"] == "2.3" and "cross_section" not in old
    reg = json.loads((P.ROOT / "validation/registrations/e189_registration.json").read_text())
    assert reg["protocol_version"] == "2.3" and P.check_registration(reg) == []


def test_evidence_checks_meet_their_own_rules_and_the_e194_pool_holds_no_sealed_county():
    """D-409: evidence-check registrations (P.EVIDENCE_CHECKS) are checked against their own rules, not the forecast
    schema; E-194's pool is built through the guard calls and holds no county sealed in any year 2010 to 2025."""
    from pipeline import sealed
    rel = "validation/registrations/e194_registration.json"
    assert rel in P.EVIDENCE_CHECKS
    reg = json.loads((P.ROOT / rel).read_text())
    assert P.check_evidence_registration(reg) == []
    assert P.check_registration(reg, None, P.ROOT)  # the forecast schema would refuse it: the kind matters
    pool = json.loads((P.ROOT / reg["test_set"]["pool_file"]).read_text())
    assert pool["kept"] == len(pool["counties"]) == 160 and pool["dropped"] == {"sealed": 4, "locked": 58}
    assert not [c for c in pool["counties"] for y in range(2010, 2026) if sealed.is_sealed(c, y)]
    # a pool with a sealed county fails the evidence rules
    tmp = dict(reg)
    bad = {**pool, "counties": pool["counties"][:-1] + ["37183"]}
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / reg["test_set"]["pool_file"]).parent.mkdir(parents=True)
        (Path(d) / reg["test_set"]["pool_file"]).write_text(json.dumps(bad))
        assert any("sealed counties in the pool" in e for e in P.check_evidence_registration(tmp, Path(d)))


def test_structural_kind_is_accepted_and_cannot_carry_a_score(tmp_path):
    """D-439: kind "structural change, not a test" passes without a registration file but refuses anything that scores it."""
    from pipeline import protocol_v2 as P
    ok = {"id": "E-998", "registered": "2026-11-26", "kind": P.STRUCTURAL_KIND, "role": "structural", "decision": "keep"}
    assert P.structural_problems(ok, tmp_path) == []
    assert P.structural_problems({**ok, "role": "test"}, tmp_path)
    assert P.structural_problems({**ok, "decision": "fail"}, tmp_path)
    assert P.structural_problems({**ok, "registration": "validation/registrations/e998_registration.json"}, tmp_path)
    assert P.structural_problems({k: v for k, v in ok.items() if k != "registered"}, tmp_path)
    (tmp_path / "validation/accuracy/e998").mkdir(parents=True)
    (tmp_path / "validation/accuracy/e998/result.json").write_text("{}")
    assert any("result file" in x for x in P.structural_problems(ok, tmp_path))


def test_forecast_log_registration_has_its_own_rules():
    """D-538: E-202 is checked against the forecast-log rules, and each rule refuses a registration that breaks it."""
    rel = "validation/registrations/e202_registration.json"
    assert rel in P.FORECAST_LOGS and rel in P.registration_files()
    reg = json.loads((P.ROOT / rel).read_text())
    assert P.check_forecast_log_registration(reg) == []
    assert any("guards" in e for e in P.check_forecast_log_registration({**reg, "guards": {k: v for k, v in reg["guards"].items() if k != "G-F"}}))
    assert any("REGISTERED" in e for e in P.check_forecast_log_registration({**reg, "status": "DRAFT"}))
    assert any("Montana" in e for e in P.check_forecast_log_registration({**reg, "test_set": {**reg["test_set"], "excluded": "none"}}))
    assert any("pipeline.http" in e for e in P.check_forecast_log_registration({**reg, "outcome_data": {"access": "direct"}}))
    assert any("gate" in e for e in P.check_forecast_log_registration({**reg, "pass_bar": {}}))
    assert not any(rel in e for e in P.scan())
