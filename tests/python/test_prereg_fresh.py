"""Fresh-case pre-registration command (pipeline/prereg_fresh.py): every refusal, no outcome load, no printed value,
byte-reproducible results. Synthetic repositories only (state 99, invented numbers): no real county, no network."""

import io
import json
import os
import subprocess
from pathlib import Path

import polars as pl
import pytest

from pipeline import prereg_fresh as F
from pipeline import retrocast as R


def _git(repo: Path, *a: str) -> str:
    return subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True, env={**os.environ, **F.SYNTH_ENV}).stdout.strip()


def _commit_and_tag(repo: Path, tag: str = "model-freeze-2") -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "change")
    _git(repo, "tag", "-a", tag, "-m", "freeze")
    return tag


class Calls:
    def __init__(self):
        self.prereg, self.stamp = [], []

    def prereg_fn(self, case_id, log):
        self.prereg.append(case_id)
        F.synthetic_prereg(case_id, log)

    def stamp_fn(self, case_id, log):
        self.stamp.append(case_id)
        return F.synthetic_timestamp(case_id, log)


@pytest.fixture
def syn(tmp_path):
    def make(**kw):
        repo = F.make_synthetic_repo(tmp_path / f"r{len(list(tmp_path.iterdir()))}", **kw)
        return repo
    return make


def _run(repo: Path, model="model-freeze-synthetic", calls=None):
    calls = calls or Calls()
    with F.bound_to(repo):
        return F.run(model, prereg_fn=calls.prereg_fn, timestamp_fn=calls.stamp_fn, now=lambda: F.SYNTH_TIME), calls


def _refused(repo: Path, match: str, model="model-freeze-synthetic"):
    calls = Calls()
    with pytest.raises(SystemExit, match=match):
        _run(repo, model, calls)
    assert calls.prereg == [] and calls.stamp == []  # refused before any model run
    assert not list(repo.glob("validation/retrocasts/*/prereg.json"))


def test_dry_run_is_byte_identical(tmp_path):
    res = F.dry_run(tmp_path)
    assert res["byte_identical"]
    assert len(res["runs"][0]["files"]) == 5


@pytest.mark.parametrize("model", [None, "", "   "])
def test_refuses_without_a_freeze_tag(syn, model):
    _refused(syn(), "freeze tag is required", model)


def test_refuses_a_tag_that_is_not_a_model_freeze_tag(syn):
    repo = syn()
    _git(repo, "tag", "-a", "v1", "-m", "x")
    _refused(repo, "not a model-freeze", "v1")


def test_refuses_a_lightweight_or_missing_tag(syn):
    repo = syn()
    _git(repo, "tag", "model-freeze-light")
    _refused(repo, "lightweight", "model-freeze-light")
    _refused(repo, "not found", "model-freeze-nowhere")


def test_refuses_when_head_is_not_the_freeze_commit(syn):
    repo = syn()
    (repo / "docs/note.md").write_text("later\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "after the freeze")
    _refused(repo, "does not point at HEAD")


@pytest.mark.parametrize("open_item", [5, 6, 7, 8, 9])
def test_refuses_until_checklist_items_5_to_9_are_done(syn, open_item):
    repo = syn(checklist_done=tuple(n for n in range(1, 10) if n != open_item))
    _refused(repo, rf"\[{open_item}\]")


def test_refuses_a_done_item_without_evidence_and_a_second_pre_registration(syn):
    repo = syn()
    p = repo / F.CHECKLIST
    items = json.loads(p.read_text())
    items["items"][7]["evidence"] = ""  # item 8
    p.write_text(json.dumps(items))
    _refused(repo, r"\[8\]", _commit_and_tag(repo))
    items["items"][7]["evidence"] = "x"
    items["items"][9]["status"] = "done"  # item 10
    p.write_text(json.dumps(items))
    _refused(repo, "already marked done", _commit_and_tag(repo, "model-freeze-3"))


def test_refuses_a_dirty_tree(syn):
    repo = syn()
    (repo / "stray.txt").write_text("x")
    _refused(repo, "clean")


def test_refuses_a_proposed_case_definition(syn):
    repo = syn()
    p = repo / f"validation/retrocasts/cases/{F.CASE_IDS[0]}.json"
    p.write_text(json.dumps({**json.loads(p.read_text()), "status": "proposed, awaiting Paul"}))
    _refused(repo, "definition must be approved", _commit_and_tag(repo))


def test_refuses_a_proposed_definition_in_fresh_cases(syn):
    repo = syn()
    p = repo / "validation/retrocasts/fresh_cases.json"
    fc = json.loads(p.read_text())
    fc["cases"][1]["proposed_definition"] = {"status": "proposed, awaiting Paul"}
    p.write_text(json.dumps(fc))
    _refused(repo, "approval is recorded first", _commit_and_tag(repo))


def test_refuses_a_case_pre_registered_before(syn):
    repo = syn()
    p = repo / f"validation/retrocasts/{F.CASE_IDS[1]}/prereg.json"
    p.write_text("{}")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "old")
    p.unlink()
    _refused(repo, "pre-registered once", _commit_and_tag(repo))


