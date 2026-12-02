"""D-418: the guard around the Spokane sealing exception (pipeline/spokane_score.py, pipeline/retrocast_outcomes.py).

Everything here runs on fixtures: temporary git repositories with fixture registrations, and synthetic region place
files whose other places' rows carry poison (a parse of them would raise). No sealed file is read.
"""

import json
import math
import subprocess

import pytest

from pipeline import retrocast as R
from pipeline import retrocast_outcomes as O
from pipeline import spokane_score as S


def _git(root, *a):
    subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, text=True)


AT = "@"  # built at runtime: no literal address in the repository (R5)


def _commit(root, msg="c"):
    _git(root, "add", "-A")
    _git(root, "-c", f"user.email=t{AT}example.org", "-c", "user.name=t", "commit", "-q", "-m", msg)


def _head(root):
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()


def _write_reg(root, freeze_commit, **extra):
    reg = {"status": "REGISTERED (fixture)", "experiment": S.EXPERIMENT, "case": {"id": S.CASE_ID},
           "scoring": {"command": S.COMMAND, "branches": [{"local": "work", "upstream": "origin/work"}]}, "freeze": {"tag": "freeze-fixture", "commit": freeze_commit, "frozen_paths": ["model"]}, **extra}
    p = root / S.REGISTRATION
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(reg, indent=1) + "\n")
    (root / S.REGISTRATION_SHA).write_text(f"{S.sha(p)}  {S.REGISTRATION}\n")


@pytest.fixture
def repo(tmp_path):
    """A repository with a frozen model folder (tagged), a committed and pushed registration and its SHA-256 record."""
    root, bare = tmp_path / "repo", tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    root.mkdir()
    _git(root, "init", "-q", "-b", "work")
    (root / "model").mkdir()
    (root / "model/a.ts").write_text("export const a = 1;\n")
    _commit(root, "frozen model")
    freeze = _head(root)
    _git(root, "tag", "freeze-fixture", freeze)
    _write_reg(root, freeze)
    _commit(root, "registration")
    _git(root, "remote", "add", "origin", str(bare))
    _git(root, "push", "-q", "-u", "origin", "work")
    _git(root, "fetch", "-q", "origin")
    return root


def test_the_guard_holds_on_a_committed_pushed_registration_and_nothing_scored(repo):
    assert S.registration_problems(repo) == []
    assert S.scored_once_problems(repo, "before") == []


def test_a_missing_registration_refuses(tmp_path):
    (tmp_path / "x").mkdir()
    _git(tmp_path / "x", "init", "-q")
    assert S.registration_problems(tmp_path / "x") == [f"{S.REGISTRATION} does not exist"]


def test_a_sha256_that_is_not_the_recorded_value_refuses(repo):
    (repo / S.REGISTRATION_SHA).write_text(f"{'0' * 64}  {S.REGISTRATION}\n")
    _commit(repo)
    _git(repo, "push", "-q", "origin", "work")
    assert any("is not the value recorded" in p for p in S.registration_problems(repo))
    (repo / S.REGISTRATION_SHA).write_text("not a sha line\n")
    assert any("sha256sum format" in p for p in S.registration_problems(repo))


def test_an_uncommitted_or_edited_registration_refuses(repo):
    p = repo / S.REGISTRATION
    p.write_text(p.read_text().replace("fixture", "edited"))
    probs = S.registration_problems(repo)
    assert any("not committed, or differs from HEAD" in x for x in probs)
    assert any("is not the value recorded" in x for x in probs)


def test_a_registration_on_no_remote_branch_refuses(repo):
    _write_reg(repo, S._git(repo, "rev-parse", "freeze-fixture").stdout.strip(), note="new")
    _commit(repo)
    probs = S.registration_problems(repo)
    assert any("no branch of origin" in x for x in probs)
    _git(repo, "push", "-q", "origin", "work")
    assert S.registration_problems(repo) == []


def test_a_model_code_change_after_the_freeze_refuses(repo):
    (repo / "model/a.ts").write_text("export const a = 2;\n")
    _commit(repo)
    _git(repo, "push", "-q", "origin", "work")
    assert any("differs from freeze-fixture" in x for x in S.registration_problems(repo))


