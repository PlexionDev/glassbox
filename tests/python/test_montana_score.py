"""E-201: the Montana forward test's registration, forecast step and scorer (pipeline/montana_score.py).

Everything runs on synthetic data: synthetic run files, synthetic Building Permits Survey state files whose other
states' rows carry poison (a parse of them would raise), and temporary folders. No network call is made (the fetch is
injected), no sealed file is read and no Montana figure exists anywhere in these tests.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from pipeline import montana_score as M
from pipeline import protocol_v2

ROOT = Path(__file__).resolve().parents[2]
REG = json.loads((ROOT / M.REGISTRATION).read_text())


def _lint():
    spec = importlib.util.spec_from_file_location("prereg_lint", ROOT / "tools/prereg_lint.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------------- the registration

def test_registration_names_this_experiment_window_and_date():
    assert REG["experiment"] == M.EXPERIMENT == "E-201"
    assert REG["window"]["years"] == [M.YEARS[0], M.YEARS[-1]] == [2027, 2031]
    assert REG["window"]["scorable_from"] == M.SCORABLE_FROM.isoformat() == "2032-06-01"
    assert REG["scoring"]["unlock"] == M.UNLOCK and REG["scoring"]["result"] == M.RESULT
    assert REG["forecast"]["files"] == {"forecast": M.FORECAST, "lock_record": M.LOCK}
    for ep in REG["holdout"]["episodes"]:
        assert ep["post_years"] == list(M.YEARS)


def test_window_lies_wholly_after_every_published_year():
    """No outcome of the window exists at registration: on the registration date the newest published permit data
    are the 2026 monthly files, so the first scored year is later than the registration year."""
    registered = dt.date.fromisoformat(REG["registered"])
    assert M.YEARS[0] > registered.year
    # the last year's annual file is public only from the first of June of the year after it
    assert M.SCORABLE_FROM == dt.date(M.YEARS[-1] + 1, 6, 1)
    # counted from enforceability (September 2024), not from the statutory date
    assert REG["case"]["enforceable_from"] == "2024-09-03" and REG["case"]["statute_effective_date"] == "2024-01-01"


def test_registration_sha256_is_recorded_beside_it():
    want = M.recorded_registration_sha(ROOT)
    assert want == hashlib.sha256((ROOT / M.REGISTRATION).read_bytes()).hexdigest()
    rows = {r["id"]: r for r in json.loads((ROOT / "validation/experiments.json").read_text())["experiments"]}
    assert rows["E-201"]["registration_sha256"] == want and rows["E-201"]["registration"] == M.REGISTRATION


def test_registration_passes_protocol_v2_and_the_full_guard_lint_but_stays_a_draft_until_gg():
    assert protocol_v2.check_registration(REG) == []
    lint = _lint()
    # G-F completed by amendment 1 (the dry-run commit exists here); still a draft until the independent G-G review
    assert lint.scope(M.REGISTRATION, REG) == "draft" and "not yet cleared for scoring" in REG["status"]
    assert lint.lint_record(REG, lint.git_commit_exists(ROOT)) == []
    assert REG["guards"]["G-F"]["record"] == "validation/accuracy/e201/dry_run.json"


def test_each_law_is_its_own_arm_and_both_measures_are_separate():
    arms = {a["id"]: a["changes"] for a in REG["guards"]["G-B"]["arms"]}
    assert arms == {"no_law_path": [], "with_sb323_duplex": ["C1_sb323_duplex_lever"], "with_sb528_adu": ["C2_sb528_adu_lever"]}
    assert REG["guards"]["G-C"] == {**REG["guards"]["G-C"], "primary_arm": "with_sb323_duplex", "fallback_arm": "no_law_path"}
    assert set(M.ARMS) == set(arms) - {"no_law_path"}


def test_the_lock_record_waits_for_the_product_freeze():
    lock = json.loads((ROOT / M.LOCK).read_text())
    assert lock["status"] == "waiting: locked at the product freeze"
    assert lock["forecast_sha256"] is None and lock["locked_date"] is None
    assert not (ROOT / M.FORECAST).exists() and not (ROOT / M.RESULT).exists()
    assert any("not locked yet" in p for p in M.binding_problems(ROOT))


def test_the_scorer_never_names_a_sealed_path():
    src = (ROOT / "pipeline/montana_score.py").read_text()
    for token in ("locked_test_set", "sealed_county_years", "retrocasts", "fresh_adu", "data/asof", "raw_asof",
                  "partc_parcels", "sealed-cases", "permit-private", "pipeline.sealed", "scenarios.yaml"):
        assert token not in src, token


# ---------------------------------------------------------------------------------------------------- the forecast

def _run(*, sets=(), state="30", years=(2027, 2028, 2029, 2030, 2031), code="c0de", shift=0):
    by = [{"p10": 900, "p50": 1000, "p90": 1200}] * 5
    five = {"p10": 4600, "p50": 5000, "p90": 5900}
    flags = [["state", state]] + ([["set", list(sets)]] if sets else [])
    def arm(add):
        return {"added_by_year": [{"p10": 0, "p50": add, "p90": 2 * add}] * 5,
                "added_five_year_from_years": {"p10": 0, "p50": 5 * add, "p90": 10 * add},
                "with_reform_by_year": [{"p10": 900 + add, "p50": 1000 + add, "p90": 1200 + add}] * 5,
                "with_reform_five_year_from_years": {"p10": 4600 + 5 * add, "p50": 5000 + 5 * add, "p90": 5900 + 5 * add}}
    mm = 40 if sets else 60
    return {
        "run_id": f"run{len(sets)}", "state_fips": state, "forecast_years": list(years),
        "reproduce": {"command": "node cli/run.ts --state 30", "model_code_sha256": code, "panel_flags": json.dumps(flags)},
        "baseline": {"five_year_total": {"p10": 4500 + shift, "p50": 5000, "p90": 6000, "quantiles": {"p05": 4300}}},
        "scenarios": [{"scenario": "adu_benchmark", "increment_vs_baseline": {"five_year_total": {"p10": 5, "p50": 10, "p90": 20}, "by_year": []}},
                      {"scenario": "missing_middle_benchmark", "increment_vs_baseline": {"five_year_total": {"p10": 0, "p50": 5 * mm, "p90": 10 * mm}, "by_year": []}}],
        "yearly_outputs": {"state": {"current_law": {"by_year": by, "five_year_from_years": five},
                                     "scenarios": {"adu_benchmark": arm(2), "missing_middle_benchmark": arm(mm)}}},
    }


def test_build_forecast_pairs_the_runs_and_keeps_each_arm():
    fc = M.build_forecast(_run(), _run(sets=("middle_max_units=2",)))
    assert fc["no_law"]["five_year"] == {"p10": 4600, "p50": 5000, "p90": 5900}
    assert fc["no_law"]["published_five_year"]["p90"] == 6000
    assert fc["with_sb323_duplex"]["with_law_five_year"] == {"p10": 4800, "p50": 5200, "p90": 6100}  # the duplex run's
    assert fc["with_sb528_adu"]["with_law_five_year"] == {"p10": 4610, "p50": 5010, "p90": 5910}  # the production run's
    assert "both" not in json.dumps(sorted(fc))


@pytest.mark.parametrize("prod,dup,why", [
    (dict(), dict(sets=()), "not \\['middle_max_units=2'\\]"),
    (dict(sets=("middle_max_units=2",)), dict(sets=("middle_max_units=2",)), "production run overrides"),
    (dict(), dict(sets=("middle_max_units=2",), shift=1), "not paired"),
    (dict(), dict(sets=("middle_max_units=2",), code="other"), "same model code"),
    (dict(state="33"), dict(sets=("middle_max_units=2",)), "not 30"),
    (dict(years=(2026, 2027, 2028, 2029, 2030)), dict(sets=("middle_max_units=2",)), "reports"),
])
def test_build_forecast_refuses_unpaired_or_wrong_runs(prod, dup, why):
    with pytest.raises(M.Refused, match=why):
        M.build_forecast(_run(**prod), _run(**dup))


def test_the_lock_record_binds_the_forecast_file_and_the_registration():
    fc = M.build_forecast(_run(), _run(sets=("middle_max_units=2",)))
    body = (json.dumps(fc, indent=1) + "\n").encode()
    rec = M.lock_record(body, fc, registration_sha256="r" * 64, freeze_tag="freeze-x", freeze_commit="f" * 40,
                        locked_utc="2026-12-14T12:00:00Z")
    assert rec["forecast_sha256"] == hashlib.sha256(body).hexdigest() and rec["registration_sha256"] == "r" * 64
    assert rec["status"] == "locked at the product freeze" and rec["locked_date"] == "2026-12-14"
    assert rec["primary_with_law_five_year"] == {"p10": 4800, "p50": 5200, "p90": 6100}


# ------------------------------------------------------------------------------------------------------ the outcome

def _row(state: str, units: int, poison: bool = False) -> str:
    """One annual state row: date, FIPS state, region, division, name, then 12 imputed and 12 reported-only measures
    (buildings, units, value for 1, 2, 3 and 4, 5 or more). A poisoned row raises if its measures are parsed."""
    if poison:
        return f"202701,{state},4,8,Poison,{','.join(['x'] * 24)}"
    imp = [units, units, 1, 2, 4, 1, 1, 3, 1, 1, 10, 1]  # 1-unit units = units; 2-unit 4; 3 and 4: 3; 5 or more: 10
    rep = [v - 1 if i % 3 == 1 else v for i, v in enumerate(imp)]
    return f"202701,{state},4,8,Somewhere,{','.join(map(str, imp + rep))}"


def _file(mt_units: int | None) -> bytes:
    rows = ["Survey,FIPS,Region,Division,State,1-unit,,,2-units,,,3-4 units,,,5+ units", "Date,State,,,Name,Bldgs,Units,Value"]
    rows += [_row("16", 0, poison=True), _row("29", 0, poison=True)]
    if mt_units is not None:
        rows.append(_row("30", mt_units))
    rows += [_row("31", 0, poison=True), _row("56", 0, poison=True)]
    return ("\n".join(rows) + "\n").encode("latin-1")


def test_parse_reads_only_the_montana_row():
    r = M.parse_state_row(_file(100).decode("latin-1"))
    assert r["units"] == 100 + 4 + 3 + 10 and r["units_2"] == 4 and r["rep_units"] == 99 + 3 + 2 + 9
    assert M.parse_state_row(_file(None).decode("latin-1")) is None


def _fc():
    return M.build_forecast(_run(), _run(sets=("middle_max_units=2",)))


def _actual(total: int) -> dict:
    per = total // 5
    return {y: {"units": per + (total - 5 * per if y == 2031 else 0), "units_1": per, "units_2": 0, "units_34": 0, "units_5p": 0,
                "rep_units": per} for y in M.YEARS}


@pytest.mark.parametrize("total,word,m2", [
    (5100, "PASS", "PASS"),  # inside 4800..6100 and above the no-law median 5000; inside the published 4500..6000
    (6050, "PASS", "FAIL"),  # inside the duplex arm's range, above the published no-law range: separate verdicts
    (4900, "INSUFFICIENT EVIDENCE", "PASS"),  # inside the with-law range, not above the no-law median
    (5000, "INSUFFICIENT EVIDENCE", "PASS"),  # equal to the median is not above it
    (4700, "FAIL", "PASS"),  # below the with-law range
    (6120, "INSUFFICIENT EVIDENCE", "FAIL"),  # above W90 6100, at U = 6100 + 20 (the ADU arm's added-homes P90)
    (6121, "FAIL", "FAIL"),  # above U
    (6200, "FAIL", "FAIL"),  # above both
])
def test_the_registered_pass_bars(total, word, m2):
    r = M.evaluate(_fc(), _actual(total))
    assert r["actual"] == total and r["result"] == word == r["M1_primary"]["result"]
    assert r["M2_state_baseline"]["result"] == m2
    assert r["M1_primary"]["log_ratio_actual_to_no_law_median"] == round(__import__("math").log((total + 1) / 5001), 4)


def test_the_upper_bound_is_the_duplex_p90_plus_the_adu_added_p90():
    r = M.evaluate(_fc(), _actual(6110))["M1_primary"]
    assert r["upper_bound"] == 6100 + 20 and r["upper_bound_parts"] == {"with_law_p90": 6100, "adu_added_p90": 20}
    assert r["result"] == "INSUFFICIENT EVIDENCE" and "not modelled together" in r["why"]


def test_no_direction_to_test_when_the_lever_adds_nothing():
    fc = _fc()
    fc["with_sb323_duplex"]["added_five_year"]["p50"] = 0
    assert M.evaluate(fc, _actual(5100))["result"] == "INSUFFICIENT EVIDENCE"


def test_per_year_readings_and_the_ga_flag():
    act = _actual(5100)
    act[2027]["units"] = 2000  # one year far above its by-year ranges
    act[2028]["units"] = 20
    r = M.evaluate(_fc(), act)
    years = {b["year"]: b for b in r["guards"]["G-A"]["by_year"]}
    assert years[2027]["with_law_log_distance_outside_80"] > 0 and years[2029]["with_law_log_distance_outside_80"] == 0
    assert r["guards"]["G-A"]["years_outside"] == [2027, 2028]


def test_a_missing_year_is_not_scored():
    act = _actual(5100)
    del act[2030]
    with pytest.raises(ValueError, match="2030"):
        M.evaluate(_fc(), act)


# --------------------------------------------------------------------------------------------------------- the score

def _git(root, *a):
    subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, text=True)


@pytest.fixture
def locked(tmp_path, monkeypatch):
    """A folder holding the registration (a copy), its SHA-256 record, a locked synthetic forecast and its lock."""
    root = tmp_path / "repo"
    (root / "validation/registrations").mkdir(parents=True)
    (root / "validation/accuracy/e201").mkdir(parents=True)
    (root / M.REGISTRATION).write_bytes((ROOT / M.REGISTRATION).read_bytes())
    rsha = hashlib.sha256((root / M.REGISTRATION).read_bytes()).hexdigest()
    (root / M.REGISTRATION_SHA).write_text(f"{rsha}  {M.REGISTRATION}\n")
    body = (json.dumps(_fc(), indent=1) + "\n").encode()
    (root / M.FORECAST).write_bytes(body)
    (root / M.LOCK).write_text(json.dumps(M.lock_record(body, _fc(), registration_sha256=rsha, freeze_tag="t", freeze_commit="f" * 40,
                                                       locked_utc="2026-12-14T00:00:00Z")))
    _git(root, "init", "-q")
    # score() turns the release archive off in the process environment; monkeypatch restores it after each test
    monkeypatch.setenv("GLASSBOX_ARCHIVE", "1")
    return root


class _Fetch:
    def __init__(self, units=1000):
        self.urls, self.units = [], units

    def __call__(self, url):
        self.urls.append(url)
        return _file(self.units)


def _ok_unlock(*a, **k):
    return {"experiment": M.EXPERIMENT, "fixture": True}


def test_score_calls_the_unlock_first_and_reads_nothing_when_it_refuses(locked, monkeypatch):
    calls = []
    def refuse(unlock, **k):
        calls.append((unlock, k))
        raise PermissionError("E-201 scoring refused: fixture")
    fetch = _Fetch()
    monkeypatch.setattr(M, "binding_problems", lambda root=None: pytest.fail("a binding check ran before the unlock"))
    with pytest.raises(PermissionError, match="fixture"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=fetch, unlock=refuse)
    assert calls == [(M.UNLOCK, {"experiment": "E-201", "allowed_after": M.ALLOWED_AFTER, "root": locked})]
    assert fetch.urls == [] and not (locked / M.RESULT).exists()


def test_score_refuses_before_the_scorable_date(locked):
    fetch = _Fetch()
    with pytest.raises(M.Refused, match="2032-06-01"):
        M.score(locked, today=dt.date(2032, 5, 31), fetch=fetch, unlock=_ok_unlock)
    assert fetch.urls == []


def test_score_refuses_an_unlocked_forecast_or_a_changed_file(locked):
    (locked / M.FORECAST).write_text("{}\n")
    fetch = _Fetch()
    with pytest.raises(M.Refused, match="not the locked fingerprint"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=fetch, unlock=_ok_unlock)
    (locked / M.REGISTRATION).write_text("{}\n")
    with pytest.raises(M.Refused, match="not the value recorded"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=fetch, unlock=_ok_unlock)
    assert fetch.urls == []


def test_score_fetches_through_the_guard_scores_once_and_never_again(locked, monkeypatch):
    from pipeline import source_access
    checked = []
    monkeypatch.setattr(source_access, "check", lambda url: checked.append(url) or "fixture")
    fetch = _Fetch(units=1000)  # 1,017 a year, 5,085 over five years
    res = M.score(locked, today=dt.date(2032, 7, 1), fetch=fetch, unlock=_ok_unlock)
    want = [M.BPS_STATE.format(year=y) for y in M.YEARS]
    assert fetch.urls == checked == want
    assert res["readings"]["actual"] == 5 * 1017 and res["readings"]["result"] == "PASS"
    assert [d["montana_row"] for d in res["downloads"]] == [True] * 5 and res["release_archive"].startswith("off")
    assert json.loads((locked / M.RESULT).read_text())["readings"]["result"] == "PASS"
    with pytest.raises(M.Refused, match="scored once"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=_Fetch(), unlock=_ok_unlock)


def test_a_file_without_the_montana_row_or_a_refusal_page_stops_the_score(locked, monkeypatch):
    from pipeline import source_access
    monkeypatch.setattr(source_access, "check", lambda url: "fixture")
    with pytest.raises(M.Refused, match="no Montana row"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=_Fetch(units=None), unlock=_ok_unlock)
    with pytest.raises(M.Refused, match="refusal page"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=lambda url: b"<!DOCTYPE html><html>403</html>", unlock=_ok_unlock)
    assert not (locked / M.RESULT).exists()