def test_refuses_as_of_tables_that_differ_from_the_record(syn):
    repo = syn()
    t = repo / F.ASOF_DEFAULT / F.CASE_IDS[0] / "treasury_yields_annual.parquet"
    pl.DataFrame({"geoid": ["99001"], "year": [2019], "value": [9.0]}).write_parquet(t)
    _refused(repo, "differ from asof_archive.json")


def test_restores_a_missing_as_of_folder_from_its_archive(syn):
    repo = syn()
    import shutil
    shutil.rmtree(repo / F.ASOF_DEFAULT / F.CASE_IDS[1])
    summary, calls = _run(repo)
    assert calls.prereg == list(F.CASE_IDS)
    assert (repo / F.ASOF_DEFAULT / F.CASE_IDS[1] / "asof_manifest.json").exists()


def test_refuses_an_as_of_folder_holding_a_sealed_county_year(syn):
    repo = syn()
    c = F.CASE_IDS[0]  # sealed 99001 from 2021; the folder is cut at 2019
    folder = repo / F.ASOF_DEFAULT / c
    t = folder / "permits_county_annual.parquet"
    pl.DataFrame({"geoid": ["99001", "99001"], "year": [2019, 2021], "value": [1.0, 1.0]}).write_parquet(t)
    man = json.loads((folder / "asof_manifest.json").read_text())
    man["tables"]["permits_county_annual"]["sha256"] = F.sha256_file(t)
    (folder / "asof_manifest.json").write_text(json.dumps(man))
    rp = repo / f"validation/retrocasts/{c}/{F.RECORD}"
    rec = json.loads(rp.read_text())
    rec["tables"]["permits_county_annual"]["sha256"] = F.sha256_file(t)
    rec["tables_digest"] = rec["refit"]["as_of_tables_digest"] = F._tables_digest(rec["tables"])
    rp.write_text(json.dumps(rec))
    _refused(repo, "vintage or seal check", _commit_and_tag(repo))


def test_refuses_a_refit_whose_code_changed_or_whose_file_differs(syn):
    repo = syn()
    (repo / "model").mkdir()
    (repo / "model/baseline.ts").write_text("// changed\n")
    _refused(repo, "changed since", _commit_and_tag(repo))
    repo2 = syn()
    (repo2 / f"validation/retrocasts/{F.CASE_IDS[0]}/baseline_range_errors.json").write_text("{}\n")
    _refused(repo2, "differs from the refit record", _commit_and_tag(repo2))


def test_refuses_a_refit_recorded_as_differing_from_the_committed_file(syn):
    repo = syn()
    rp = repo / f"validation/retrocasts/{F.CASE_IDS[1]}/{F.RECORD}"
    rec = json.loads(rp.read_text())
    rec["refit"]["ok"] = False
    rp.write_text(json.dumps(rec))
    _refused(repo, "no clean refit", _commit_and_tag(repo))


def test_success_commits_pushes_and_writes_the_email_without_printing_values_or_loading_outcomes(syn, monkeypatch, capsys):
    from pipeline import retrocast_outcomes as O
    for name in [n for n in dir(O) if not n.startswith("_") and callable(getattr(O, n))]:
        monkeypatch.setattr(O, name, lambda *a, **k: (_ for _ in ()).throw(AssertionError("outcome loader called")))
    monkeypatch.setattr(R, "score", lambda *a, **k: (_ for _ in ()).throw(AssertionError("score called")))
    repo = syn()
    summary, calls = _run(repo)
    out = capsys.readouterr().out
    for v in ("10.0", "20.0", "40.0", "80.0"):  # the synthetic forecasts
        assert v not in out
    email = (repo / summary["email"]).read_text()
    for c in F.CASE_IDS:
        assert f"validation/retrocasts/{c}/prereg.json" in email
        assert F.sha256_file(repo / f"validation/retrocasts/{c}/prereg.json") in email
    assert "P10 / P50 / P90: 10.0 / 20.0 / 40.0" in email and summary["prereg_commit"] in email
    assert "Branch: main" in email and "Push time (UTC): 2026-12-01T12:00:00+00:00" in email
    assert "@" not in email  # no address in the email text
    remote = repo.parent / "remote.git"
    assert _git(remote, "rev-parse", "main") == summary["proof_commit"]
    assert _git(repo, "show", "--stat", "--format=%s", summary["prereg_commit"]).count("prereg.json") == 2
    assert "make prereg-fresh" in (repo / "docs/AI-USE-LOG.md").read_text()
    # A second run refuses: both cases are pre-registered.
    _git(repo, "tag", "-a", "model-freeze-again", "-m", "x")
    again = Calls()
    with pytest.raises(SystemExit, match="pre-registered once"):
        _run(repo, "model-freeze-again", again)
    assert again.prereg == []


