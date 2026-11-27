"""E-192 (F2) tooling (D-391): the count tool queries counts only and refuses without the scoring unlock; the code-map
rules; the scorer's registered pass rule on synthetic inputs; the model ranges read no parcel value. Offline."""

from __future__ import annotations

import importlib.util
import json
import math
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
    for url, body in C.queries(cm, c, 0.115):
        assert body is None  # short MN clause: a GET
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


def _marker_and_result() -> tuple:
    """The real start marker and result as they are now (bytes, or None when absent): before E-192 was scored both were
    absent; after it (D-398) both exist, and no test may write or change them."""
    return tuple((ROOT / p).read_bytes() if (ROOT / p).exists() else None for p in (C.STARTED, C.RESULT))


def test_score_calls_the_scoring_unlock_first_and_writes_nothing(monkeypatch):
    """No test runs E-192 scoring against the real checkout: the unlock call is replaced by one that records the call
    and stops, so nothing after it can run."""
    from pipeline import scoring_unlock
    calls = []

    def stop(*a, **k):
        calls.append(k.get("experiment"))
        raise _Called()
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", stop)
    before = _marker_and_result()  # D-398: E-192 has been scored, so the real marker and result exist; the call must not touch them
    with pytest.raises(_Called):
        C.score_cmd(ROOT, None)
    assert calls == ["E-192"] and _marker_and_result() == before


def test_the_real_checkout_refuses_stub_before_the_unlock(monkeypatch):
    from pipeline import scoring_unlock
    calls = []
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", lambda *a, **k: calls.append(1))
    before = _marker_and_result()
    with pytest.raises(SystemExit, match="--stub runs only inside the dry run's throwaway clone"):
        C.score_cmd(ROOT, str(ROOT / C.SYNTHETIC))
    assert calls == [] and _marker_and_result() == before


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
            assert 0 <= v["mm"]["p10"] <= v["mm"]["p50"] <= v["mm"]["p90"] <= 1
            assert 0 <= v["adu"]["p10"] <= v["adu"]["p90"] <= 1 and 0 <= v["adu"]["p50"] <= 1  # the registered band need not hold the drawn median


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
    monkeypatch.setattr(C, "refresh_history", lambda root: None)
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
    assert {u for c in MODEL["sets"]["first_set"] for a in (0.115, MODEL["thresholds"]["adu"]["acres"]) for u, _ in C.queries(cm, c, a)} == set(seen)


def _repo(path: Path, bare: bool = False, origin: str | None = None) -> Path:
    import subprocess
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", *(["--bare"] if bare else []), str(path)], check=True)
    if origin:
        subprocess.run(["git", "-C", str(path), "remote", "add", "origin", origin], check=True)
    return path


def test_stub_origin_problem_accepts_only_the_dry_runs_bare_repository(tmp_path, monkeypatch):
    import shutil
    import tempfile
    # D-438: the temporary folder is pinned to one inside tmp_path, so the "outside" case below is outside it wherever the
    # checkout sits (a clone made inside the system temporary folder used to put ROOT/outputs inside it too).
    (tmp_path / "t").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "t"))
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
    outside = tmp_path / "elsewhere" / "e192-dry-run-x"
    bare_out = _repo(outside / "remote.git", bare=True)
    assert "is not the dry run's bare repository" in C.stub_origin_problem(_repo(tmp_path / "e", origin=str(bare_out)))


def _model(n: int = 10, p10: float = 0.4, p90: float = 0.6, central: float = 0.5) -> dict:
    r = {"p10": p10, "p50": central, "p90": p90}
    return {"sets": {"first_set": {f"27{2 * i + 1:03d}": {"density_class": "rural", "central": central, "central_adu": central, "adu": r, "mm": r} for i in range(n)}}}


def _rows(model: dict, shares: list[float], den: int = 1_000_000) -> dict:
    return {c: {t: {"usable": den, "at_least": round(den * sh)} for t in S.THRESHOLDS} for c, sh in zip(model["sets"]["first_set"], shares)}


def test_scorer_coverage_boundary_at_0_6():
    m = _model()
    at = S.score(_rows(m, [0.5] * 6 + [0.9] * 4), m)
    assert at["thresholds"]["mm"]["components"]["F2_coverage"]["result"] == S.PASS  # exactly 0.6 passes
    below = S.score(_rows(m, [0.5] * 5 + [0.9] * 5), m)
    assert below["thresholds"]["mm"]["components"]["F2_coverage"]["result"] == S.FAIL


