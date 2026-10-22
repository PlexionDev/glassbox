"""E-181 (P2.7, D-269): the scorer's mean shares, error grids and once-only rule (synthetic data; no file read)."""

import json
import math

import pytest

from pipeline import district_allocation_e181 as E


def _data(hist: dict[str, dict[int, list[int]]]) -> E.Data:
    d = E.Data.__new__(E.Data)
    d.hist = hist
    return d


def test_mean_shares_add_to_one_and_follow_history():
    d = _data({"a": {y: [10, 0, 0, 0] for y in range(2000, 2010)}, "b": {y: [1, 0, 0, 0] for y in range(2000, 2010)}, "c": {}})
    places = [{"id6": k} for k in ("a", "b", "c")]
    for t in E.TYPES:
        m = d.mean_shares(places, 2009, t)
        assert math.isclose(sum(m), 1.0)
        assert all(x > 0 for x in m)
    m = d.mean_shares(places, 2009, "1")
    assert m[0] > m[1] > m[2]
    # no history at all: equal shares
    assert d.mean_shares([{"id6": "x"}, {"id6": "y"}], 2009, "all") == [0.5, 0.5]


def test_bands_and_grid_constants():
    assert [E._band(x) for x in (0, 0.99, 1, 5, 25, 125)] == [0, 0, 1, 2, 3, 4]
    assert len(E.GRID) == 101 and E.SPREAD == 1.1 and E.SEED == 181 and E.SIMS == 2000


def test_held_out_and_development_years_do_not_overlap():
    held_out_years = {o + k for o in E.HELD_OUT_ORIGINS for k in range(1, E.HORIZON + 1)}
    assert max(held_out_years) == 2019 and min(E.HELD_OUT_ORIGINS) - 9 >= E.FIRST_YEAR
    assert {E.DEV_ORIGIN + k for k in range(1, E.HORIZON + 1)} == {2020, 2021, 2022, 2023, 2024}


def test_score_runs_once(tmp_path, monkeypatch):
    out = tmp_path / "e181.json"
    out.write_text(json.dumps({"experiment": "E-181", "score": {}}))
    monkeypatch.setattr(E, "OUT", out)
    with pytest.raises(SystemExit, match="scored once"):
        E.score()


def test_registration_passes_protocol_v2():
    from pipeline import protocol_v2 as P
    reg = json.loads(E.REGISTRATION.read_text())
    assert P.check_registration(reg) == []
    assert reg["adequacy"]["pass_possible"] is True and reg["seed"] == E.SEED
    assert reg["test_set"]["origins"] == E.HELD_OUT_ORIGINS


def test_no_year_after_the_origin_enters_shares_or_error_grids(monkeypatch):
    """Sentinels in years after the origin change neither the mean shares nor the measured-error grids."""
    years = range(1990, 2020)
    base = {f"p{i}": {y: [i + (y % 3), i % 2, 1 + i % 3, i % 4] for y in years} for i in range(8)}
    places = [{"id6": k, "county": "00001", "pop": 10, "linked": True, "fips": None} for k in base]

    def data(hist):
        d = _data(hist)
        d.rows = {y: [dict(p) for p in places] for y in years}
        return d

    origin = 2009
    late = {k: {y: (v if y <= origin else [999, 999, 999, 999]) for y, v in h.items()} for k, h in base.items()}
    monkeypatch.setattr(E, "MIN_TOTAL", 1)
    a, b = data(base), data(late)
    for t in E.TYPES:
        assert a.mean_shares(places, origin, t) == b.mean_shares(places, origin, t)
    assert E.residual_grids(a, origin, {}) == E.residual_grids(b, origin, {})


def test_registered_constants_match_the_code():
    reg = json.loads(E.REGISTRATION.read_text())
    assert reg["sims_per_task"] == E.SIMS and reg["test_set"]["horizon_years"] == E.HORIZON
    assert reg["test_set"]["last_outcome_year"] == E.HELD_OUT_ORIGINS[-1] + E.HORIZON
    assert {n["metric"] for n in reg["noninferiority"]} == {"wis", "coverage"}
    assert reg["margins"]["wis_county"]["value"] == 0.01 and reg["margins"]["cov_county"]["value"] == 2
    res = json.loads(E.OUT.read_text())
    assert res["constants"]["spread"] == E.SPREAD and res["constants"]["band_edges"] == list(E.BAND_EDGES)
    assert res["constants"]["A"] == E.A_PRIOR and res["constants"]["B"] == E.B_PRIOR and res["constants"]["min_bin"] == E.MIN_BIN