def test_the_command_never_imports_an_outcome_loader():
    src = Path(F.__file__).read_text()
    assert "retrocast_outcomes" not in src and "R.score" not in src and "may_load_outcomes" not in src


def test_archive_is_byte_reproducible_and_restores(tmp_path):
    for n, mtime in (("a", 1_000_000), ("b", 2_000_000)):
        d = tmp_path / n / "case"
        d.mkdir(parents=True)
        for name, body in (("t1.parquet", b"one"), ("sub/t2.json", b"two")):
            (d / name).parent.mkdir(parents=True, exist_ok=True)
            (d / name).write_bytes(body)
            os.utime(d / name, (mtime, mtime))
    a = F.deterministic_archive(tmp_path / "a/case", tmp_path / "x/a.tar.gz")
    b = F.deterministic_archive(tmp_path / "b/case", tmp_path / "x/b.tar.gz")
    assert a["sha256"] == b["sha256"] and (tmp_path / "x/a.tar.gz").read_bytes() == (tmp_path / "x/b.tar.gz").read_bytes()
    F.restore_archive(tmp_path / "x/a.tar.gz", tmp_path / "restored")
    assert (tmp_path / "restored/case/sub/t2.json").read_bytes() == b"two"


def test_email_text_carries_every_field_paul_asked_for():
    t = F.email_text("model-freeze-x", "abc", "phase3/cross-validation", "2026-12-01T12:00:00+00:00",
                     [{"case_id": "c", "commit": "def", "path": "validation/retrocasts/c/prereg.json", "sha256": "f" * 64,
                       "forecast_80pct": {"p10": 1, "p50": 2, "p90": 3}}])
    for s in ("Commit hash: def", "Branch: phase3/cross-validation", "Push time (UTC): 2026-12-01T12:00:00+00:00",
              "Path: validation/retrocasts/c/prereg.json", "P10 / P50 / P90: 1 / 2 / 3", "SHA-256: " + "f" * 64):
        assert s in t


def test_status_lists_requirements_without_values(syn, capsys):
    repo = syn()
    with F.bound_to(repo):
        rows = F.status()
    assert all(r["ready"] for r in rows if "signing key" not in r["what"])
    assert {r["what"].split(":")[0] for r in rows if ":" in r["what"]} >= set(F.CASE_IDS)


def test_the_real_cases_and_seals_cover_both_fresh_cases():
    fc = json.loads(R.FRESH.read_text())
    assert set(F.CASE_IDS) <= {c["id"] for c in fc["cases"]} and set(fc["pass_fail_rule"]["applies_to"]) == set(F.CASE_IDS)
    seals = {r["prefix"]: (r["from"], r["case_id"]) for r in json.loads((R.ROOT / "validation/sealed_county_years.json").read_text())["counties"]}
    assert seals["37183"] == (2021, F.CASE_IDS[0]) and seals["37063"] == (2021, F.CASE_IDS[0]) and seals["26081"] == (2018, F.CASE_IDS[1])


def test_committed_as_of_records_pass_their_own_checks():
    """Records only (no table is read here): each case's vintage and seal checks were ok when it was built."""
    for c in F.CASE_IDS:
        p = R.CASE_OUT / c / F.RECORD
        if not p.exists():
            continue
        rec = json.loads(p.read_text())
        assert rec["checks"]["ok"] and rec["checks"]["own_sealed_county_year_rows"] == 0
        assert rec["checks"]["place_last_year"] < rec["checks"]["place_first_sealed_year"]
        assert rec["as_of_date"] == json.loads((R.CASES / f"{c}.json").read_text())["as_of_date"]