def test_scorer_log_ratio_boundary_gates_on_unrounded_values():
    m = _model(p10=0.0, p90=1.0)
    ok = S.score(_rows(m, [0.5 * math.exp(0.1499)] * 10), m)
    assert ok["thresholds"]["mm"]["components"]["F2_log_ratio"]["result"] == S.PASS
    over = S.score(_rows(m, [0.5 * math.exp(0.15004)] * 10), m)
    comp = over["thresholds"]["mm"]["components"]["F2_log_ratio"]
    assert comp["value"] == 0.15 and comp["result"] == S.FAIL  # displays as 0.15, gates on 0.15004


def test_scorer_zero_floor_counts_a_zero_share_far_below():
    m = _model(p10=0.0, p90=1.0)
    r = S.score(_rows(m, [0.0] * 10), m)
    comp = r["thresholds"]["mm"]["components"]
    assert comp["F2_n"]["value"] == 10 and comp["F2_coverage"]["result"] == S.PASS  # a zero share is kept (inside [0, 1])
    assert comp["F2_log_ratio"]["value"] == round(math.log(S.ZERO_FLOOR / 0.5), 4) and comp["F2_log_ratio"]["result"] == S.FAIL


def test_scorer_drops_a_count_outside_zero_to_usable():
    m = _model()
    rows = _rows(m, [0.5] * 10)
    first = next(iter(rows))
    rows[first]["mm"] = {"usable": 1000, "at_least": 1001}
    r = S.score(rows, m)
    assert any("outside [0, usable]" in x and x.startswith(first) for x in r["dropped"]["mm"])
    assert r["thresholds"]["mm"]["components"]["F2_n"]["value"] == 9


def test_long_clause_goes_as_post_and_is_still_count_only():
    nc = C.synthetic_nc_code_map(MODEL)
    county = next(iter(nc["county_values"]))
    for url, body in C.queries(nc, county, 0.115):
        assert body is not None and url.endswith("/query") and "?" not in url
        C.assert_count_only(url, body)
    with pytest.raises(SystemExit):
        C.assert_count_only(nc["layer"] + "/query", b"where=1%3D1&outFields=ownname&f=json")
    with pytest.raises(SystemExit):
        C.assert_count_only(nc["layer"] + "/query?f=json", b"where=1%3D1&returnCountOnly=true&f=json")


def test_retry_identical_request_on_5xx_and_timeout_then_drop(tmp_path):
    import urllib.error
    calls = []

    def flaky(req):
        calls.append(req)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req[0], 503, "busy", {}, None)
        if len(calls) == 2:
            raise TimeoutError("timed out")
        return b'{"count": 7}'
    m = {"thresholds": MODEL["thresholds"], "sets": {"first_set": {k: v for k, v in list(MODEL["sets"]["first_set"].items())[:1]}}}
    out = C.run_counts(flaky, C.synthetic_code_maps(MODEL), m, tmp_path / "log.json")
    assert calls[0] == calls[1] == calls[2]
    first = list(out["counts"].values())[0]["adu"]
    assert first["usable"] == 7 and [q["try"] for q in out["queries"][:3]] == [1, 2, 3]
    calls.clear()

    def down(req):
        calls.append(req)
        raise urllib.error.HTTPError(req[0], 502, "bad gateway", {}, None)
    out = C.run_counts(down, C.synthetic_code_maps(MODEL), m, tmp_path / "log2.json")
    assert list(out["counts"].values())[0]["adu"]["usable"] is None and len(calls) == 4 * C.TRIES
    calls.clear()

    def bad_request(req):
        calls.append(req)
        raise urllib.error.HTTPError(req[0], 400, "bad request", {}, None)
    C.run_counts(bad_request, C.synthetic_code_maps(MODEL), m, tmp_path / "log3.json")
    assert len(calls) == 4  # a 4xx is not retried


def test_query_log_is_written_on_a_hard_stop(tmp_path):
    from pipeline.bandwidth import BandwidthStop
    n = []

    def stop_on_third(req):
        n.append(1)
        if len(n) == 3:
            raise BandwidthStop("cap")
        return b'{"count": 5}'
    with pytest.raises(BandwidthStop):
        C.run_counts(stop_on_third, C.synthetic_code_maps(MODEL), MODEL, tmp_path / "log.json")
    log = json.loads((tmp_path / "log.json").read_text())
    assert log["stopped"].startswith("BandwidthStop") and len(log["queries"]) == 3 and "hard stop" in log["queries"][-1]["error"]


