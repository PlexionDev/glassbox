"""E-201: the Montana forward test's registration, forecast step and scorer (pipeline/montana_score.py).

Everything runs on synthetic data: synthetic run files, synthetic Building Permits Survey state files whose other
states' rows carry poison (a parse of them would raise), and temporary folders. No network call is made (the fetch is
injected), no sealed file is read and no Montana figure exists anywhere in these tests.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import os
import subprocess
import urllib.error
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


def test_registration_passes_protocol_v2_and_the_full_guard_lint_and_is_no_longer_a_draft():
    assert protocol_v2.check_registration(REG) == []
    lint = _lint()
    # amendment 2 (D-495) lifts the draft after the pre-lock review; G-F redone on the fixed scorer
    assert lint.scope(M.REGISTRATION, REG) != "draft" and REG["status"].startswith("REGISTERED")
    assert lint.lint_record(REG, lint.git_commit_exists(ROOT)) == []
    assert REG["guards"]["G-F"]["record"] == "validation/accuracy/e201/dry_run.json"
    assert REG["forecast"]["latest_lock_date"] == M.LATEST_LOCK.isoformat()
    assert "D-4xx" not in json.dumps(REG) and "completed later by amendment" not in json.dumps(REG)
    assert len(REG["measures"]["M1_primary"]["check_order"]) >= 6
    assert (ROOT / "validation/registrations/e201_registration.sha256").read_text().split()[0] == M.sha(ROOT / M.REGISTRATION)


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

def _run(*, sets=(), state="30", years=(2027, 2028, 2029, 2030, 2031), code="c0de", shift=0, mm=None, adu90=20):
    by = [{"p10": 900, "p50": 1000, "p90": 1200}] * 5
    five = {"p10": 4600, "p50": 5000, "p90": 5900}
    flags = [["state", state]] + ([["set", list(sets)]] if sets else [])
    def arm(add):
        return {"added_by_year": [{"p10": 0, "p50": add, "p90": 2 * add}] * 5,
                "added_five_year_from_years": {"p10": 0, "p50": 5 * add, "p90": 10 * add},
                "with_reform_by_year": [{"p10": 900 + add, "p50": 1000 + add, "p90": 1200 + add}] * 5,
                "with_reform_five_year_from_years": {"p10": 4600 + 5 * add, "p50": 5000 + 5 * add, "p90": 5900 + 5 * add}}
    mm = (40 if sets else 60) if mm is None else mm
    return {
        "run_id": f"run{len(sets)}", "state_fips": state, "forecast_years": list(years),
        "reproduce": {"command": "node cli/run.ts --state 30", "model_code_sha256": code, "panel_flags": json.dumps(flags)},
        "baseline": {"five_year_total": {"p10": 4500 + shift, "p50": 5000, "p90": 6000, "quantiles": {"p05": 4300}}},
        "scenarios": [{"scenario": "adu_benchmark", "increment_vs_baseline": {"five_year_total": {"p10": 5, "p50": 10, "p90": adu90}, "by_year": []}},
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
    (dict(adu90=-1), dict(sets=("middle_max_units=2",)), "negative"),
])
def test_build_forecast_refuses_unpaired_or_wrong_runs(prod, dup, why):
    with pytest.raises(M.Refused, match=why):
        M.build_forecast(_run(**prod), _run(**dup))


def test_build_forecast_refuses_a_quantile_that_is_not_a_whole_number():
    d = _run(sets=("middle_max_units=2",))
    d["yearly_outputs"]["state"]["scenarios"]["missing_middle_benchmark"]["with_reform_five_year_from_years"]["p90"] = 6100.5
    with pytest.raises(M.Refused, match="not a whole number"):
        M.build_forecast(_run(), d)


def test_model_code_hash_matches_the_run_files_rule_at_head():
    """cli/run.ts: SHA-256 over model/src/*.ts sorted, first 16 hex; the same from the tree and from git."""
    assert M.model_code_hash(ROOT) == M.model_code_hash(ROOT, "HEAD") and len(M.model_code_hash(ROOT)) == 16


# ------------------------------------------------------------------------------------------------------ the outcome

HEADER = ("Survey,FIPS,Region,Division,State,1-unit,,,2-units,,,3-4 units,,,5+ units,,,1-unit rep,,,2-units rep,,,3-4 units rep,,,5+ units rep,,\n"
          "Date,State,Code,Code,Name," + ",".join(["Bldgs,Units,Value"] * 8) + "\n\n")


def _row(state: str, units: int, poison: bool = False, year: int = 2027, name: str = "Montana") -> str:
    """One annual state row: survey year, FIPS state, region, division, name, then 12 imputed and 12 reported-only
    measures (buildings, units, value for 1, 2, 3 and 4, 5 or more). A poisoned row raises if its measures are parsed."""
    if poison:
        return f"{year},{state},4,8,Poison,{','.join(['x'] * 24)}"
    imp = [units, units, 1, 2, 4, 1, 1, 3, 1, 1, 10, 1]  # 1-unit units = units; 2-unit 4; 3 and 4: 3; 5 or more: 10
    rep = [v - 1 if i % 3 == 1 else v for i, v in enumerate(imp)]
    return f"{year},{state},4,8,{name},{','.join(map(str, imp + rep))}"


def _file(mt_units: int | None, year: int = 2027, header: str = HEADER, **kw) -> bytes:
    rows = [_row("16", 0, poison=True, year=year), _row("29", 0, poison=True, year=year)]
    if mt_units is not None:
        rows.append(_row("30", mt_units, year=year, **kw))
    rows += [_row("31", 0, poison=True, year=year), _row("56", 0, poison=True, year=year)]
    return (header + "\n".join(rows) + "\n").encode("latin-1")


def test_parse_reads_only_the_montana_row():
    r = M.parse_state_row(_file(100).decode("latin-1"), 2027)
    assert r["units"] == 100 + 4 + 3 + 10 and r["units_2"] == 4 and r["rep_units"] == 99 + 3 + 2 + 9
    assert M.parse_state_row(_file(None).decode("latin-1"), 2027) is None
    assert M.parse_state_row(_file(100, year=2027).decode("latin-1").replace("2027,30", "202799,30"), 2027)["units"] == 117


@pytest.mark.parametrize("text,why", [
    (_file(100, year=2026).decode("latin-1"), "dated '2026'"),
    (_file(100, name="Nebraska").decode("latin-1"), "named 'Nebraska'"),
    (_file(100).decode("latin-1").replace("Montana,", "Montana,7,"), "fields, not 29"),
    (_file(100).decode("latin-1").replace("Montana,100,100,", "Montana,100,10.5,", 1), "whole number"),
])
def test_parse_refuses_a_file_not_in_the_registered_layout(text, why):
    with pytest.raises(M.LayoutRefused, match=why):
        M.parse_state_row(text, 2027)


def _fc(**dup):
    return M.build_forecast(_run(), _run(sets=("middle_max_units=2",), **dup))


def _actual(total: int) -> dict:
    per = total // 5
    return {y: {"units": per + (total - 5 * per if y == 2031 else 0), "units_1": per, "units_2": 0, "units_34": 0, "units_5p": 0,
                "rep_units": per} for y in M.YEARS}


@pytest.mark.parametrize("total,word,m2", [
    (5100, "PASS", "PASS"),  # inside 4800..6100 and above the no-law median 5000; inside the published 4500..6000
    (6100, "PASS", "FAIL"),  # at W90 exactly: inside (inclusive); above the published no-law range
    (6000, "PASS", "PASS"),  # at the published no-law P90 exactly: M2 inside (inclusive)
    (4800, "INSUFFICIENT EVIDENCE", "PASS"),  # at W10 exactly: inside, but not above the no-law median
    (6050, "PASS", "FAIL"),  # inside the duplex arm's range, above the published no-law range: separate verdicts
    (4900, "INSUFFICIENT EVIDENCE", "PASS"),  # inside the with-law range, not above the no-law median
    (5000, "INSUFFICIENT EVIDENCE", "PASS"),  # equal to the median is not above it
    (4799, "FAIL", "PASS"),  # just below W10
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


def test_at_w10_above_the_no_law_median_passes():
    fc = _fc()
    fc["no_law"]["five_year"]["p50"] = 4700  # the no-law median below W10, so Y = W10 is inside and above it
    assert M.evaluate(fc, _actual(4800))["result"] == "PASS"


def test_the_upper_bound_is_the_duplex_p90_plus_the_adu_added_p90():
    r = M.evaluate(_fc(), _actual(6110))["M1_primary"]
    assert r["upper_bound"] == 6100 + 20 and r["upper_bound_parts"] == {"with_law_p90": 6100, "adu_added_p90": 20}
    assert r["result"] == "INSUFFICIENT EVIDENCE" and "not modelled together" in r["why"]


@pytest.mark.parametrize("total,word", [
    (5100, "INSUFFICIENT EVIDENCE"),  # inside: no direction to test
    (4500, "FAIL"),  # registered order: below W10 is FAIL before the lever is looked at
    (6200, "FAIL"),  # above U is FAIL before the lever is looked at
])
def test_a_lever_of_zero_or_less_in_the_registered_order(total, word):
    for median in (0, -5):
        fc = _fc(mm=0)
        fc["with_sb323_duplex"]["added_five_year"]["p50"] = median
        assert M.evaluate(fc, _actual(total))["result"] == word


def test_per_year_readings_and_the_ga_flag():
    act = _actual(5100)
    act[2027]["units"] = 2000  # one year far above its by-year ranges
    act[2028]["units"] = 20
    r = M.evaluate(_fc(), act)
    years = {b["year"]: b for b in r["guards"]["G-A"]["by_year"]}
    assert years[2027]["with_law_log_distance_outside_80"] > 0 and years[2029]["with_law_log_distance_outside_80"] == 0
    assert r["guards"]["G-A"]["years_outside"] == [2027, 2028]
    # registered flag: an M1 PASS with a failing year (outside a by-year range, or a log ratio to the median of 0 or less)
    even = _actual(5100)
    even[2027]["units"], even[2028]["units"] = 990, 1050  # 990 is inside its ranges but at or below the median 1000
    g = M.evaluate(_fc(), even)
    assert g["result"] == "PASS" and g["guards"]["G-A"]["flag_raised"] and g["guards"]["G-A"]["years_failing"] == [2027]


def test_a_missing_year_is_not_scored():
    act = _actual(5100)
    del act[2030]
    with pytest.raises(ValueError, match="2030"):
        M.evaluate(_fc(), act)


# ---------------------------------------------------------------------------------------------- the lock and the score

FIXED = "2026-12-14T12:00:00+00:00"


def _git(root, *a, date=FIXED):
    env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=fixture", "-c", "user.email=fixture", "-c", "core.hooksPath=/dev/null",
                           "-c", "commit.gpgsign=false", *a], check=True, capture_output=True, text=True, env=env)


def _commit_all(root, msg, date=FIXED):
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", msg, date=date)
    return _git(root, "rev-parse", "HEAD").stdout.strip()


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    """A git repository at a freeze tag: the registration (a non-draft copy), its SHA-256 record, the empty lock, the
    pinned scoring code, a model/src file and a data/processed file; two synthetic run files in outputs/ (ignored)."""
    root = tmp_path / "repo"
    for rel in (*M.PINNED_CODE, "tools/rules/config.yaml", M.LOCK):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes((ROOT / rel).read_bytes())
    reg = json.loads((ROOT / M.REGISTRATION).read_text())
    reg["status"] = "REGISTERED (test copy)"
    (root / M.REGISTRATION).parent.mkdir(parents=True)
    (root / M.REGISTRATION).write_text(json.dumps(reg, indent=1) + "\n")
    (root / M.REGISTRATION_SHA).write_text(f"{hashlib.sha256((root / M.REGISTRATION).read_bytes()).hexdigest()}  {M.REGISTRATION}\n")
    _dry_record(root, reg["guards"]["G-F"]["dry_run_commit"])
    (root / "model/src").mkdir(parents=True)
    (root / "model/src/a.ts").write_text("export const a = 1;\n")
    (root / "data/processed").mkdir(parents=True)
    (root / "data/processed/x.parquet").write_bytes(b"synthetic")
    (root / ".gitignore").write_text("outputs/\ndata/processed/\n")
    _git(root, "init", "-q")
    _commit_all(root, "freeze")
    _git(root, "tag", "freeze-t")
    code = M.model_code_hash(root)
    (root / "outputs").mkdir()
    (root / "outputs/p.json").write_text(json.dumps(_run(code=code)))
    (root / "outputs/d.json").write_text(json.dumps(_run(sets=("middle_max_units=2",), code=code)))
    monkeypatch.setenv("GLASSBOX_ARCHIVE", "1")  # score() turns it off; monkeypatch restores it after each test
    return root


def _dry_record(root, commit, **over):
    """A synthetic G-F record for the fixture: the given commit, a pass, and the pinned files' SHA-256 as copied here."""
    rec = {"result": "pass", "commit": commit, "code_sha256": M.code_hashes(root), **over}
    (root / M.DRY_RUN_RECORD).parent.mkdir(parents=True, exist_ok=True)
    (root / M.DRY_RUN_RECORD).write_text(json.dumps(rec, indent=1) + "\n")


def _lock(root, today=dt.date(2026, 12, 14)):
    return M.make_lock(root, root / "outputs/p.json", root / "outputs/d.json", "freeze-t", today=today,
                       utc="2026-12-14T12:00:00Z")


@pytest.fixture
def locked(frozen):
    _lock(frozen)
    _commit_all(frozen, "lock")
    return frozen


def test_the_lock_binds_the_tag_model_code_runs_data_and_code(locked):
    lock = json.loads((locked / M.LOCK).read_text())
    assert lock["freeze"]["tag"] == "freeze-t" and lock["freeze"]["head_was_tag"] and lock["freeze"]["tree_clean"]
    assert lock["model_code_sha256"] == M.model_code_hash(locked) and {d["path"] for d in lock["code_sha256"]} == set(M.PINNED_CODE)
    assert lock["run_files"]["duplex"]["sha256"] == hashlib.sha256((locked / "outputs/d.json").read_bytes()).hexdigest()
    assert lock["data_processed"]["files"] == 1 and lock["latest_lock_date"] == "2026-12-31"
    assert lock["dry_run"] == {"record": M.DRY_RUN_RECORD, "commit": json.loads((locked / M.DRY_RUN_RECORD).read_text())["commit"], "code_matches_record": True}
    assert M.binding_problems(locked) == []


@pytest.mark.parametrize("change,why", [
    ("draft", "is a draft"),
    ("untracked", "not clean"),
    ("moved_head", "not the freeze tag's commit"),
    ("late", "past the latest lock date"),
    ("code", "computed at the freeze tag"),
    ("pinned_code_changed", "differs from the code the G-F dry run ran"),
    ("record_other_commit", "is not the registration's G-F dry_run_commit"),
    ("record_failed", "does not record a passing dry run"),
    ("record_missing", "is missing"),
])
def test_the_lock_refuses_and_writes_nothing(frozen, change, why):
    today = dt.date(2026, 12, 14)
    if change == "draft":
        reg = json.loads((frozen / M.REGISTRATION).read_text())
        reg["status"] = "DRAFT (test)"
        (frozen / M.REGISTRATION).write_text(json.dumps(reg, indent=1) + "\n")
        (frozen / M.REGISTRATION_SHA).write_text(f"{hashlib.sha256((frozen / M.REGISTRATION).read_bytes()).hexdigest()}  {M.REGISTRATION}\n")
        _commit_all(frozen, "draft")
        _git(frozen, "tag", "-f", "freeze-t")
    elif change == "untracked":
        (frozen / "stray.txt").write_text("x\n")
    elif change == "moved_head":
        (frozen / "later.txt").write_text("x\n")
        _commit_all(frozen, "after the tag")
    elif change == "late":
        today = dt.date(2027, 1, 1)
    elif change in ("pinned_code_changed", "record_other_commit", "record_failed", "record_missing"):
        if change == "pinned_code_changed":
            with open(frozen / "pipeline/bandwidth.py", "a") as f:
                f.write("# changed after the dry run\n")
        elif change == "record_other_commit":
            _dry_record(frozen, "0" * 40)
        elif change == "record_failed":
            rec = json.loads((frozen / M.DRY_RUN_RECORD).read_text())
            _dry_record(frozen, rec["commit"], result="fail")
        else:
            (frozen / M.DRY_RUN_RECORD).unlink()
        _commit_all(frozen, "after the dry run")
        _git(frozen, "tag", "-f", "freeze-t")
    elif change == "code":
        (frozen / "outputs/d.json").write_text(json.dumps(_run(sets=("middle_max_units=2",), code="other")))
        (frozen / "outputs/p.json").write_text(json.dumps(_run(code="other")))
    with pytest.raises(M.Refused, match=why):
        _lock(frozen, today=today)
    assert not (frozen / M.FORECAST).exists() and not json.loads((frozen / M.LOCK).read_text())["forecast_sha256"]


def test_the_lock_is_made_once(locked):
    with pytest.raises(M.Refused, match="already exists"):
        _lock(locked)


def test_score_refuses_a_lock_changed_or_dated_after_the_latest_lock_date(locked):
    fc = json.loads((locked / M.FORECAST).read_text())
    (locked / M.FORECAST).write_text(json.dumps(fc, indent=1) + "\n ")
    lock = json.loads((locked / M.LOCK).read_text())
    lock["forecast_sha256"] = hashlib.sha256((locked / M.FORECAST).read_bytes()).hexdigest()
    (locked / M.LOCK).write_text(json.dumps(lock, indent=1) + "\n")
    _commit_all(locked, "relock", date="2027-03-01T00:00:00+00:00")
    probs = " ".join(M.binding_problems(locked))
    assert "set by 2 commits" in probs and "filled by 2 commits" in probs


def test_score_refuses_a_lock_committed_after_the_latest_lock_date(frozen):
    _lock(frozen)
    _commit_all(frozen, "late lock", date="2027-01-02T00:00:00+00:00")
    assert any("after the latest lock date" in p for p in M.binding_problems(frozen))


def test_score_refuses_changed_scoring_code_or_run_copies(locked):
    with (locked / "pipeline/http.py").open("a") as f:
        f.write("# changed after the lock\n")
    (locked / M.RUN_COPIES["production"]).write_text("{}\n")
    _commit_all(locked, "post-lock change")
    probs = " ".join(M.binding_problems(locked))
    assert "pipeline/http.py at HEAD is not the scoring code the lock pinned" in probs
    assert "not the run file the lock recorded" in probs and "production_run_30.json.gz was set by 2 commits" in probs


class _Fetch:
    def __init__(self, units=1000, missing=(), status=404):
        self.urls, self.units, self.missing, self.status = [], units, set(missing), status

    def __call__(self, url):
        self.urls.append(url)
        year = int(url[-9:-5])
        if year in self.missing:
            raise urllib.error.HTTPError(url, self.status, "x", None, None)
        return _file(self.units, year=year)


def _ok_unlock(*a, **k):
    return {"experiment": M.EXPERIMENT, "fixture": True}


@pytest.fixture
def guard(monkeypatch):
    from pipeline import source_access
    checked = []
    monkeypatch.setattr(source_access, "check", lambda url: checked.append(url) or "fixture")
    return checked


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


def test_score_refuses_a_changed_forecast_or_registration(locked):
    (locked / M.FORECAST).write_text("{}\n")
    fetch = _Fetch()
    with pytest.raises(M.Refused, match="not the locked fingerprint"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=fetch, unlock=_ok_unlock)
    (locked / M.REGISTRATION).write_text("{}\n")
    with pytest.raises(M.Refused, match="not the value recorded"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=fetch, unlock=_ok_unlock)
    assert fetch.urls == []


def test_score_fetches_through_the_guard_scores_once_and_never_again(locked, guard):
    fetch = _Fetch(units=1000)  # 1,017 a year, 5,085 over five years
    res = M.score(locked, today=dt.date(2032, 7, 1), fetch=fetch, unlock=_ok_unlock)
    want = [M.BPS_STATE.format(year=y) for y in M.YEARS]
    assert fetch.urls == guard == want
    assert res["readings"]["actual"] == 5 * 1017 and res["readings"]["result"] == "PASS"
    assert [d["posted"] for d in res["downloads"]] == [True] * 5 and res["release_archive"].startswith("off")
    assert json.loads((locked / M.RESULT).read_text())["readings"]["result"] == "PASS"
    with pytest.raises(M.Refused, match="scored once"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=_Fetch(), unlock=_ok_unlock)


def test_not_posted_waits_before_the_not_posted_date_and_ends_insufficient_from_it(locked, guard):
    with pytest.raises(M.Refused, match="the score waits"):
        M.score(locked, today=M.NOT_POSTED_BY - dt.timedelta(days=1), fetch=_Fetch(missing=[2031]), unlock=_ok_unlock)
    assert not (locked / M.RESULT).exists()
    res = M.score(locked, today=M.NOT_POSTED_BY, fetch=_Fetch(missing=[2030, 2031]), unlock=_ok_unlock)
    r = res["readings"]
    assert r["result"] == M.NOT_POSTED == r["M1_primary"]["result"] and r["M2_state_baseline"]["result"] == M.NO_VERDICT
    assert r["not_posted_years"] == [2030, 2031] and r["actual"] is None and r["montana_rows_parsed"] == 0
    assert [d["status"] for d in res["downloads"]] == [200, 200, 200, 404, 404]


@pytest.mark.parametrize("status", [403, 500, 503])
def test_only_a_404_counts_as_not_posted(locked, guard, status):
    with pytest.raises(M.Refused, match=f"HTTP {status}"):
        M.score(locked, today=M.NOT_POSTED_BY, fetch=_Fetch(missing=[2029], status=status), unlock=_ok_unlock)
    assert not (locked / M.RESULT).exists()


def test_a_network_error_refuses_and_never_counts_as_not_posted(locked, guard):
    def down(url):
        raise urllib.error.URLError("no route")
    with pytest.raises(M.Refused, match="the score waits"):
        M.score(locked, today=M.NOT_POSTED_BY, fetch=down, unlock=_ok_unlock)
    assert not (locked / M.RESULT).exists()


def test_a_file_without_the_montana_row_a_refusal_page_or_a_bad_layout_stops_the_score(locked, guard):
    with pytest.raises(M.Refused, match="no Montana row"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=_Fetch(units=None), unlock=_ok_unlock)
    with pytest.raises(M.Refused, match="refusal page"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=lambda url: b"<!DOCTYPE html><html>403</html>", unlock=_ok_unlock)
    with pytest.raises(M.LayoutRefused, match="dated"):
        M.score(locked, today=dt.date(2032, 7, 1), fetch=lambda url: _file(1000, year=2026), unlock=_ok_unlock)
    assert not (locked / M.RESULT).exists()


def test_the_header_lines_are_not_checked_only_the_row_structure():
    """D-499: the Census layout documentation gives the fields, not the header text; any header text is accepted, and
    the row's structure (29 fields, date, FIPS, name, whole numbers) is what fails closed."""
    for header in ("", "Anything,at,all\n", "Date,State\n\n", HEADER.replace("3-4 units,", "3+ units,", 1)):
        assert M.parse_state_row(_file(100, header=header).decode("latin-1"), 2027)["units"] == 117


def test_gzip_copies_are_byte_identical_on_two_runs_and_round_trip():
    b = json.dumps(_run(), indent=1).encode()
    one, two = M.gzip_bytes(b), M.gzip_bytes(b)
    assert one == two and gzip.decompress(one) == b
    assert one[4:8] == b"\0\0\0\0" and not (one[3] & 0x08)  # mtime 0; no file-name field in the header


def test_the_lock_commits_gzip_run_copies_with_both_sha256s(locked):
    lock = json.loads((locked / M.LOCK).read_text())
    for k, rel in M.RUN_COPIES.items():
        rf = lock["run_files"][k]
        raw = gzip.decompress((locked / rel).read_bytes())
        assert rel.endswith(".json.gz") and rf["path"] == rel
        assert rf["gzip_sha256"] == hashlib.sha256((locked / rel).read_bytes()).hexdigest()
        assert rf["sha256"] == hashlib.sha256(raw).hexdigest()


def test_score_refuses_a_run_copy_recompressed_differently(locked):
    """Same run bytes, other gzip bytes (a timestamp): the gzip SHA-256 no longer matches, so the score refuses."""
    rel = M.RUN_COPIES["duplex"]
    raw = gzip.decompress((locked / rel).read_bytes())
    (locked / rel).write_bytes(gzip.compress(raw, mtime=12345))
    _commit_all(locked, "recompressed")
    assert any("not the run file the lock recorded" in p for p in M.binding_problems(locked))