# --- Review follow-ups ------------------------------------------------------------------------------------------------
def test_refuses_without_an_approval_record_or_an_overlay(syn):
    repo = syn()
    p = repo / f"validation/retrocasts/cases/{F.CASE_IDS[0]}.json"
    c = json.loads(p.read_text())
    p.write_text(json.dumps({k: v for k, v in c.items() if k != "approved"}))
    _refused(repo, "no approval record", _commit_and_tag(repo))
    p.write_text(json.dumps({**c, "approved": {"by": "Paul", "on": "2026-11-30", "decision": "D-901"}}))  # not in DECISIONS.md
    _refused(repo, "no approval record", _commit_and_tag(repo, "model-freeze-3"))
    repo2 = syn()
    (repo2 / f"validation/retrocasts/{F.CASE_IDS[1]}/overlay.yaml").unlink()
    _refused(repo2, "no overlay.yaml", _commit_and_tag(repo2))


def test_refuses_a_refit_after_the_case_file_changed(syn):
    repo = syn()
    p = repo / f"validation/retrocasts/cases/{F.CASE_IDS[0]}.json"
    p.write_text(json.dumps({**json.loads(p.read_text()), "scoring_rule": "edited"}))
    _refused(repo, "case file or overlay changed", _commit_and_tag(repo))


def test_refuses_when_two_freeze_tags_name_head(syn):
    repo = syn()
    _git(repo, "tag", "-a", "model-freeze-other", "-m", "x")
    _refused(repo, "exactly one", "model-freeze-other")
    _refused(repo, "exactly one")


def test_the_hold_aside_is_needed_and_a_failed_attempt_blocks_a_silent_rerun(syn):
    repo = syn()
    calls = Calls()

    def second_fails(case_id, log):
        if case_id == F.CASE_IDS[1]:
            raise SystemExit("second prereg failed")
        calls.prereg_fn(case_id, log)

    with F.bound_to(repo), pytest.raises(SystemExit, match="second prereg failed"):
        F.run("model-freeze-synthetic", prereg_fn=second_fails, timestamp_fn=calls.stamp_fn, now=lambda: F.SYNTH_TIME)
    assert (repo / F.WORK_DIR / "model-freeze-synthetic/hold" / F.CASE_IDS[0] / "prereg.json").exists()  # kept, not deleted
    _refused(repo, "earlier pre-registration attempt")
    # Without the hold-aside the second prereg would meet a dirty validation/ and refuse, as the real one does.
    (repo / f"validation/retrocasts/{F.CASE_IDS[0]}/prereg.json").write_text("{}")
    with F.bound_to(repo), pytest.raises(SystemExit, match="commit code"):
        F.synthetic_prereg(F.CASE_IDS[1], repo / "x.log")


def test_a_rejected_push_leaves_the_local_commit_and_no_email(syn):
    repo = syn()
    remote = repo.parent / "remote.git"
    (remote / "hooks/pre-receive").write_text("#!/bin/sh\nexit 1\n")
    (remote / "hooks/pre-receive").chmod(0o755)
    calls = Calls()
    with pytest.raises(SystemExit, match="push failed"):
        _run(repo, calls=calls)
    assert calls.stamp == [] and not list((repo / F.WORK_DIR).glob("*/email.txt"))
    assert "Pre-register" in _git(repo, "log", "-1", "--format=%s")


def test_a_failed_timestamp_is_reported_after_the_email(syn):
    repo = syn()
    calls = Calls()
    with F.bound_to(repo), pytest.raises(SystemExit, match="timestamp failed"):
        F.run("model-freeze-synthetic", prereg_fn=calls.prereg_fn, timestamp_fn=lambda c, log: False, now=lambda: F.SYNTH_TIME)
    assert list((repo / F.WORK_DIR).glob("*/email.txt"))


def test_the_freeze_tag_is_pushed_with_the_pre_registration(syn):
    repo = syn()
    _run(repo)
    assert _git(repo.parent / "remote.git", "cat-file", "-t", "refs/tags/model-freeze-synthetic") == "tag"


def test_refuses_another_cases_sealed_row_in_a_state_the_run_reads_and_foreign_place_rows(syn):
    repo = syn()
    c = F.CASE_IDS[0]
    folder = repo / F.ASOF_DEFAULT / c
    seals = repo / "validation/sealed_county_years.json"
    s = json.loads(seals.read_text())
    s["counties"].append({"prefix": "06001", "from": 2000, "case_id": "other"})
    seals.write_text(json.dumps(s))
    t = folder / "permits_county_annual.parquet"
    pl.DataFrame({"geoid": ["99001", "06001"], "year": [2019, 2019], "value": [1.0, 1.0]}).write_parquet(t)
    with F.bound_to(repo):
        case = json.loads((repo / f"validation/retrocasts/cases/{c}.json").read_text())
        assert not F.seal_and_vintage_check(case, folder)["ok"]
        pl.DataFrame({"geoid": ["99001"], "year": [2019], "value": [1.0]}).write_parquet(t)
        pl.DataFrame({"geoid": ["9900100", "9900999"], "year": [2019, 2019], "units_2": [1, 1], "units_34": [1, 1]}).write_parquet(folder / "permits_place_annual.parquet")
        assert not F.seal_and_vintage_check(case, folder)["place_rows_only_the_case_place"]