def test_real_fetch_checks_the_scoring_unlock_before_every_request(monkeypatch):
    from pipeline import http, scoring_unlock
    order = []

    def unlock(*a, **k):
        order.append("unlock")
        raise _Called()
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", unlock)
    monkeypatch.setattr(http, "open_url", lambda *a, **k: order.append("open"))
    cm = C.synthetic_code_maps(MODEL)["states"]["MN"]
    with pytest.raises(_Called):
        C.real_fetcher(ROOT)(C.queries(cm, next(iter(cm["county_values"])), 0.115)[0])
    assert order == ["unlock"]


def test_county_code_distinct_read_shape():
    for st, field in (("MN", "co_code"), ("NC", "stcntyfips")):
        url = C.values_url(st, field)
        C.assert_values_only(url, st)
        assert f"outFields={field}" in url and "returnDistinctValues=true" in url and "returnGeometry=false" in url


# On the scoring branch (e192/score, cut from phase3/cross-validation with E-192's files only, D-394) the model code
# that tools/f2_model_ranges.ts imports (model/src/lotFit.ts, f5 lever F) is not present: the ranges are carried as
# committed inputs with their SHA-256, and the model-side tests run on f5/e192-register.
NO_MODEL_SIDE = not (ROOT / "model/src/lotFit.ts").exists()


def _node(*args: str):
    import subprocess
    return subprocess.run(["node", "tools/f2_model_ranges.ts", *args], cwd=ROOT, capture_output=True, text=True)


@pytest.mark.skipif(NO_MODEL_SIDE, reason="model side runs on f5/e192-register (D-394 scoring branch)")
def test_development_mode_never_writes_the_evidence_file():
    before = (ROOT / C.MODEL).read_bytes()
    r = _node("--dev", "--draws", "20", "--out", C.MODEL)
    assert r.returncode != 0 and "development mode writes only" in r.stderr
    assert (ROOT / C.MODEL).read_bytes() == before


@pytest.mark.skipif(NO_MODEL_SIDE, reason="model side runs on f5/e192-register (D-394 scoring branch)")
def test_registered_mode_refuses_a_truth_row_county(tmp_path):
    truth = sorted({r["geoid"] for r in json.loads((ROOT / "validation/eligible_lots_truth.json").read_text())["rows"]})
    reg = {"test_set": {"first_set": {"states": {"X": {"counties": [truth[0]]}}}, "second_set": {"states": {}}}}
    (tmp_path / "reg.json").write_text(json.dumps(reg))
    before = (ROOT / C.MODEL).read_bytes()
    r = _node("--registration", str(tmp_path / "reg.json"), "--draws", "20")
    assert r.returncode != 0 and "has a truth row" in r.stderr
    assert (ROOT / C.MODEL).read_bytes() == before
    r2 = _node("--registration", str(tmp_path / "reg.json"), "--draws", "20", "--out", "validation/accuracy/e192/dev_ranges.json")
    assert r2.returncode != 0 and "registered mode writes only" in r2.stderr


def test_development_ranges_cover_truth_counties_on_both_bases():
    dev = json.loads((ROOT / "validation/accuracy/e192/dev_ranges.json").read_text())
    assert dev["mode"] == "development" and set(dev["sets"]) == {"development"}
    for v in dev["sets"]["development"].values():
        assert 0 <= v["mm"]["p10"] <= v["mm"]["p50"] <= v["mm"]["p90"] <= 1
        assert 0 <= v["adu"]["p10"] <= v["adu"]["p90"] <= 1
        assert v["central_adu"] <= v["central"]



def _one_county_model():
    return {"thresholds": MODEL["thresholds"], "sets": {"first_set": {k: v for k, v in list(MODEL["sets"]["first_set"].items())[:1]}}}


@pytest.mark.parametrize("first", ["not json", "error500", "reset", "incomplete"])
def test_retryable_answers_are_retried_with_the_identical_request(first, tmp_path):
    class IncompleteRead(Exception):  # stands for http.client.IncompleteRead (matched by name)
        pass
    calls = []

    def fetch(req):
        calls.append(req)
        if len(calls) == 1:
            if first == "not json":
                return b"<html>busy</html>"
            if first == "error500":
                return b'{"error": {"code": 500, "message": "busy"}}'
            if first == "reset":
                raise ConnectionResetError("reset by peer")
            raise IncompleteRead("short read")
        return b'{"count": 9}'
    out = C.run_counts(fetch, C.synthetic_code_maps(MODEL), _one_county_model(), tmp_path / "log.json")
    assert calls[0] == calls[1] and list(out["counts"].values())[0]["adu"]["usable"] == 9
    assert out["queries"][0]["retry"] is True and out["queries"][1]["try"] == 2


