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
    vals = ["Res 1 unit", "Residential", "Single Family", "Res 2-3 units", "Apartment", "Condominium", "Townhome", "Res Attached",
            "Seasonal Res Rec", "Mobile Home", "Trailer", "Vacant Land", "V Land", "Farm Homestead", "Commercial", "Homestead"]
    take, rest = C.residential_values(vals)
    assert take == ["Res 1 unit", "Single Family"]  # the layer names unit counts, so bare Residential and Homestead are out
    assert {"Residential", "Homestead", "Townhome", "Res Attached", "Trailer", "V Land"} <= set(rest)
    take2, _ = C.residential_values(["Residential", "Homestead", "Commercial", "Townhome", "V Land", "Res Attached"])
    assert take2 == ["Homestead", "Residential"]  # no unit-count value in the layer: the bare values stand for one dwelling


def test_distinct_values_query_is_one_code_field_only():
    url = C.values_url("MN", "useclass1")
    C.assert_values_only(url, "MN")
    assert "returnDistinctValues=true" in url and "returnGeometry=false" in url and "outFields=useclass1" in url
    for field in ("acres_poly", "owner_name"):
        with pytest.raises(SystemExit):
            C.values_url("MN", field)
    with pytest.raises(SystemExit):
        C.assert_values_only(url.replace("outFields=useclass1", "outFields=owner_name"), "MN")
    with pytest.raises(SystemExit):
        C.assert_count_only(url)  # a values query is never accepted as a count query, nor the reverse


def test_mn_county_code_is_the_alphabetical_number():
    assert C.county_value("MN", "27001", ["01", "02"]) == "01" and C.county_value("MN", "27171", ["86"]) == "86"
    assert C.county_value("NC", "37001") == "37001"
    assert C.county_value("MN", "27001", ["27001", "27003"]) == "27001"  # the layer's value list holds the 5-digit FIPS (read 2026-11-11)


class _Called(Exception):
    pass


def test_score_calls_the_scoring_unlock_first_and_writes_nothing(monkeypatch):
    """No test runs E-192 scoring against the real checkout: the unlock call is replaced by one that records the call
    and stops, so nothing after it can run."""
    from pipeline import scoring_unlock
    calls = []

    def stop(*a, **k):
        calls.append(k.get("experiment"))
        raise _Called()
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", stop)
    with pytest.raises(_Called):
        C.score_cmd(ROOT, None)
    assert calls == ["E-192"] and not (ROOT / C.STARTED).exists() and not (ROOT / C.RESULT).exists()


def test_the_real_checkout_refuses_stub_before_the_unlock(monkeypatch):
    from pipeline import scoring_unlock
    calls = []
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", lambda *a, **k: calls.append(1))
    with pytest.raises(SystemExit, match="--stub runs only inside the dry run's throwaway clone"):
        C.score_cmd(ROOT, str(ROOT / C.SYNTHETIC))
    assert calls == [] and not (ROOT / C.STARTED).exists()


def test_guard_refusals_are_hard_stops_not_dropped_counties():
    from pipeline.source_access import AccessRefused

    def refuse(url):
        raise AccessRefused("refused")
    with pytest.raises(AccessRefused):
        C.run_counts(refuse, C.synthetic_code_maps(MODEL), MODEL)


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


def test_d393_values_naming_one_dwelling_unit_are_taken_and_ambiguous_ones_are_not():
    """D-393 (coordinator, 2026-11-11): the MN values that name exactly one dwelling unit in other words are taken with
    their land-cover combinations; values naming no unit count stay out, decided from value text alone."""
    mn = ["100 Res 1 Unit", "Residential\\single Unit", "Residential\\single Unit,wetlands", "Residential\\single Unit, Sustainable Forest",
          "Ag Non-Contiguous,residential\\single Unit", "100 Res 1 Unit/949 Native Prairie", "Non-Homestead Qualifying Single Res Unit",
          "Res X-Tra Full Homestead", "Residential Lake Shore", "Resid On Leased Land", "Residential", "Homestead",
          "Res 2-3 Units", "1 To 3 Unit Dwelling", "Res V Land"]
    take, rest = C.residential_values(mn)
    assert set(take) == {"100 Res 1 Unit", "Residential\\single Unit", "Residential\\single Unit,wetlands", "Residential\\single Unit, Sustainable Forest",
                         "Ag Non-Contiguous,residential\\single Unit", "100 Res 1 Unit/949 Native Prairie", "Non-Homestead Qualifying Single Res Unit"}
    assert {"Res X-Tra Full Homestead", "Residential Lake Shore", "Resid On Leased Land", "Residential", "Homestead", "Res 2-3 Units",
            "1 To 3 Unit Dwelling", "Res V Land"} <= set(rest)