def test_refuses_a_stray_table_in_the_as_of_folder(syn):
    repo = syn()
    pl.DataFrame({"x": [1]}).write_parquet(repo / F.ASOF_DEFAULT / F.CASE_IDS[1] / "extra_table.parquet")
    _refused(repo, "differ in name")


def test_run_ts_reference_states_are_covered_by_the_seal_check():
    import re
    src = (R.ROOT / "cli/run.ts").read_text()
    consts = dict(re.findall(r'const (REFERENCE_FIPS|FLORIDA_FIPS|TOD_ANCHOR_GEOID|MM_REFERENCE_GEOID) = "(\d+)"', src))
    assert len(consts) == 4 and {v[:2] for v in consts.values()} <= set(F.RUN_READS_STATES)
    # every filter of the permit table keys on its own state or one of these constants
    for line in re.findall(r"permits\.filter\(\(r\) => ([^)]*)\)", src):
        assert "stateFips" in line or any(k in line for k in consts), line


def test_d203_raleigh_uses_the_acs_release_public_on_its_as_of_date_and_signing_is_not_required(syn):
    import datetime as dt
    assert R.acs_vintage(dt.date(2020, 12, 31)) == 2019  # ACS 2015-2019 came out 2020-12-10
    assert R.acs_vintage(dt.date(2020, 12, 10)) == 2018  # release day itself: not yet
    assert json.loads((R.CASES / f"{F.CASE_IDS[0]}.json").read_text())["as_of_date"] == "2020-12-31"
    repo = syn()
    with F.bound_to(repo):
        row = next(r for r in F.status() if r["what"].startswith("signing key"))
    assert row["ready"] and "not required" in row["what"]