def test_in_body_error_below_500_is_not_retried(tmp_path):
    calls = []

    def fetch(req):
        calls.append(req)
        return b'{"error": {"code": 400, "message": "bad where"}}'
    out = C.run_counts(fetch, C.synthetic_code_maps(MODEL), _one_county_model(), tmp_path / "log.json")
    assert len(calls) == 4 and list(out["counts"].values())[0]["adu"]["usable"] is None


def test_scoring_refused_mid_run_is_a_hard_stop(tmp_path):
    from pipeline.scoring_unlock import ScoringRefused

    def fetch(req):
        raise ScoringRefused("unlock no longer valid")
    with pytest.raises(ScoringRefused):
        C.run_counts(fetch, C.synthetic_code_maps(MODEL), _one_county_model(), tmp_path / "log.json")
    assert json.loads((tmp_path / "log.json").read_text())["stopped"].startswith("ScoringRefused")


def test_a_stop_after_the_marker_commits_the_partial_log_and_a_stopped_result(tmp_path, monkeypatch):
    from pipeline import scoring_unlock
    from pipeline.bandwidth import BandwidthStop
    (tmp_path / C.CODE_MAPS).parent.mkdir(parents=True)
    (tmp_path / C.CODE_MAPS).write_text(json.dumps(C.synthetic_code_maps(MODEL)))
    (tmp_path / C.MODEL).write_text(json.dumps(MODEL))
    monkeypatch.setenv("GLASSBOX_ARCHIVE", "0")
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", lambda *a, **k: {"stub": True})
    monkeypatch.setattr(C, "refresh_history", lambda root: None)
    monkeypatch.setattr(C, "access_precheck", lambda cm, m: ["ok"])
    commits = []
    monkeypatch.setattr(C, "commit_push", lambda root, files, msg: commits.append((files, msg)) or "0" * 40)
    n = []

    def fetch(req):
        n.append(1)
        if len(n) == 2:
            raise BandwidthStop("per-run cap")
        return b'{"count": 3}'
    monkeypatch.setattr(C, "real_fetcher", lambda root: fetch)
    with pytest.raises(BandwidthStop):
        C.score_cmd(tmp_path, None)
    assert [c[0] for c in commits] == [[C.STARTED], [C.RESULT, C.QUERY_LOG]] and "stopped after the start marker" in commits[1][1]
    res = json.loads((tmp_path / C.RESULT).read_text())
    log = json.loads((tmp_path / C.QUERY_LOG).read_text())
    assert res["stopped"].startswith("BandwidthStop") and res["readings"] is None and len(log["queries"]) == 2


def test_a_crashed_run_is_refused_by_the_marker_check(tmp_path, monkeypatch):
    import subprocess
    from pipeline import scoring_unlock
    bare, work = tmp_path / "remote.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", str(work)], check=True)
    for k, v in (("user.name", "t"), ("user.email", "t" + "@" + "example.org"), ("core.hooksPath", "/dev/null")):
        subprocess.run(["git", "-C", str(work), "config", k, v], check=True)
    (work / C.STARTED).parent.mkdir(parents=True)
    (work / C.STARTED).write_text("{}")
    subprocess.run(["git", "-C", str(work), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(work), "commit", "-q", "-m", "crashed run: marker only"], check=True)
    subprocess.run(["git", "-C", str(work), "remote", "add", "origin", str(bare)], check=True)
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", lambda *a, **k: {"stub": True})
    with pytest.raises(SystemExit, match="scored once"):
        C.score_cmd(work, None)


def test_precheck_runs_the_bandwidth_gate_before_anything_is_written(monkeypatch):
    from pipeline import bandwidth, source_access
    gated = []

    class M:
        def gate(self, url, src):
            gated.append(url)
            raise bandwidth.BandwidthStop("budget")
    monkeypatch.setattr(source_access, "check", lambda url: "basis")
    monkeypatch.setattr(bandwidth, "meter", lambda: M())
    with pytest.raises(bandwidth.BandwidthStop):
        C.access_precheck(C.synthetic_code_maps(MODEL), MODEL)
    assert len(gated) == 1