@pytest.mark.parametrize("stop", ["AccessRefused", "RobotsUnavailable", "BandwidthStop"])
def test_guard_refusal_before_the_marker_stops_the_run(stop, tmp_path, monkeypatch):
    """Every first-set county's count URLs pass source_access.check before the start marker; a refusal of any kind is
    a hard stop with nothing written (on a temporary root; the unlock is stubbed to return)."""
    from pipeline import bandwidth, scoring_unlock, source_access
    exc = {"AccessRefused": source_access.AccessRefused, "RobotsUnavailable": source_access.RobotsUnavailable, "BandwidthStop": bandwidth.BandwidthStop}[stop]
    (tmp_path / C.CODE_MAPS).parent.mkdir(parents=True)
    (tmp_path / C.CODE_MAPS).write_text(json.dumps(C.synthetic_code_maps(MODEL)))
    (tmp_path / C.MODEL).write_text(json.dumps(MODEL))
    monkeypatch.setenv("GLASSBOX_ARCHIVE", "0")
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", lambda *a, **k: {"stub": True})
    seen = []

    def check(url):
        seen.append(url)
        if len(seen) == 3:
            raise exc("refused")
        return "basis"
    monkeypatch.setattr(source_access, "check", check)
    with pytest.raises(SystemExit, match="refused before the start marker"):
        C.score_cmd(tmp_path, None)
    assert len(seen) == 3 and not (tmp_path / C.STARTED).exists() and not (tmp_path / C.RESULT).exists()


def test_precheck_covers_every_first_set_county_url(monkeypatch):
    from pipeline import source_access
    seen = []
    monkeypatch.setattr(source_access, "check", lambda url: seen.append(url) or "basis")
    C.access_precheck(C.synthetic_code_maps(MODEL), MODEL)
    # per county: the usable-parcel query (shared by both thresholds) and one at-least query per threshold
    assert len(seen) == 3 * len(MODEL["sets"]["first_set"]) and len(set(seen)) == len(seen)
    cm = C.synthetic_code_maps(MODEL)["states"]["MN"]
    assert {u for c in MODEL["sets"]["first_set"] for a in (0.115, MODEL["thresholds"]["adu"]["acres"]) for u in C.queries(cm, c, a)} == set(seen)


def _repo(path: Path, bare: bool = False, origin: str | None = None) -> Path:
    import subprocess
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", *(["--bare"] if bare else []), str(path)], check=True)
    if origin:
        subprocess.run(["git", "-C", str(path), "remote", "add", "origin", origin], check=True)
    return path


def test_stub_origin_problem_accepts_only_the_dry_runs_bare_repository(tmp_path):
    import shutil
    import tempfile
    assert "not a local folder" in C.stub_origin_problem(_repo(tmp_path / "a", origin="https://github.com/example/repo.git"))
    assert "not a local folder" in C.stub_origin_problem(_repo(tmp_path / "b", origin="git" + "@" + "github.com:example/repo.git"))  # scp-style origin, written split (R5)
    dry = Path(tempfile.mkdtemp(prefix="e192-dry-run-"))
    try:
        nonbare = _repo(dry / "remote.git")
        assert "not a bare repository" in C.stub_origin_problem(_repo(tmp_path / "c", origin=str(nonbare)))
        shutil.rmtree(nonbare)
        good = _repo(dry / "remote.git", bare=True)
        assert C.stub_origin_problem(_repo(tmp_path / "d", origin=str(good))) is None
    finally:
        shutil.rmtree(dry, ignore_errors=True)
    outside = ROOT / "outputs/e192_test_origin/e192-dry-run-x"
    try:
        bare_out = _repo(outside / "remote.git", bare=True)
        assert "is not the dry run's bare repository" in C.stub_origin_problem(_repo(tmp_path / "e", origin=str(bare_out)))
    finally:
        shutil.rmtree(ROOT / "outputs/e192_test_origin", ignore_errors=True)