def test_finalize_checks_every_hard_condition(tmp_path, monkeypatch):
    def run(hb_q, sb_q, exp="E-181"):
        rows = lambda q, n: [{"district": f"{i}", "homes_added_five_year": {"adu_all_types": {"homes_added_five_year": q}}} for i in range(n)]
        return lambda q: {"district_increments": {"lower": rows(q, 203), "upper": rows(q, 50), "checks": {"districts_sum_to_state_per_draw": {"a": True}},
                                                  "allocation_uncertainty": {"experiment": exp, "districts_sum_to_county_per_draw": {"a": True}}}}
    for name, q in (("pa_hb2186", {"p10": 1, "p50": 2, "p90": 3}), ("pa_sb1346", {"p10": 1, "p50": 2, "p90": 3})):
        (tmp_path / name).mkdir()
        (tmp_path / name / "run_42.json").write_text(json.dumps(run(q, q)(q)))
    gd = tmp_path / "gd.json"
    gd.write_text(json.dumps({"experiment": "E-181", "modes": {"live": {"exit": 0}, "fixtures": {"exit": 0}}}))
    golden = tmp_path / "golden"
    golden.mkdir()
    (golden / "run_42.json").write_text((tmp_path / "pa_hb2186" / "run_42.json").read_text())
    out = tmp_path / "e181.json"
    out.write_text(json.dumps({"score": {"test_i_result": "PASS"}}))
    monkeypatch.setattr(E, "OUT", out)
    (golden / "run_44.json").write_text(json.dumps({"state_fips": "44"}))  # a run with no district results
    assert E.finalize(str(tmp_path), str(gd))["score"]["pass"] is False  # no golden run folder: the condition is not met
    out.write_text(json.dumps({"score": {"test_i_result": "PASS"}}))
    (tmp_path / "empty").mkdir()
    assert E.finalize(str(tmp_path), str(gd), str(golden), str(tmp_path / "empty"))["score"]["pass"] is False  # a folder with no run
    out.write_text(json.dumps({"score": {"test_i_result": "PASS"}}))
    rep = E.finalize(str(tmp_path), str(gd), str(golden))["score"]
    assert rep["pass"] is True and rep["sums_per_draw_by_run"][str(golden / "run_44.json")] == "not applicable"
    with pytest.raises(SystemExit, match="already finalized"):
        E.finalize(str(tmp_path), str(gd), str(golden))
    out.write_text(json.dumps({"score": {"test_i_result": "PASS"}}))
    (tmp_path / "pa_sb1346" / "run_42.json").write_text(json.dumps(run(None, None)({"p10": 1, "p50": 3, "p90": 3})))
    assert E.finalize(str(tmp_path), str(gd), str(golden))["score"]["pass"] is False


def test_production_grids_are_the_all_types_grids_by_class_in_band_order():
    grids = {f"{E.PROD_ORIGIN}|{t}|{c}|{b}": [float(len(t) * 100 + len(c) * 10 + b)] for t in E.TYPES for c in ("rural", "suburban", "urban", "all") for b in range(5)}
    grids |= {f"{E.PROD_ORIGIN}|all|{c}|{b}": [1000.0 + 10 * i + b] for i, c in enumerate(("rural", "suburban", "urban", "all")) for b in range(5)}
    g = E.production_grids(grids)
    for c in ("rural", "suburban", "urban", "all"):
        assert g[c] == [grids[f"{E.PROD_ORIGIN}|all|{c}|{b}"] for b in range(5)]


def _run(state_ok=True, county_ok=True, exp="E-181"):
    return {"district_increments": {"checks": {"districts_sum_to_state_per_draw": {"lower:x": True, "upper:x": state_ok}},
                                    "allocation_uncertainty": {"experiment": exp, "districts_sum_to_county_per_draw": {"lower:x": True, "upper:x": county_ok}}}}


def test_sum_check_all_runs_pass():
    r = {f"run_{i}": E.run_sum_check(_run()) for i in range(3)}
    assert set(r.values()) == {"pass"} and E.sums_check(r) is True


def test_sum_check_one_run_fails():
    r = {"a": E.run_sum_check(_run()), "b": E.run_sum_check(_run(county_ok=False)), "c": E.run_sum_check(_run(state_ok=False))}
    assert r == {"a": "pass", "b": "fail", "c": "fail"} and E.sums_check(r) is False
    assert E.run_sum_check(_run(exp="E-177")) == "fail"
    assert E.run_sum_check({"district_increments": {"checks": {}, "allocation_uncertainty": {"experiment": "E-181"}}}) == "fail"


def test_sum_check_no_run_with_districts():
    r = {"a": E.run_sum_check({"state_fips": "44"}), "b": E.run_sum_check({"district_increments": None})}
    assert set(r.values()) == {"not applicable"} and E.sums_check(r) is False
    assert E.sums_check({}) is False


def test_sum_check_passing_runs_with_not_applicable_runs():
    r = {"a": E.run_sum_check(_run()), "b": E.run_sum_check({"state_fips": "44"}), "c": E.run_sum_check(_run())}
    assert r == {"a": "pass", "b": "not applicable", "c": "pass"} and E.sums_check(r) is True
