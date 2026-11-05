"""Part A eligible-lot stack, next version (E-185; D-319): counting rule, labels, proxies and committed outputs.
Offline: synthetic inputs for the method; the committed JSON outputs are checked for structure and rules only."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

from pipeline.parta import funnel as F
from pipeline.parta import proxies as P
from pipeline.parta import reader as R

ROOT = Path(__file__).resolve().parents[2]
FUNNEL = ROOT / "validation/parta/next_version/funnel_pa.json"
D = 50


class FakeInputs(F.Inputs):
    """Synthetic county inputs in the shapes the funnel reads (no data files)."""

    def __init__(self, o_b: int = 0):
        self.draws = D
        self.test = set()
        self.jv = {"r_t_adu": {"low": 0.5, "central": 0.8, "high": 1.0}, "r_t_2_6": {"low": 0.8, "central": 0.95, "high": 1.0}}
        self.golden = [{"bill": b, "version": "PN 1", "o_b": o_b, "reading": "carve_out" if not o_b else "override", "wording": "x {N}"} for b in F.BILLS]
        muni = [{"cousub": P.PHILADELPHIA_CITY, "detached": 30.0, "population": 1_500_000, "density": 11000.0},
                {"cousub": "4210199999", "detached": 70.0, "population": 3000, "density": 100.0}]
        self.l0 = {"counties": {"42101": {"l0": [1000] * D, "room_share": [0.9] * D, "sf_only_share": [0.6] * D, "density_class": "urban",
                                          "basis": "synthetic", "zoning_basis": "synthetic"}}, "seed": 1, "draws": D}
        band = {"n": 500, "share": 0.1, "se": 0.0}
        self.px = {"step1": {"42101": P.municipal_shares(muni)},
                   "step2": {"geography": {"42101": "phl"}, "band_weights": {"42101": {"pre1960": 0.25, "1960_1979": 0.25, "1980_1999": 0.25, "2000_on": 0.25}},
                             "ahs": {g: {b: dict(band) for b in ("pre1960", "1960_1979", "1980_1999", "2000_on")} for g in ("phl", "div_metro", "div_nonmetro")}},
                   "step3": {g: {"ratio_low": 1.0, "ratio_high": 1.0} for g in ("42009", "42053", "42091")},
                   "step7": {"fit": {"coefficients": [0.0, 0.0, 0.0, 0.0], "covariance": [[0.0] * 4 for _ in range(4)], "hide_one_county": [{"log_odds_error": 0.0}]},
                             "block_groups_2020": {"42101": [{"lots": 100.0, "ln_density": 1.0, "pre1940": 0.0, "ua": 0.0}]}},
                   "step8": {"42101": {"share": 0.02}}}


CENTRAL = {"n0": 200, "room_min_acres": "central", "omega7": 1.0, "r_t_adu": 0.8, "r_t_2_6": 0.95}


def test_counting_rule_and_standalone():
    f = F.county_funnel(FakeInputs(), "42101", "HB 2185", CENTRAL)
    for k in range(1, 9):
        for d in range(D):
            assert math.isclose(f["L"][k][d], f["L"][k - 1][d] - f["R"][k][d])
            assert f["standalone"][k][d] >= f["R"][k][d] - 1e-9  # the order of steps never hides a large step
    assert all(f["L"][8][d] <= f["L"][0][d] for d in range(D))
    assert f["R"][5] == [0.0] * D  # step 5 counts, never removes


def test_step1_reach_and_tiers():
    inp = FakeInputs()
    sb = F.county_funnel(inp, "42101", "SB 1346", CENTRAL)["meta"]["share_reached"]
    hb = F.county_funnel(inp, "42101", "HB 2186", CENTRAL)["meta"]["share_reached"]
    assert hb == 1.0 and math.isclose(sb, 0.7)  # SB 1346 leaves out the first-class city (D-093)
    assert P.reached({"cousub": "x", "population": 4999, "density": 300.0}, "HB 2185") is False
    assert P.reached({"cousub": "x", "population": 5000, "density": 1.0}, "HB 2185") is True
    assert P.reached({"cousub": "x", "population": 10, "density": 300.1}, "HB 2185") is True
    shares = P.municipal_shares([{"cousub": "a", "detached": 3.0}, {"cousub": "b", "detached": 1.0}])
    assert math.isclose(sum(m["share"] for m in shares["municipalities"]), 1.0)


def test_override_removes_nothing_at_step2():
    assert F.county_funnel(FakeInputs(o_b=1), "42101", "HB 2186", CENTRAL)["R"][2] == [0.0] * D
    assert min(F.county_funnel(FakeInputs(o_b=0), "42101", "HB 2186", CENTRAL)["R"][2]) > 0


def test_step7_adu_counted_not_removed_and_middle_removed():
    adu = F.county_funnel(FakeInputs(), "42101", "HB 2186", CENTRAL)
    assert adu["R"][7] == [0.0] * D and min(adu["counted7"]) > 0
    half = F.county_funnel(FakeInputs(), "42101", "HB 2186", CENTRAL | {"omega7": 0.5})
    assert all(math.isclose(r, c * 0.5) for r, c in zip(half["R"][7], half["counted7"]))
    mid = F.county_funnel(FakeInputs(), "42101", "HB 2185", CENTRAL)
    assert min(mid["R"][7]) > 0


def test_hoa_shrinkage_formula():
    inp = FakeInputs()
    inp.px["step2"]["ahs"]["div_metro"] = {b: {"n": 5000, "share": 0.3, "se": 0.0} for b in ("pre1960", "1960_1979", "1980_1999", "2000_on")}
    d, _ = F.hoa_draws(inp, "42101", 200)
    assert math.isclose(d[0], (500 * 0.1 + 200 * 0.3) / 700)


def test_fit_logit_recovers_coefficients_and_holds_unidentified_terms():
    rnd = random.Random(1)
    true = [-1.0, 0.8, -0.5, 0.0]
    rows = []
    for _ in range(400):
        r = {"ln_density": rnd.uniform(0, 6), "pre1940": rnd.random(), "ua": 0.0, "hu": 1000.0}
        p = 1 / (1 + math.exp(-sum(b * x for b, x in zip(true, P._x(r)))))
        r["sewered"] = p
        rows.append(r)
    b, cov = P.fit_logit(rows)
    assert all(abs(x - y) < 1e-4 for x, y in zip(b[:3], true[:3]))
    assert b[3] == 0.0 and cov[3][3] == 0.0  # no urbanized block group: the term is held at 0


def test_development_counties_only_in_measured_store_and_fit():
    dev = set(R.split()["development"])
    d = ROOT / "validation/parta/measured"
    assert {p.stem for p in d.glob("*.json")} <= dev
    fit = json.loads((ROOT / "validation/parta/proxy_fit.json").read_text())
    assert set(fit["step7_fit"]["counties"]) == dev and set(fit["step3"]) == dev


@pytest.mark.skipif(not FUNNEL.exists(), reason="funnel output not built")
def test_committed_funnel_structure():
    doc = json.loads(FUNNEL.read_text())
    assert "not scored" in doc["status"]
    test = set(R.split()["test"])
    for bill, r in doc["results"].items():
        for unit in [r["state"], *r["counties"].values()]:
            lv = unit["levels"]
            for k in range(9):
                assert lv[f"L{k}"]["p10"] <= lv[f"L{k}"]["p50"] <= lv[f"L{k}"]["p90"]
            assert all(lv[f"L{k}"]["p50"] <= lv[f"L{k - 1}"]["p50"] + 1 for k in range(1, 9))
            for k, s in unit["steps"].items():
                assert s["label"] and s["source"] and s["status"] in ("available", "partial", "not available")
                if s["status"] == "not available":  # never a numeric zero for a missing step (review, D-319)
                    assert s["removed"] is None and s["standalone"] is None and "passed_through" in s
            for k in ("4", "5", "8"):
                assert unit["steps"][k]["status"] == "not available"
            if F.BILLS[bill] == "adu":
                assert unit["steps"]["7"]["standalone_counted"]["p50"] >= unit["steps"]["7"]["counted"]["p50"]
            assert unit["steps"]["5"]["counted"] is None  # unknown, never zero
        assert {g for g, c in r["counties"].items() if "a4_proxy_mode" in c} == test
        assert len(r["counties"]) == 67
    assert set(doc["s1"]) >= {"r_t_adu", "r_t_2_6", "n0", "room_min_acres", "omega7", "omega5", "slope_limit_pct"}


def test_terms_review_covers_every_to_check_source():
    tr = json.loads((ROOT / "validation/parta/terms_review.json").read_text())
    ids = {r["id"]: r for r in tr["rows"]}
    for i in ("usgs_landslide_inventory", "osmre_eamlis", "nps_nrhp_spatial", "usgs_padus", "epa_cwns_2022", "epa_cws_service_areas", "nced", "pa_ag_easements_pasda"):
        assert i in ids
    used = {i for i, r in ids.items() if r["decision"].startswith("cleared")}
    assert used == set()  # D-319: the farmland easements were taken out; no 'to check' source is used
    assert ids["pa_ag_easements_pasda"]["terms_clear"] is False
    for i in ("fema_nfhl_sfha", "usgs_3dep"):
        assert ids[i]["reads"] and all(r.get("verdict_for_target") for r in ids[i]["reads"])


def test_no_block_group_lots_is_null_not_full_sewer():
    inp = FakeInputs()
    inp.px["step7"]["block_groups_2020"]["42101"] = []
    f = F.county_funnel(inp, "42101", "HB 2185", CENTRAL)
    assert 7 in f["not_available"] and f["R"][7] == [0.0] * D
    st = F.summarise(f, "HB 2185")["steps"]["7"]
    assert st["removed"] is None and st["counted"] is None and st["status"] == "not available"
    assert {4, 5, 8} <= set(F.county_funnel(FakeInputs(), "42101", "HB 2186", CENTRAL)["not_available"])