def test_a_wrong_tag_draft_or_command_refuses(repo):
    _write_reg(repo, "f" * 40, status="DRAFT", scoring={"command": "something else"})
    _commit(repo)
    _git(repo, "push", "-q", "origin", "work")
    probs = S.registration_problems(repo)
    assert any("does not name commit" in x for x in probs)
    assert any("a draft is never scored" in x for x in probs)
    assert any("scoring command" in x for x in probs)


def test_scored_once_a_forecast_or_result_now_or_in_history_refuses(repo):
    f = repo / S.FORECAST
    f.parent.mkdir(parents=True)
    f.write_text("{}\n")
    assert any("scored once" in x for x in S.scored_once_problems(repo, "before"))
    _commit(repo)
    f.unlink()
    _commit(repo, "removed")
    assert not f.exists() and any("scored once" in x for x in S.scored_once_problems(repo, "before"))  # history counts


def test_the_outcome_gate_needs_a_pushed_forecast_that_binds_the_registration(repo):
    with pytest.raises(SystemExit, match="outcomes stay sealed"):
        S.require_outcome_gate(repo)
    f = repo / S.FORECAST
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"registration_sha256": "0" * 64}) + "\n")
    _commit(repo)
    _git(repo, "push", "-q", "origin", "work")
    assert any("does not bind" in x for x in S.forecast_binding_problems(repo))
    f.write_text(json.dumps({"registration_sha256": S.sha(repo / S.REGISTRATION)}) + "\n")
    _commit(repo)
    assert any("committed, unchanged and pushed" in x for x in S.scored_once_problems(repo, "outcome"))  # not pushed yet
    _git(repo, "push", "-q", "origin", "work")
    assert S.scored_once_problems(repo, "outcome") == []
    probs = S.outcome_gate_problems(repo)  # no unlock or review record here: the gate still refuses
    assert any(S.UNLOCK in x for x in probs) and any("is a stub (or does not say)" in x for x in probs)
    (repo / S.RESULT).write_text("{}\n")
    with pytest.raises(SystemExit, match="scored once"):
        S.require_outcome_gate(repo)


def test_stub_inputs_are_refused_outside_the_dry_run_clone(repo):
    assert "dry run" in S.stub_origin_problem(repo)
    with pytest.raises(SystemExit, match="--stub runs only inside"):
        S.score_cmd(repo, "anything.json")


# --------------------------------------------------------------------------------------------- the sealing exception