def test_scorer_refuses_a_model_range_without_central_adu():
    m = _model()
    for v in m["sets"]["first_set"].values():
        del v["central_adu"]
    with pytest.raises(ValueError, match="central_adu"):
        S.score(_rows(m, [0.5] * 10), m)


def test_stub_requests_use_the_layers_five_digit_county_codes():
    cm = C.synthetic_code_maps(MODEL)["states"]["MN"]
    syn = json.loads((ROOT / C.SYNTHETIC).read_text())
    assert all(v == k and len(v) == 5 for k, v in cm["county_values"].items())
    assert all(len(k) == 5 for k in syn["by_county_value"])


@pytest.mark.parametrize("name", ["model_ranges", "dev_ranges"])
def test_adu_range_carries_both_within_bin_forms_and_central_keeps_log_uniform(name):
    """D-391: per draw the ADU ratio is drawn between its log-uniform and uniform within-bin values. Every county's
    draws span both forms' values at its median room share, and central_adu is the log-uniform value."""
    d = json.loads((ROOT / f"validation/accuracy/e192/{name}.json").read_text())
    rb = d["thresholds"]["adu"]["ratio_by_form"]
    for cls, r in rb.items():
        assert r["log-uniform"] != r["uniform"]
    inside80 = n = 0
    for s in d["sets"].values():
        for v in s.values():
            r = rb[v["density_class"]]
            forms = [min(1.0, v["mm"]["p50"] * r[k]) for k in ("log-uniform", "uniform")]
            assert all(v["adu_draw_bounds"]["min"] - 1e-4 <= x <= v["adu_draw_bounds"]["max"] + 1e-4 for x in forms)
            assert abs(v["central_adu"] - min(1.0, v["central"] * r["log-uniform"])) <= 2e-4
            n += 1
            inside80 += all(v["adu"]["p10"] - 1e-4 <= x <= v["adu"]["p90"] + 1e-4 for x in forms)
    print(f"{name}: both forms inside the 80% range in {inside80} of {n} counties")


WIDTH = json.loads((ROOT / "validation/accuracy/e192/width_calibration.json").read_text())


def _width_tool():
    spec = __import__("importlib.util").util.spec_from_file_location("w", ROOT / "tools/f2_width_calibration.py")
    w = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(w)
    return w


@pytest.mark.parametrize("name", ["model_ranges", "dev_ranges"])
def test_adu_band_is_exactly_the_calibration_tools_band(name):
    """The ranges' ADU band is the registered formula, computed by the same band function the calibration uses
    (tools/f2_width_calibration.py band), for every county; no clamp."""
    w = _width_tool()
    d = json.loads((ROOT / f"validation/accuracy/e192/{name}.json").read_text())
    k = WIDTH["k"]
    assert d["adu_width"]["k"] == k and d["adu_width"]["calibration"] == "validation/accuracy/e192/width_calibration.json"
    for s in d["sets"].values():
        for v in s.values():
            c, u = v["central_adu"], v["adu_unwidened"]
            lo, hi = w.band(c, u["p10"], u["p90"], k)
            assert (round(lo, 4), round(hi, 4)) == (v["adu"]["p10"], v["adu"]["p90"])
            assert (lo, hi) == (c * (u["p10"] / c) ** k, min(1.0, c * (u["p90"] / c) ** k))  # the pure formula
            assert v["adu"]["p50"] == u["p50"]


def test_widened_dev_ranges_cover_at_least_0_80_of_the_development_reading():
    dev = json.loads((ROOT / "validation/accuracy/e192/dev_ranges.json").read_text())["sets"]["development"]
    measured = json.loads((ROOT / "validation/accuracy/e192/dev_reading.json").read_text())["measured"]
    inside = [dev[g]["adu"]["p10"] <= m["adu"] <= dev[g]["adu"]["p90"] for g, m in measured.items()]
    assert len(inside) == 221 and sum(inside) / len(inside) >= 0.80


def test_k_reproduces_from_the_calibration_rule():
    spec = __import__("importlib.util").util.spec_from_file_location("w", ROOT / "tools/f2_width_calibration.py")
    w = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(w)
    dev = json.loads((ROOT / "validation/accuracy/e192/dev_ranges.json").read_text())["sets"]["development"]
    measured = json.loads((ROOT / "validation/accuracy/e192/dev_reading.json").read_text())["measured"]
    rows = [(m["adu"], dev[g]["central_adu"], dev[g]["adu_unwidened"]["p10"], dev[g]["adu_unwidened"]["p90"]) for g, m in sorted(measured.items())]
    k = next(round(i * 0.01, 2) for i in range(1, 501) if w.coverage(rows, i * 0.01) >= 0.80)
    assert k == WIDTH["k"]


