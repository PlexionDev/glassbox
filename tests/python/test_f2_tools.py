"""E-192 (F2) tooling (D-391): the count tool queries counts only and refuses without the scoring unlock; the code-map
rules; the scorer's registered pass rule on synthetic inputs; the model ranges read no parcel value. Offline."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


C = _load("f2_room_counts")
S = _load("f2_score")
MODEL = json.loads((ROOT / C.MODEL).read_text())


def test_queries_are_count_only_and_anything_else_is_refused():
    cm = C.synthetic_code_maps(MODEL)["states"]["MN"]
    c = sorted(MODEL["sets"]["first_set"])[0]
    for url in C.queries(cm, c, 0.115):
        C.assert_count_only(url)
        assert "returnCountOnly=true" in url and "outFields" not in url and "returnGeometry" not in url
    for bad in (cm["layer"] + "/query?where=1%3D1&outFields=owner_name&f=json", cm["layer"] + "/query?where=1%3D1&returnCountOnly=false&f=json",
                cm["layer"] + "/query?where=1%3D1&returnCountOnly=true&returnGeometry=true&f=json"):
        with pytest.raises(SystemExit):
            C.assert_count_only(bad)


def test_residential_clause_rules():
    take, rest = C.residential_values(["Res 1 unit", "Residential", "Single Family", "Res 2-3 units", "Apartment", "Condominium",
                                       "Seasonal Res Rec", "Mobile Home", "Vacant Land", "Farm Homestead", "Commercial"])
    assert take == ["Res 1 unit", "Residential", "Single Family"]
    assert "Res 2-3 units" in rest and "Farm Homestead" in rest


def test_mn_county_code_is_the_alphabetical_number():
    assert C.county_value("MN", "27001", ["01", "02"]) == "01" and C.county_value("MN", "27171", ["86"]) == "86"
    assert C.county_value("NC", "37001") == "37001"
    assert C.county_value("MN", "27001", ["27001", "27003"]) == "27001"  # the layer's value list holds the 5-digit FIPS (read 2026-11-11)


def test_score_refuses_without_the_scoring_unlock(tmp_path):
    from pipeline.scoring_unlock import ScoringRefused
    with pytest.raises(ScoringRefused):
        C.score_cmd(ROOT, str(ROOT / C.SYNTHETIC))
    assert not (ROOT / C.STARTED).exists() and not (ROOT / C.RESULT).exists()


def _counts(share_of):
    out = {}
    for c, r in MODEL["sets"]["first_set"].items():
        out[c] = {t: {"usable": 1000, "at_least": round(1000 * share_of(c, r, t))} for t in S.THRESHOLDS}
    return out


def test_scorer_pass_fail_and_insufficient():
    ok = S.score(_counts(lambda c, r, t: r[t]["p50"]), MODEL)
    assert ok["result"] == S.PASS
    low = S.score(_counts(lambda c, r, t: r[t]["p10"] * 0.5), MODEL)
    assert low["result"] == S.FAIL
    few = {c: v for i, (c, v) in enumerate(_counts(lambda c, r, t: r[t]["p50"]).items()) if i < 9}
    assert S.score(few, MODEL)["result"] == S.INSUFFICIENT
    small = {c: {t: {"usable": 50, "at_least": 40} for t in S.THRESHOLDS} for c in MODEL["sets"]["first_set"]}
    r = S.score(small, MODEL)
    assert r["result"] == S.INSUFFICIENT and all(len(v) == len(MODEL["sets"]["first_set"]) for v in r["dropped"].values())


def test_model_ranges_cover_both_sets_and_no_evidence_county_has_a_truth_row():
    truth = {r["geoid"] for r in json.loads((ROOT / "validation/eligible_lots_truth.json").read_text())["rows"]}
    allc = set(MODEL["sets"]["first_set"]) | set(MODEL["sets"]["second_set"])
    assert len(MODEL["sets"]["first_set"]) == 37 and len(MODEL["sets"]["second_set"]) == 50 and not (allc & truth)
    for s in MODEL["sets"].values():
        for v in s.values():
            for t in S.THRESHOLDS:
                assert 0 <= v[t]["p10"] <= v[t]["p50"] <= v[t]["p90"] <= 1