SPOKANE = {"id": S.CASE_ID, "place": {"geoid": "5367000"}, "outcome": {"years": [2023, 2025]}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Fixture seals (the case's own and a state seal on Montana from 2024) and synthetic region files held in memory;
    the state seal's rows and every other place's rows carry poison."""
    fresh = tmp_path / "fresh_cases.json"
    fresh.write_text(json.dumps({"sealed_places": [{"case_id": S.CASE_ID, "geoid": "5367000", "first_sealed_year": 2022},
                                                   {"case_id": "montana_fixture", "state": "30", "first_sealed_year": 2024}]}))
    monkeypatch.setattr(R, "FRESH", fresh)
    monkeypatch.setattr(R, "CASE_OUT", tmp_path / "case_out")
    monkeypatch.setattr(R, "RAW_ROOT", tmp_path / "raw")
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: False)
    syn = S.synthetic()
    state = {"memory": [], "disk": []}

    def fetch_bytes(url):
        state["memory"].append(url)
        return syn["region_files"][url.rsplit("/", 1)[1][2:6]].encode("latin-1")

    def download(url, dest):
        state["disk"].append(url)
        raise AssertionError("a region file holding sealed years must never reach disk")
    monkeypatch.setattr(O, "_fetch_bytes", fetch_bytes)
    monkeypatch.setattr(R, "_fetch_bytes", fetch_bytes)
    monkeypatch.setattr(R, "download", download)
    state["expected"] = syn["expected_actual"]
    return state


def test_spokane_is_the_one_registration_gated_exception():
    assert O.SEALING_EXCEPTIONS == {"mpls_2040_2019": "D-078", "portland_rip_2020": "D-102", "austin_home_2023": "D-102",
                                    "spokane_boca_2022": "D-418"}
    assert O.REGISTRATION_GATED == {"spokane_boca_2022": "D-418"}
    assert "spokane_boca_2022" not in R.SEALED_ROW_FILTER  # the as-of build and refit read no sealed year


def test_the_loader_refuses_before_any_fetch_when_the_guard_fails(world, monkeypatch):
    def refuse(root):
        raise SystemExit("outcomes stay sealed (fixture)")
    monkeypatch.setattr(S, "require_outcome_gate", refuse)
    with pytest.raises(SystemExit, match="stay sealed"):
        O.place_units_2_4(SPOKANE)
    assert world["memory"] == [] and world["disk"] == []


def test_the_loader_reads_the_case_place_only_in_memory_when_the_guard_holds(world, monkeypatch, tmp_path):
    monkeypatch.setattr(S, "require_outcome_gate", lambda root: None)
    out = O.place_units_2_4(SPOKANE)  # a parse of any poisoned row would raise
    assert out["value"] == world["expected"]
    assert out["sealing_exception"].startswith("D-418") and "montana_fixture" in out["sealing_exception"]
    assert len(world["memory"]) == 3 and world["disk"] == []
    assert all(f["storage"] == "memory only" for f in out["files_sha256"])
    log = (tmp_path / "case_out" / S.CASE_ID / R.SEALED_ROW_LOG).read_text().splitlines()
    assert len(log) == 1 and json.loads(log[0])["decision"] == "D-418"


def test_the_real_gate_is_the_one_the_loader_calls(world, tmp_path, monkeypatch):
    monkeypatch.setattr(O, "ROOT", tmp_path)  # no registration here: the real guard refuses
    with pytest.raises(SystemExit, match="does not exist"):
        O.place_units_2_4(SPOKANE)
    assert world["memory"] == []


# --------------------------------------------------------------------------------------------- forecast and rule


def _reg():
    return {"case": {"id": S.CASE_ID, "forecast": {"geography": "place", "measure": "with_reform_2_4", "years": [2023, 2025]}},
            "freeze": {"tag": "freeze-5", "model_code_sha256": "SYNTHETIC"},
            "test": {"pass_rule": {"abs_log_error_max": math.log(2), "pit_range": [0.1, 0.9],
                                   "interval_score_80_better_than": ["no_reform_baseline_median", "last5_average_x_years"],
                                   "interval_score_80_better_than_distribution": ["no_reform_baseline_distribution"]}}}


def test_forecast_record_takes_the_registered_quantities_and_refuses_other_runs(tmp_path):
    (tmp_path / S.REGISTRATION).parent.mkdir(parents=True)
    (tmp_path / S.REGISTRATION).write_text("{}\n")
    syn = S.synthetic()
    fc = S.forecast_record(tmp_path, _reg(), syn["run"], syn["last5_average_x_years"], {}, {}, "x", True)
    assert fc["forecast_80pct"] == {"p10": 60, "p50": 110, "p90": 210} and fc["forecast_quantiles"]["p25"] == 85
    assert fc["benchmarks"]["no_reform_baseline_median"]["value"] == 80
    assert fc["benchmarks"]["no_reform_baseline_distribution"]["quantiles"] == {"p10": 40, "p50": 80, "p90": 140}
    assert fc["score_label"].startswith("directional") and fc["registration_sha256"] == S.sha(tmp_path / S.REGISTRATION)
    bad = json.loads(json.dumps(syn["run"]))
    bad["reproduce"]["model_code_sha256"] = "other"
    with pytest.raises(SystemExit, match="model code"):
        S.forecast_record(tmp_path, _reg(), bad, syn["last5_average_x_years"], {}, {}, "x", True)
    bad["reproduce"] = {"settings": {"status": "override"}, "model_code_sha256": "SYNTHETIC"}
    with pytest.raises(SystemExit, match="production"):
        S.forecast_record(tmp_path, _reg(), bad, syn["last5_average_x_years"], {}, {}, "x", True)


def test_the_pass_rule_is_d083s_four_conditions(tmp_path):
    (tmp_path / S.REGISTRATION).parent.mkdir(parents=True)
    (tmp_path / S.REGISTRATION).write_text("{}\n")
    syn = S.synthetic()
    fc = S.forecast_record(tmp_path, _reg(), syn["run"], {"value": 300.0, "what": "far"}, {}, {}, "x", True)
    # 100 lies inside 60-210 and the 50% range; interval score 150 beats the points (80: 200; 300: 2000) and the
    # no-reform range 40-140 (100): no, 150 > 100, so condition 4 fails and the result is FAIL.
    out = S.evaluate(_reg(), fc, 100)
    assert out["inside_80pct"] and out["inside_50pct"]
    assert out["d083"]["checks"] == {"abs_log_error_at_most": True, "interval_score_beats_both_benchmarks": True, "pit_inside": True,
                                     "interval_score_beats_no_reform_distribution": False}
    assert out["result"] == "FAIL" and "wis_log_protocol_v2" in out["report_only"]


def test_refit_into_another_folder_must_be_named_after_the_case_with_no_overlay(tmp_path):
    case = {"id": S.CASE_ID, "label": "tuning", "reform": "x", "as_of_date": "2022-06-30", "reform_date": "2022-07-01", "state": "53",
            "horizon_start_year": 2023, "forecast": {}, "scoring_rule": "x", "place": {"geoid": "5367000", "county": "53063", "single_county": True}}
    with pytest.raises(SystemExit, match="named after the case"):
        R.refit(S.CASE_ID, case, tmp_path / "elsewhere")
    (tmp_path / S.CASE_ID).mkdir()
    (tmp_path / S.CASE_ID / "overlay.yaml").write_text("version: retrocast-refit\n")
    with pytest.raises(SystemExit, match="hold no overlay"):
        R.refit(S.CASE_ID, case, tmp_path / S.CASE_ID)


def test_the_committed_registration_is_well_formed_and_matches_its_recorded_sha256():
    reg_p = S.ROOT / S.REGISTRATION
    if not reg_p.exists():
        pytest.skip("registration not yet written")
    line = (S.ROOT / S.REGISTRATION_SHA).read_text()
    assert line == f"{S.sha(reg_p)}  {S.REGISTRATION}\n"
    reg = json.loads(reg_p.read_text())
    case = S.case_of(reg)
    assert R.load_case(S.CASE_ID, case)["id"] == S.CASE_ID  # the harness's own case checks, on the registered block
    assert case["forecast"]["years"] == case["outcome"]["years"] == [2023, 2025] and case["as_of_date"] < case["reform_date"]
    assert reg["scoring"]["command"] == S.COMMAND and reg["freeze"]["tag"] == "freeze-5"
    assert reg["test"]["pass_rule"]["abs_log_error_max"] == math.log(2)
    import importlib.util
    spec = importlib.util.spec_from_file_location("prereg_lint", S.ROOT / "tools/prereg_lint.py")
    lint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lint)
    assert lint.scope(S.REGISTRATION, reg) == "lint" and lint.lint_record(reg) == []
    from pipeline import protocol_v2 as P
    assert P.check_registration(reg) == []


# --------------------------------------------------------------------------------------------- D-419 review fixes


def test_pushed_means_a_branch_of_origin_not_any_remote(repo, tmp_path):
    other = tmp_path / "other.git"
    subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True)
    _git(repo, "remote", "add", "other", str(other))
    _write_reg(repo, S._git(repo, "rev-parse", "freeze-fixture").stdout.strip(), note="only on other")
    _commit(repo)
    _git(repo, "push", "-q", "other", "work")
    _git(repo, "fetch", "-q", "other")
    assert any("no branch of origin" in x for x in S.registration_problems(repo))


@pytest.mark.parametrize("local,upstream,msg", [
    ("phase3/cross-validation", "origin/phase3/cross-validation", "the local branch is 'phase3/cross-validation'"),
    ("main", "origin/main", "the local branch is 'main'"),
    ("f5/spokane", "origin/main", "the push target is 'main'"),
    ("f5/spokane", "origin/phase3/cross-validation", "the push target is 'phase3/cross-validation'"),
    ("f5/other", "origin/f5/other", "is not one of the registration's scoring branches"),
])
def test_the_freeze5_branch_rule_refuses_protected_and_unregistered_branches(local, upstream, msg):
    from pipeline.scoring_unlock import branch_problems
    named = [{"local": "f5/spokane", "upstream": "origin/f5/spokane"}, {"local": "f5/build", "upstream": "origin/f5/build"}]
    assert any(msg in x for x in branch_problems(local, upstream, named))
    assert branch_problems("f5/spokane", "origin/f5/spokane", named) == []
    assert branch_problems("f5/build", "origin/f5/build", named) == []


def test_commit_push_refuses_on_a_protected_branch_before_committing(repo):
    for b in ("main", "phase3/cross-validation"):
        _git(repo, "checkout", "-q", "-b", b)
        _git(repo, "push", "-q", "-u", "origin", b)
        (repo / "x.txt").write_text(b)
        before = _head(repo)
        with pytest.raises(SystemExit, match="never scores on or pushes to main or phase3/cross-validation"):
            S.commit_push(repo, ["x.txt"], "should not commit")
        assert _head(repo) == before  # nothing committed
        (repo / "x.txt").unlink()
        _git(repo, "checkout", "-q", "work")
    (repo / "x.txt").write_text("ok")
    S.commit_push(repo, ["x.txt"], "allowed")  # the registered pair work -> origin/work


def test_the_unlock_uses_the_registered_branches_for_a_freeze5_registration(repo):
    from pipeline import scoring_unlock as U
    probs = U.unlock_problems(S.UNLOCK, experiment=S.EXPERIMENT, root=repo)
    assert probs == [f"{S.UNLOCK} does not exist"]  # the unlock file is checked first
    reg = json.loads((repo / S.REGISTRATION).read_text())
    assert U.branch_problems("work", "origin/work", reg["scoring"]["branches"]) == []


def _forecast(repo, **over):
    rec = {"registration_sha256": S.sha(repo / S.REGISTRATION), "model_code_sha256": "HASH", "stub": False, **over}
    f = repo / S.FORECAST
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(rec) + "\n")


def test_forecast_binding_needs_the_registration_hash_model_code_and_no_stub(repo):
    _write_reg(repo, S._git(repo, "rev-parse", "freeze-fixture").stdout.strip(), freeze={"model_code_sha256": "HASH"})
    _forecast(repo)
    assert S.forecast_binding_problems(repo) == []
    _forecast(repo, model_code_sha256="OTHER")
    assert any("model code" in x for x in S.forecast_binding_problems(repo))
    _forecast(repo, stub=True)
    assert any("is a stub" in x for x in S.forecast_binding_problems(repo))
    _forecast(repo, registration_sha256="0" * 64)
    assert any("does not bind" in x for x in S.forecast_binding_problems(repo))


def test_resume_accepts_only_a_committed_bound_forecast_with_no_result(repo):
    _write_reg(repo, S._git(repo, "rev-parse", "freeze-fixture").stdout.strip(), freeze={"model_code_sha256": "HASH"})
    _commit(repo)
    assert any("nothing to resume" in x for x in S.resume_problems(repo))
    _forecast(repo)
    assert any("nothing to resume" in x for x in S.resume_problems(repo))  # written, not committed
    _commit(repo)
    assert S.resume_problems(repo) == []  # committed, not yet pushed: resume pushes it
    assert any("other mode" in x for x in S.resume_problems(repo, stub=True))
    (repo / S.RESULT).write_text("{}\n")
    _commit(repo)
    (repo / S.RESULT).unlink()
    _commit(repo)
    assert any("scored once" in x for x in S.resume_problems(repo))  # a result in history ends it


def test_review_record_and_unlock_must_carry_the_registration_hash(repo):
    commit = _head(repo)
    reg_sha = S.sha(repo / S.REGISTRATION)
    (repo / S.UNLOCK).parent.mkdir(parents=True, exist_ok=True)
    (repo / S.UNLOCK).write_text(json.dumps({"scoring_commit": commit, "registration_sha256": reg_sha}))
    (repo / "validation/reviews").mkdir(parents=True)
    rev = repo / f"validation/reviews/{commit}.json"
    rev.write_text(json.dumps({"commit": commit}))
    assert S.review_binding_problems(repo) == ["the G-G review record does not carry the registration's SHA-256 (D-419)"]
    rev.write_text(json.dumps({"commit": commit, "registration_sha256": reg_sha}))
    assert S.review_binding_problems(repo) == []


def test_pinned_inputs_and_guard_files_refuse_on_mismatch_or_absence(tmp_path):
    (tmp_path / "data/processed").mkdir(parents=True)
    t = tmp_path / "data/processed/t.parquet"
    t.write_bytes(b"x")
    reg = {"inputs_pinned": {"files": {"data/processed/t.parquet": S.sha(t)}}}
    assert S.inputs_problems(tmp_path, reg) == []
    t.write_bytes(b"y")
    assert S.inputs_problems(tmp_path, reg) == ["data/processed/t.parquet: missing or not the registered SHA-256"]
    assert S.inputs_problems(tmp_path, {}) == ["the registration pins no input tables"]
    assert len(S.guard_file_problems(tmp_path)) == len(S.GUARD_FILES)  # a stat only: none is in place here


def test_the_gated_case_never_caches_outcome_files(world, tmp_path, monkeypatch):
    monkeypatch.setattr(S, "require_outcome_gate", lambda root: None)
    (tmp_path / "fresh_cases.json").write_text(json.dumps({"sealed_places": [{"case_id": S.CASE_ID, "geoid": "5367000", "first_sealed_year": 2022}]}))
    with pytest.raises(SystemExit, match="never caches outcome files"):
        O.place_units_2_4(SPOKANE)
    assert world["memory"] == [] and world["disk"] == []


def test_the_registered_inputs_match_data_processed():
    reg_p = S.ROOT / S.REGISTRATION
    if not reg_p.exists() or not (S.ROOT / "data/processed").exists():
        pytest.skip("registration or data/processed not present")
    reg = json.loads(reg_p.read_text())
    if "inputs_pinned" not in reg:
        pytest.skip("the registration on this commit predates amendment 1 (D-419)")
    prov = S.ROOT / "data/processed/provenance.json"
    if prov.is_file() and json.loads(prov.read_text()).get("mode") == "fixtures":  # D-446: live data only, said aloud
        pytest.skip("data/processed holds fixture tables (make data FIXTURES=1); the registration pins the live tables' SHA-256, "
                    "so this check runs on live or mixed data (make data-live); the scorer itself still refuses any mismatch")
    # D-449: a pinned input may differ from the pin only when its live SHA-256 is exactly the one the supersession record
    # lists for that path (an approved data change after the single scoring); any other drift fails. The scorer itself
    # (pipeline/spokane_score.py inputs_problems) is unchanged and still refuses any input that is not the pin.
    sup = json.loads((S.ROOT / "validation/e196_input_supersessions.json").read_text())
    allowed = {x["path"]: x["new_sha256"] for x in sup["superseded"]}
    pins = reg["inputs_pinned"]["files"]
    assert set(allowed) <= set(pins) and all(x["pinned_sha256"] == pins[x["path"]] for x in sup["superseded"])
    bad = [rel for rel, h in sorted(pins.items())
           if not (S.ROOT / rel).is_file() or S.sha(S.ROOT / rel) not in {h, allowed.get(rel)}]
    assert bad == [], f"pinned inputs that are neither the pin nor a recorded supersession: {bad}"
    assert {b["local"] for b in reg["scoring"]["branches"]} == {"f5/spokane", "f5/build"}


def test_supersessions_leave_the_registration_and_the_score_alone():
    """D-449: the record lists only pinned paths, with the registration's own pinned SHA-256; the registration still
    matches its recorded hash; the score is not rescored."""
    sup = json.loads((S.ROOT / "validation/e196_input_supersessions.json").read_text())
    reg_p = S.ROOT / S.REGISTRATION
    pins = json.loads(reg_p.read_text())["inputs_pinned"]["files"]
    assert {x["path"] for x in sup["superseded"]} == {"data/processed/rail_stops.parquet", "data/processed/provenance.json"}
    for x in sup["superseded"]:
        assert x["pinned_sha256"] == pins[x["path"]] and x["new_sha256"] != x["pinned_sha256"] and "D-447" in x["reason"]
    assert "not rescored" in sup["scoring"]
    assert S.sha(reg_p) in (S.ROOT / S.REGISTRATION_SHA).read_text()


# --------------------------------------------------------------------------------------------- D-420 review fixes


def test_download_records_must_be_fresh_and_hashed():
    good = {"url": "u", "bytes": 3, "sha256": "a" * 64}
    assert S.download_problems([good]) == []
    assert S.download_problems([]) == ["no download records: the forecast's downloads cannot be accounted for"]
    assert "reused from the cache" in S.download_problems([{**good, "cached": True}])[0]
    assert "no SHA-256 and size" in S.download_problems([{"url": "u"}])[0]


def test_the_harness_logs_every_fetch_when_asked(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "RAW_ROOT", tmp_path)
    monkeypatch.setattr(R, "download", lambda url, dest: (dest.write_text("x"), {"url": url, "bytes": 1, "sha256": "b" * 64})[1])
    monkeypatch.setattr(R, "FETCH_LOG", [])
    R._fetch("k", [("https://x/a", "a.txt")])
    R._fetch("k", [("https://x/a", "a.txt")])  # second time from the cache
    assert [r.get("cached", False) for r in R.FETCH_LOG] == [False, True] and R.FETCH_LOG[0]["key"] == "k"
    assert "reused from the cache" in " ".join(S.download_problems(R.FETCH_LOG))


def test_installed_packages_and_node_major_are_checked(tmp_path):
    (tmp_path / "node_modules").mkdir()
    lock = {"packages": {"": {}, "node_modules/a": {"version": "1.0.0"}, "node_modules/opt": {"version": "2.0.0", "optional": True}}}
    (tmp_path / "package-lock.json").write_text(json.dumps(lock))
    (tmp_path / "node_modules/.package-lock.json").write_text(json.dumps({"packages": {"node_modules/a": {"version": "1.0.0"}}}))
    assert S.installed_lock_problems(tmp_path) == []
    (tmp_path / "node_modules/.package-lock.json").write_text(json.dumps({"packages": {"node_modules/a": {"version": "0.9.0"}}}))
    assert S.installed_lock_problems(tmp_path) == ["node_modules/a: installed 0.9.0, locked 1.0.0"]
    env = {"node": "v22.1.0", "python": "3.12", "nvmrc": "24", "installed_packages_problems": []}
    assert "not the major version" in S.environment_problems(env)[0]
    assert S.environment_problems({**env, "node": "v24.15.0"}) == []


def test_a_gate_refusal_after_the_marker_writes_no_result(repo, monkeypatch):
    called = []
    monkeypatch.setattr(S, "outcome_gate_problems", lambda root: ["fixture refusal"])
    monkeypatch.setattr(O, "place_units_2_4", lambda case: called.append(case))
    with pytest.raises(SystemExit, match="no result written; the case stays resumable"):
        S._outcome_and_result(repo, {"case": {"id": S.CASE_ID}}, {}, {}, False)
    assert called == [] and not (repo / S.RESULT).exists()


def test_the_tree_must_be_clean_and_the_marker_pushed_right_after_it(repo):
    _forecast(repo)
    _commit(repo)
    assert any("not on a branch of origin" in x for x in S.post_marker_problems(repo))
    _git(repo, "push", "-q", "origin", "work")
    assert S.post_marker_problems(repo) == []
    (repo / "stray.txt").write_text("x")
    assert S.post_marker_problems(repo) == ["the tree is not clean right after the start marker"]