def test_the_0115_acre_range_is_not_widened():
    import subprocess
    ref = "d237d0417d044c8d7c866bed683b150d0f707664"
    if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{ref}^{{commit}}"], capture_output=True).returncode:
        pytest.skip(f"commit {ref} (the unwidened ranges) is not in this checkout")
    before = json.loads(subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:validation/accuracy/e192/model_ranges.json"],
                                       capture_output=True, text=True, check=True).stdout)
    for set_name, s in MODEL["sets"].items():
        for g, v in s.items():
            assert v["mm"] == before["sets"][set_name][g]["mm"] and v["central"] == before["sets"][set_name][g]["central"]
            assert v["central_adu"] == before["sets"][set_name][g]["central_adu"]


@pytest.mark.skipif(not (ROOT / "pipeline/funnel_geo.py").exists(), reason="the funnel (f5 lane U/F) is not on the scoring branch; it runs on f5/e192-register")
def test_the_funnel_reads_the_same_k():
    from pipeline import funnel_geo
    assert funnel_geo.ADU_WIDTH == ROOT / "validation/accuracy/e192/width_calibration.json"
    assert json.loads(funnel_geo.ADU_WIDTH.read_text())["k"] == MODEL["adu_width"]["k"] == WIDTH["k"]


def test_429_is_retried_after_retry_after_and_stops_the_run_when_tries_run_out(tmp_path):
    import urllib.error
    calls, slept = [], []

    def busy_then_ok(req):
        calls.append(req)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req[0], 429, "too many", {"Retry-After": "7"}, None)
        return b'{"count": 4}'
    out = C.run_counts(busy_then_ok, C.synthetic_code_maps(MODEL), _one_county_model(), tmp_path / "a.json", sleep=slept.append)
    assert calls[0] == calls[1] and slept == [7.0] and out["queries"][0]["retry_after_s"] == 7.0
    calls.clear(); slept.clear()

    def always_429(req):
        calls.append(req)
        raise urllib.error.HTTPError(req[0], 429, "too many", {"Retry-After": "9999"}, None)
    with pytest.raises(C.RateLimited):
        C.run_counts(always_429, C.synthetic_code_maps(MODEL), _one_county_model(), tmp_path / "b.json", sleep=slept.append)
    assert len(calls) == C.TRIES and slept == [C.RETRY_AFTER_CAP] * (C.TRIES - 1)
    assert json.loads((tmp_path / "b.json").read_text())["stopped"].startswith("RateLimited")


def test_a_scorer_error_after_the_counts_still_commits_the_log_and_a_stopped_result(tmp_path, monkeypatch):
    from pipeline import scoring_unlock
    (tmp_path / C.CODE_MAPS).parent.mkdir(parents=True)
    (tmp_path / C.CODE_MAPS).write_text(json.dumps(C.synthetic_code_maps(MODEL)))
    (tmp_path / C.MODEL).write_text(json.dumps(_one_county_model() | {"thresholds": MODEL["thresholds"]}))
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools/f2_score.py").write_text("def score(counts, model):\n    raise ValueError('scorer broke')\n")
    monkeypatch.setenv("GLASSBOX_ARCHIVE", "0")
    monkeypatch.setattr(scoring_unlock, "require_scoring_unlock", lambda *a, **k: {"stub": True})
    monkeypatch.setattr(C, "refresh_history", lambda root: None)
    monkeypatch.setattr(C, "access_precheck", lambda cm, m: ["ok"])
    monkeypatch.setattr(C, "real_fetcher", lambda root: (lambda req: b'{"count": 3}'))
    commits = []
    monkeypatch.setattr(C, "commit_push", lambda root, files, msg: commits.append((files, msg)) or "0" * 40)
    with pytest.raises(ValueError, match="scorer broke"):
        C.score_cmd(tmp_path, None)
    assert [c[0] for c in commits] == [[C.STARTED], [C.RESULT, C.QUERY_LOG]]
    assert json.loads((tmp_path / C.RESULT).read_text())["stopped"].startswith("ValueError")
    assert len(json.loads((tmp_path / C.QUERY_LOG).read_text())["queries"]) == 4