def test_refit_replacement_needs_a_ruling_and_keeps_its_hashes(syn, monkeypatch, capsys):
    repo = syn()
    c = F.CASE_IDS[1]
    target = repo / f"validation/retrocasts/{c}/baseline_range_errors.json"

    def fake_refit(case_id):  # writes a different file into the scratch folder
        (R.CASE_OUT / case_id / "baseline_range_errors.json").write_text('{"regenerated": 1}\n')

    monkeypatch.setattr(R, "refit", fake_refit)
    with F.bound_to(repo):
        for args in ((False, "D-900", [c], [c]), (True, None, [c], [c]), (True, "D-900", [], [c]), (True, "D-901", [c], [c])):
            with pytest.raises(SystemExit):
                F.check_replace_ruling(*args)
        F.check_replace_ruling(True, "D-900", [c], [c])
        old = F.sha256_file(target)
        kept = F._refit(c, repo / "x.log")
        assert kept["status"]["baseline_range_errors.json"] == "differs" and F.sha256_file(target) == old
        rec = F._refit(c, repo / "x.log", ("baseline_range_errors.json",), "D-900")
        r = rec["files"]["baseline_range_errors.json"]["replaced"]
        assert r == {"old_sha256": old, "new_sha256": F.sha256_file(target), "ruling": "D-900"}
        again = F._refit(c, repo / "x.log", prior=rec)  # a later refit keeps the replacement record
        assert again["status"]["baseline_range_errors.json"] == "matches committed"
        assert again["files"]["baseline_range_errors.json"]["replaced"] == r
    import re
    out = [ln for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    assert out and all(re.fullmatch(rf"{c}: baseline_range_errors\.json regenerated: old sha256 [0-9a-f]{{64}}, new sha256 [0-9a-f]{{64}}", ln) for ln in out)


def test_refuses_a_proposed_overlay(syn):
    repo = syn()
    p = repo / f"validation/retrocasts/{F.CASE_IDS[0]}/overlay.yaml"
    p.write_text(p.read_text() + 'status: "Draft"\n')  # any status field blocks, whatever its wording
    _refused(repo, "overlay must be approved", _commit_and_tag(repo))
    with F.bound_to(repo):
        assert any(r["what"].endswith("refit overlay present") and not r["ready"] for r in F.status())


def test_fresh_overlays_hold_only_consumable_case_facts():
    """D-253/D-255: the model settings and the single-family-only share come from production; Raleigh keeps its own
    pre-reform parking minimum (2, a fixed rule value); Grand Rapids' overlay is empty, its two ordinance parking values
    recorded as facts production cannot apply by building type (validation/overlay_field_classes.json)."""
    import json
    import yaml
    ra = yaml.safe_load((R.CASE_OUT / F.CASE_IDS[0] / "overlay.yaml").read_text())
    gr = yaml.safe_load((R.CASE_OUT / F.CASE_IDS[1] / "overlay.yaml").read_text())
    assert ra["version"] == f"retrocast-refit-{F.CASE_IDS[0]}"
    assert [p["id"] for p in ra["parameters"]] == ["parking_spaces_required_per_unit"]
    q = ra["parameters"][0]
    assert q["value"] == 2 and q["evidence"] == "rule" and q["distribution"]["type"] == "fixed"
    assert gr["parameters"] == []
    rec = json.loads((R.ROOT / "validation/overlay_field_classes.json").read_text())["recorded_case_facts_not_consumed"][F.CASE_IDS[1]]
    assert (rec["parking_two_family_per_unit"]["value"], rec["parking_multiple_family_per_unit"]["value"]) == (2.0, 1.5)
    assert "status" not in ra and "status" not in gr  # both approved as they stand, case facts only (D-275)


def test_refuses_without_a_committed_effect_estimation_spec(syn):
    """D-229: the effect-estimation specification is committed and complete before any pre-registration."""
    repo = syn()
    (repo / F.EFFECT_SPEC).unlink()
    _refused(repo, "effect-estimation specification", model=_commit_and_tag(repo))
    repo = syn()
    spec = json.loads((repo / F.EFFECT_SPEC).read_text())
    del spec["cases"][F.CASE_IDS[1]]
    (repo / F.EFFECT_SPEC).write_text(json.dumps(spec))
    _refused(repo, "incomplete", model=_commit_and_tag(repo))


def test_refuses_without_a_committed_pre_period_donor_list(syn):
    """D-274: each case's donor list is committed, built under the committed effect spec, from pre-period years only."""
    case = F.CASE_IDS[0]
    rel = f"validation/retrocasts/{case}/{F.EFFECT_DONORS}"
    repo = syn()
    (repo / rel).unlink()
    _refused(repo, "no validation/retrocasts/.*effect_donors.json", model=_commit_and_tag(repo))
    repo = syn()
    rec = json.loads((repo / rel).read_text())
    rec["spec_sha256"] = "0" * 64
    (repo / rel).write_text(json.dumps(rec))
    _refused(repo, "not built for this case under the committed effect spec", model=_commit_and_tag(repo))
    repo = syn()
    rec = json.loads((repo / rel).read_text())
    rec["pre_period"][1] = rec["reform_year"]
    (repo / rel).write_text(json.dumps(rec))
    _refused(repo, "reaches past the pre-period", model=_commit_and_tag(repo))


def test_the_real_effect_spec_covers_both_cases_and_every_required_field():
    spec = json.loads((Path(__file__).resolve().parents[2] / F.EFFECT_SPEC).read_text())
    assert set(F.CASE_IDS) <= set(spec["cases"]) and all(k in spec["common"] for k in F.EFFECT_SPEC_KEYS)


def test_a_candidate_tag_is_not_a_freeze_and_may_share_the_freeze_commit(syn):
    """D-234: model-freeze-candidate-* tags do not count (D-229), so a candidate on the freeze commit does not block
    the real tag, and a candidate alone is refused."""
    repo = syn()
    _git(repo, "tag", "-a", "model-freeze-candidate-3", "-m", "rehearsal")
    _refused(repo, "candidate tags are not a freeze", "model-freeze-candidate-3")
    summary, calls = _run(repo)  # the real tag plus a candidate on the same commit
    assert calls.prereg == list(F.CASE_IDS)
    assert R.freeze_tag_of(_git(repo, "rev-parse", "model-freeze-synthetic^{commit}"), repo) == "model-freeze-synthetic"


# --- Protocol v2 fields (P7 section 11; D-270) ----------------------------------------------------------------------
def test_each_pre_registration_carries_v2_fields_that_pass_p7s_check(syn):
    from pipeline import protocol_v2 as P2
    repo = syn()
    _run(repo)
    for c in F.CASE_IDS:
        doc = json.loads((repo / f"validation/retrocasts/{c}/prereg.json").read_text())
        assert doc["label"] == "fresh"  # D-083's label stays at the top level; the v2 registration is nested
        reg = P2.registration_of(doc)
        assert reg is doc["registration_v2"] and P2.check_registration(reg) == []
        assert reg["blind_test"] == "P9" and reg["gate"] == "report_only" and reg["adequacy"]["pass_possible"] is None
        assert reg["holdout"]["episodes"][0]["id"] == c and reg["holdout"]["episodes"][0]["status"] == "sealed"
        assert all(y > reg["holdout"]["episodes"][0]["reform_year"] for y in reg["holdout"]["episodes"][0]["post_years"])


def test_refuses_before_any_model_run_when_the_v2_fields_fail(syn):
    repo = syn()
    p = repo / F.V2_FIELDS
    spec = json.loads(p.read_text())
    spec["common"]["gate"] = "noninferiority"  # v2 gating: against D-273 (D-083 decides) and unreachable under P7
    p.write_text(json.dumps(spec))
    _commit_and_tag(repo, "model-freeze-9")
    _refused(repo, "protocol v2 registration check fails", "model-freeze-9")


def test_the_real_cases_v2_fields_pass_without_reading_a_value():
    """Settings, case files and the committed as-of records' table statuses only."""
    from pipeline import protocol_v2 as P2
    for c in F.CASE_IDS:
        rec = json.loads((R.CASE_OUT / c / F.RECORD).read_text())
        reg = F.v2_fields(R.load_case(c), rec["tables"], "2026-10-22", None)
        assert F.v2_problems(reg, c) == []
        assert c in P2.load_protocol()["sealing"]["sealed_cases"] and reg["blind_test"] == "P9"  # a sealed case: blind test only
        not_rt = [t for t, v in rec["tables"].items() if v["status"] != "real_time"]
        assert reg["vintage_label"] == ("revised-history diagnostic" if not_rt else "strict")
        assert reg["draft"]["sha256"] == F.sha256_file(R.ROOT / reg["draft"]["path"])


def test_v2_never_gates_d083_decides():
    """Paul 2026-10-22 (D-273): D-083's rule is the verdict; v2 is reported beside it."""
    rec = json.loads((R.CASE_OUT / F.CASE_IDS[0] / F.RECORD).read_text())
    reg = F.v2_fields(R.load_case(F.CASE_IDS[0]), rec["tables"], "2026-10-22", None)
    assert reg["gate"] == "report_only" and reg["gating"] == [] and "D-083" in reg["verdict"]
    assert any("never gating" in e for e in F.v2_problems({**reg, "gating": ["A"]}, F.CASE_IDS[0]))


def test_refuses_when_a_pinned_input_is_missing_or_differs(syn):
    """D-280: the pre-registration checks the freeze manifest before any model run."""
    repo = syn()
    (repo / "data/processed/pinned.bin").write_bytes(b"changed\n")
    _refused(repo, "pinned input of the freeze manifest")
    (repo / "data/processed/pinned.bin").unlink()
    _refused(repo, "missing")


# --- D-280: stage, then publish exactly what Paul approved --------------------------------------------------------------
def _stage(repo, calls=None):
    calls = calls or Calls()
    with F.bound_to(repo):
        return F.run("model-freeze-synthetic", prereg_fn=calls.prereg_fn, timestamp_fn=calls.stamp_fn, now=lambda: F.SYNTH_TIME, mode="stage"), calls


def _publish(repo, approved, calls=None):
    calls = calls or Calls()
    with F.bound_to(repo):
        return F.run("model-freeze-synthetic", prereg_fn=calls.prereg_fn, timestamp_fn=calls.stamp_fn, now=lambda: F.SYNTH_TIME,
                     mode="publish", approved=approved), calls


def test_stage_writes_everything_outside_the_tree_and_commits_and_pushes_nothing(syn, capsys):
    repo = syn()
    head, remote_head = _git(repo, "rev-parse", "HEAD"), _git(repo.parent / "remote.git", "rev-parse", "main")
    summary, calls = _stage(repo)
    assert calls.prereg == list(F.CASE_IDS) and calls.stamp == []
    assert _git(repo, "rev-parse", "HEAD") == head and _git(repo, "status", "--porcelain") == ""
    assert _git(repo.parent / "remote.git", "rev-parse", "main") == remote_head and not _git(repo, "tag", "--list", "prereg/*")
    d = repo / summary["staged"]
    assert not list(repo.glob("validation/retrocasts/*/prereg.json"))
    assert set(summary["files"]) == {f"{c}/prereg.json" for c in F.CASE_IDS} | {"email_draft.txt"}
    assert all(F.sha256_file(d / k) == v for k, v in summary["files"].items())
    out = capsys.readouterr().out
    assert "10.0" not in out and "40.0" not in out  # no forecast value printed
    assert "P10 / P50 / P90: 10.0 / 20.0 / 40.0" in (d / "email_draft.txt").read_text()


def test_a_second_stage_or_a_one_step_run_after_staging_refuses(syn):
    repo = syn()
    _stage(repo)
    with pytest.raises(SystemExit, match="earlier pre-registration attempt"):
        _stage(repo)
    with pytest.raises(SystemExit, match="earlier pre-registration attempt"):
        _run(repo)


def test_publish_refuses_without_the_approved_hash_or_with_a_changed_file(syn):
    repo = syn()
    summary, _ = _stage(repo)
    for bad in (None, "", "0" * 64):
        calls = Calls()
        with pytest.raises(SystemExit, match="approved|nothing published"):
            _publish(repo, bad, calls)
        assert calls.prereg == [] and calls.stamp == []
    d = repo / summary["staged"]
    f = d / f"{F.CASE_IDS[0]}/prereg.json"
    original = f.read_bytes()
    f.write_bytes(original.replace(b"10.0", b"11.0"))
    with pytest.raises(SystemExit, match="changed since staging"):
        _publish(repo, summary["manifest_sha256"])
    f.write_bytes(original)
    assert _git(repo, "status", "--porcelain") == "" and not list(repo.glob("validation/retrocasts/*/prereg.json"))


def test_publish_commits_and_pushes_exactly_the_staged_files_without_a_model_run(syn):
    repo = syn()
    summary, _ = _stage(repo)
    d = repo / summary["staged"]
    pub, calls = _publish(repo, summary["manifest_sha256"])
    assert calls.prereg == [] and calls.stamp == list(F.CASE_IDS)  # no second forecast; stamped once
    for c in F.CASE_IDS:
        assert F.sha256_file(repo / f"validation/retrocasts/{c}/prereg.json") == summary["files"][f"{c}/prereg.json"] == pub["prereg_sha256"][c]
    assert _git(repo.parent / "remote.git", "rev-parse", "main") == pub["proof_commit"]
    assert _git(repo.parent / "remote.git", "tag", "--list", "model-freeze-synthetic") == "model-freeze-synthetic"
    assert (d / "manifest.json").exists()  # the approved record stays


def test_publish_refuses_a_manifest_that_does_not_list_exactly_the_staged_files(syn):
    repo = syn()
    summary, _ = _stage(repo)
    d = repo / summary["staged"]
    man = json.loads((d / "manifest.json").read_text())
    del man["files"][f"{F.CASE_IDS[1]}/prereg.json"]
    (d / "manifest.json").write_text(json.dumps(man))
    with pytest.raises(SystemExit, match="exactly the two pre-registrations"):
        _publish(repo, F.sha256_file(d / "manifest.json"))  # even with the tampered manifest's own hash
    assert _git(repo, "status", "--porcelain") == ""


def test_publish_refuses_a_deleted_file_another_commit_or_a_dirty_tree_and_leaves_the_tree_clean(syn):
    repo = syn()
    summary, _ = _stage(repo)
    d, ok = repo / summary["staged"], summary["manifest_sha256"]
    (d / "email_draft.txt").rename(d / "email_draft.bak")
    with pytest.raises(SystemExit, match="missing or changed"):
        _publish(repo, ok)
    (d / "email_draft.bak").rename(d / "email_draft.txt")
    (repo / "docs/extra.md").write_text("x")
    with pytest.raises(SystemExit, match="clean"):
        _publish(repo, ok)
    (repo / "docs/extra.md").unlink()
    _git(repo, "commit", "-q", "--allow-empty", "-m", "later")
    _git(repo, "tag", "-a", "-f", "model-freeze-synthetic", "-m", "moved")
    with pytest.raises(SystemExit, match="not model-freeze-synthetic at"):
        _publish(repo, ok)
    assert _git(repo, "status", "--porcelain") == "" and not list(repo.glob("validation/retrocasts/*/prereg.json"))


def test_after_a_publish_no_second_publish_or_stage_and_no_value_printed(syn, capsys):
    repo = syn()
    summary, _ = _stage(repo)
    capsys.readouterr()
    _publish(repo, summary["manifest_sha256"])
    out = capsys.readouterr().out
    assert "10.0" not in out and "40.0" not in out
    # HEAD has moved past the tag (the prereg and proof commits), and the prereg files are in history: both refuse
    with pytest.raises(SystemExit, match="does not point at HEAD|pre-registered once"):
        _publish(repo, summary["manifest_sha256"])
    with pytest.raises(SystemExit, match="does not point at HEAD|pre-registered once|earlier pre-registration"):
        _stage(repo)
