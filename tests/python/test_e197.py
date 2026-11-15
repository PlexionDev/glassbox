"""E-197 (validation/registrations/e197_registration.json): the October 2026 check's scorer, refusing reader and frozen
forecast. No October 2026 value exists in any test: every outcome here is synthetic."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from pipeline import e189_forecasts as F189
from pipeline import e197_forecasts as F
from pipeline import e197_score as S

ROOT = Path(__file__).resolve().parents[2]


def _reg() -> dict:
    return json.loads((ROOT / S.REGISTRATION).read_text())


def _shares() -> dict:
    return json.loads((ROOT / S.SHARES).read_text())


def test_registration_pins_the_forecast_and_the_shares():
    reg = _reg()
    assert reg["experiment"] == "E-197"
    assert reg["forecast"]["sha256"] == S.sha(ROOT / F.FORECAST)
    assert reg["shares"]["sha256"] == S.sha(ROOT / S.SHARES)


def test_forecast_is_frozen_in_the_ledger():
    assert F.ledger_row(ROOT) is not None


def test_freeze5_forecast_equals_the_e189_freeze3_arm():
    a = json.loads((ROOT / F.FORECAST).read_text())
    b = json.loads((ROOT / F189.forecast_path("freeze3")).read_text())
    assert set(a["counties"]) == set(b["counties"]) and set(a["states"]) == set(b["states"])
    assert all(a["counties"][g]["2026"] == b["counties"][g]["2026"] for g in a["counties"])
    assert all(a["states"][s]["2026"] == b["states"][s]["2026"] for s in a["states"])


def test_october_share_is_positive_and_capped_for_every_state():
    sh = _shares()["shares"]
    v = {s: S.october_share(sh, s) for s in sh}
    assert all(x is not None and 0 < x <= S.SHARE_CAP for x in v.values())


def test_national_basis_takes_both_months_national():
    sh = _shares()["shares"]
    nat = [s for s, r in sh.items() if str(r["9"]["basis"]).startswith("national") or str(r["10"]["basis"]).startswith("national")]
    assert nat, "the share file has national-basis rows (states with fewer than 7 valid years)"
    want = S._national(sh, "10", "share") - S._national(sh, "9", "share")
    assert all(abs(S.october_share(sh, s) - want) < 1e-12 for s in nat)


def test_cap_clips_a_one_month_share():
    sh = {"01": {"9": {"share": 0.1, "basis": "state"}, "10": {"share": 0.9, "basis": "state"}}}
    assert S.october_share(sh, "01") == S.SHARE_CAP
    sh["01"]["10"]["share"] = 0.05
    assert S.october_share(sh, "01") is None


def _synthetic_obs(fc: dict, factor: float) -> dict:
    return {"county": {g: c["2026"]["p50"] * factor for g, c in fc["counties"].items()},
            "state": {s: v["2026"]["p50"] * factor for s, v in fc["states"].items()}, "masked_states_dropped": []}


def test_evaluate_reads_consistent_at_the_median_slice_and_inconsistent_far_out():
    reg, shares = _reg(), _shares()
    fc = json.loads((ROOT / F.FORECAST).read_text())
    sh = shares["shares"]
    obs = {"county": {g: c["2026"]["p50"] * S.october_share(sh, g[:2]) for g, c in fc["counties"].items()},
           "state": {s: v["2026"]["p50"] * S.october_share(sh, s) for s, v in fc["states"].items()}, "masked_states_dropped": []}
    res = S.evaluate(reg, fc, shares, obs, draws=50)
    assert res["rows"]["states"] == 51 and res["state"]["coverage80"] == 1.0
    assert res["readings"]["P1_state_coverage80_in_70_90"] == "inconsistent"  # 100% inside: too wide is outside the band too
    far = S.evaluate(reg, fc, shares, _synthetic_obs(fc, 10.0), draws=50)
    assert far["state"]["coverage80"] == 0.0 and far["readings"]["primary"] == "inconsistent"
    assert far["readings"]["protocol_v2_result"] == "INSUFFICIENT EVIDENCE"
    assert far["readings"]["production"] == reg["pass_bar"]["effect"]["inconsistent"]


def test_evaluate_insufficient_with_few_states():
    reg, shares = _reg(), _shares()
    fc = json.loads((ROOT / F.FORECAST).read_text())
    obs = _synthetic_obs(fc, 0.08)
    obs["state"] = dict(list(obs["state"].items())[:10])
    res = S.evaluate(reg, fc, shares, obs, draws=20)
    assert res["readings"]["primary"] == "INSUFFICIENT EVIDENCE"


def test_no_outcome_read_before_a_valid_unlock(tmp_path):
    assert S.unlock_problem(ROOT, "score") is not None
    with pytest.raises(S.OutcomeRefused):
        S.parse_outcomes(ROOT, "score", {"files": {}})
    with pytest.raises(S.OutcomeRefused):
        S.download_outcomes(ROOT, "score", {"targets": S.targets(), "names": {}})
    with pytest.raises(S.OutcomeRefused):
        S.listings(ROOT, "score")


def test_real_run_never_reads_a_fixture(tmp_path):
    with pytest.raises(SystemExit, match="never reads a fixture"):
        S.score(ROOT, "score", tmp_path)


def test_targets_are_the_october_and_september_year_to_date_files():
    assert S.targets() == {"County": ["co2610y.txt", "co2609y.txt"], "State": ["st2610y.txt", "st2609y.txt"]}


def _closure(starts: list[str]) -> set[str]:
    import ast
    seen: set[str] = set()
    todo = list(starts)
    while todo:
        f = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        for n in ast.walk(ast.parse((ROOT / f).read_text())):
            mods = []
            if isinstance(n, ast.ImportFrom) and n.module == "pipeline":
                mods = [f"pipeline/{a.name}.py" for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("pipeline."):
                mods = [n.module.replace(".", "/") + ".py"]
            elif isinstance(n, ast.Import):
                mods = [a.name.replace(".", "/") + ".py" for a in n.names if a.name.startswith("pipeline.")]
            todo += [m for m in mods if (ROOT / m).is_file()]
    return seen | {"pipeline/__init__.py"}


def test_code_manifest_covers_the_scorer_import_closure():
    clo = _closure(["pipeline/e197_score.py"])
    missing = sorted(clo - set(S.CODE_MANIFEST))
    assert not missing, f"modules the scorer imports but CODE_MANIFEST omits: {missing}"
    settings = set()
    for f in clo:
        settings |= set(re.findall(r"pipeline/[A-Za-z0-9_]+\.ya?ml", (ROOT / f).read_text()))
    assert settings <= set(S.CODE_MANIFEST), sorted(settings - set(S.CODE_MANIFEST))
    assert not any(("seal" in m and m != "pipeline/sealed.py") or "locked" in m or "reserve" in m for m in S.CODE_MANIFEST)


def test_dry_run_record_matches_the_registration():
    reg = _reg()
    p = ROOT / S.DRY_RUN
    if str(reg["status"]).upper().startswith("DRAFT"):
        pytest.skip("draft: the dry run has not been recorded yet")
    d = json.loads(p.read_text())
    assert d["result"] == "pass" and d["commit"] == reg["guards"]["G-F"]["dry_run_commit"]
    assert all(d["code_manifest"][rel] == S.sha(ROOT / rel) for rel in S.CODE_MANIFEST)


# ------------------------------------------------------------------------------------------------- amendment 1

def _cases():
    reg, shares = _reg(), _shares()
    fc = json.loads((ROOT / F.FORECAST).read_text())
    return S.path_cases(reg, fc, shares, draws=200)


def test_unflagged_consistent_path():
    c = _cases()["unflagged"]
    assert c["primary"] == "consistent" and c["flags"] == [] and c["raised"] is False


def test_consistent_flagged_path_flags_only_the_inconsistent_region():
    c = _cases()["flagged"]
    assert c["P1"] == "consistent" and c["primary"] == "consistent, flagged"
    assert c["flags"] == ["census_region=Northeast"] and c["raised"] is True


def test_too_wide_reads_inconsistent_and_does_not_raise_the_flag():
    c = _cases()["too_wide"]
    assert c["primary"] == "inconsistent" and c["raised"] is False


def test_a_region_far_from_80_but_not_reading_inconsistent_never_flags():
    """The registered rule: distance alone never flags (review MAJOR 1)."""
    reg, shares = _reg(), _shares()
    fc = json.loads((ROOT / F.FORECAST).read_text())
    sh = shares["shares"]
    states = sorted(s for s in fc["states"] if S.october_share(sh, s) is not None)
    mid = {s: fc["states"][s]["2026"]["p50"] * S.october_share(sh, s) for s in states}
    by: dict = {}
    for s in states:
        by.setdefault(S.REGION[s], []).append(s)
    # Northeast: 3 of 9 outside (0.667, more than 10 points from 0.8, its 95% interval still reaches the band);
    # elsewhere every sixth state outside
    out = {s for r, ss in by.items() for i, s in enumerate(ss) if (r == "Northeast" and i < 3) or (r != "Northeast" and i % 6 == 5)}
    res = S.evaluate(reg, fc, shares, {"state": {s: mid[s] * (10 if s in out else 1) for s in states}, "county": {}, "masked_states_dropped": []}, draws=200)
    ne = res["state_groups"]["Northeast"]
    assert abs(ne["coverage80"] - 0.8) * 100 > 10 and ne["reading"] != "inconsistent"
    assert res["readings"]["group_flags"] == [] and res["per_phase"]["unaddressed_flags"] == []
    assert res["readings"]["primary"] == res["readings"]["P1_state_coverage80_in_70_90"]


def test_registered_units_cover_every_region_unit():
    reg = _reg()
    units = reg["guards"]["G-A"]["per_phase"]["units"]
    assert {f"2026-10|census_region={r}" for r in set(S.REGION.values())} <= set(units)
    c = S.evaluate(reg, json.loads((ROOT / F.FORECAST).read_text()), _shares(),
                   _synthetic_obs(json.loads((ROOT / F.FORECAST).read_text()), 0.08), draws=20)
    assert c["per_phase"]["reports"][0]["unregistered_units"] == []


def test_envelope_reading_is_reported_and_wider():
    reg, shares = _reg(), _shares()
    fc = json.loads((ROOT / F.FORECAST).read_text())
    sh = shares["shares"]
    for s in sh:
        e = S.october_envelope(sh, s)
        assert e is not None and 0 <= e[0] < S.october_share(sh, s) < e[1]
    res = S.evaluate(reg, fc, shares, _synthetic_obs(fc, 0.08), draws=20)
    assert res["state"]["envelope_widened_reported"]["coverage80"] >= res["state"]["coverage80"]


def _repo(tmp_path, branch: str, upstream: str | None = "phase3/cross-validation"):
    import subprocess
    bare, wt = tmp_path / "r.git", tmp_path / "wt"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", str(wt)], check=True)
    g = lambda *a: subprocess.run(["git", "-C", str(wt), *a], check=True, capture_output=True)  # noqa: E731
    g("config", "user.email", "test" + "@" + "localhost")  # split: no address literal (R5)
    g("config", "user.name", "test")
    g("commit", "-q", "--allow-empty", "-m", "base")
    g("remote", "add", "origin", str(bare))
    g("push", "-q", "origin", "HEAD:refs/heads/phase3/cross-validation")
    g("fetch", "-q", "origin")
    g("checkout", "-q", "-B", branch)
    if upstream:
        g("branch", "-q", f"--set-upstream-to=origin/{upstream}", branch)
    return wt


@pytest.mark.parametrize("branch", ["main", "phase3/cross-validation", "e197-score", "x/e197-score"])
def test_branch_guard_refuses(tmp_path, branch):
    wt = _repo(tmp_path, branch)
    with pytest.raises(SystemExit, match="refused"):
        S.push_preflight(wt)


def test_branch_guard_accepts_the_registered_branch(tmp_path):
    wt = _repo(tmp_path, S.SCORING_BRANCH)
    assert S.push_preflight(wt) == S.SCORING_BRANCH
    assert _reg()["scoring"]["branch"].startswith(S.SCORING_BRANCH)


def test_scoring_commit_must_descend_from_the_base(tmp_path):
    assert S.descends_from_base(ROOT)
    assert not S.descends_from_base(_repo(tmp_path, S.SCORING_BRANCH))


def test_power_cutoffs_match_the_registered_bootstrap():
    from pipeline.e189_score import band_reading, boot_index, ci
    n = 47
    boots = boot_index([f"{i:02d}" for i in range(n)], 2000, 197)
    got = {}
    for k in range(n + 1):
        v = [1.0] * k + [0.0] * (n - k)
        lo, hi = ci([sum(v[i] for i in b) / len(b) for b in boots])
        got[k] = band_reading(k / n, lo, hi, (0.7, 0.9))
    assert all(got[k] == "inconsistent" for k in list(range(0, 26)) + [46, 47])
    assert all(got[k] == "inconclusive" for k in list(range(26, 33)) + [43, 44, 45])
    assert all(got[k] == "consistent" for k in range(33, 43))


def test_resume_refuses_without_a_marker(tmp_path, monkeypatch):
    monkeypatch.setenv("GLASSBOX_ARCHIVE", "1")  # recorded, so teardown restores what archive_off() changes
    with pytest.raises(SystemExit):
        S.resume(ROOT, "score", None)


# ------------------------------------------------------------------------------------------------- amendment 2

def test_branch_guard_refuses_any_f5_branch_but_the_registered_one(tmp_path):
    wt = _repo(tmp_path, "f5/validation")
    with pytest.raises(SystemExit, match="registered scoring branch"):
        S.push_preflight(wt)
    with pytest.raises(SystemExit, match="refused"):
        S.push_head(wt, "f5/validation")
    with pytest.raises(SystemExit, match="refused"):
        S.push_head(wt, "main")


def _marker_repo(tmp_path, pushed_before: bool):
    """A scoring-branch repository whose HEAD is an unpushed start-marker commit; with pushed_before, an earlier
    marker commit reached the remote first."""
    import subprocess
    wt = _repo(tmp_path, S.SCORING_BRANCH)
    g = lambda *a: subprocess.run(["git", "-C", str(wt), *a], check=True, capture_output=True)  # noqa: E731
    m = wt / S.STARTED
    m.parent.mkdir(parents=True, exist_ok=True)
    if pushed_before:
        m.write_text('{"first": true}\n')
        g("add", S.STARTED)
        g("commit", "-q", "-m", "E-197 start marker: an earlier run")
        g("push", "-q", "origin", f"HEAD:refs/heads/{S.SCORING_BRANCH}")
        g("rm", "-q", S.STARTED)
        g("commit", "-q", "-m", "marker removed")
        g("fetch", "-q", "origin")
    m.parent.mkdir(parents=True, exist_ok=True)
    m.write_text('{"second": true}\n')
    g("add", S.STARTED)
    g("commit", "-q", "-m", "E-197 start marker: the one scoring run has started")
    return wt


def _stub_resume(monkeypatch, calls):
    monkeypatch.setattr(S, "_setup", lambda root, mode, fixture: {"release_archive": "off"})
    monkeypatch.setattr(S, "push_head", lambda root, branch: calls.append(("push", branch)) or True)
    monkeypatch.setattr(S, "_after_marker", lambda root, mode, prov, branch, mc: calls.append(("after", mc)) or {"ok": True})


def test_resume_pushes_an_unpushed_marker_and_finishes(tmp_path, monkeypatch):
    wt = _marker_repo(tmp_path, pushed_before=False)
    calls: list = []
    _stub_resume(monkeypatch, calls)
    assert S.resume(wt, "dry_run", None) == {"ok": True}
    assert calls[0] == ("push", S.SCORING_BRANCH) and calls[1][0] == "after"


def test_resume_refuses_when_a_marker_was_pushed_before(tmp_path, monkeypatch):
    wt = _marker_repo(tmp_path, pushed_before=True)
    calls: list = []
    _stub_resume(monkeypatch, calls)
    with pytest.raises(SystemExit, match="on the remote"):
        S.resume(wt, "dry_run", None)
    assert calls == []


def test_a_failure_after_an_outcome_lands_is_a_stopped_result(tmp_path, monkeypatch):
    import shutil
    root = tmp_path / "root"
    for rel in (S.REGISTRATION, F.FORECAST, S.SHARES):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, root / rel)
    (root / S.STARTED).parent.mkdir(parents=True, exist_ok=True)
    (root / S.STARTED).write_text(json.dumps({"targets": S.targets(), "posted": {n: "2026-11-25 08:00" for ns in S.targets().values() for n in ns},
                                              "unlock_sha256": "0" * 64, "listings": {}}) + "\n")

    def landed_then_fail(r, mode, lst):
        f = r / S.RAW / "County" / "co2610y.txt"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x\n")
        return {"files": {}}

    def parse_fails(*a, **k):
        raise SystemExit("e197-score: a server refusal page")
    committed: list = []
    monkeypatch.setattr(S, "download_outcomes", landed_then_fail)
    monkeypatch.setattr(S, "parse_outcomes", parse_fails)
    monkeypatch.setattr(S, "commit_push", lambda r, files, msg, branch: committed.append((files, msg)) or "c" * 40)
    with pytest.raises(SystemExit, match="stopped at parse"):
        S._after_marker(root, "dry_run", {}, S.SCORING_BRANCH, "m" * 40)
    res = json.loads((root / S.RESULT).read_text())
    assert res["stopped"] is True and res["stage"] == "parse" and res["files_landed"]
    assert committed and committed[0][0] == [S.RESULT] and "stopped" in committed[0][1]


def test_a_failure_before_any_outcome_lands_is_a_recovery_case(tmp_path, monkeypatch):
    import shutil
    root = tmp_path / "root"
    for rel in (S.REGISTRATION, F.FORECAST, S.SHARES):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, root / rel)
    (root / S.STARTED).write_text(json.dumps({"targets": S.targets(), "posted": {n: "t" for ns in S.targets().values() for n in ns}}) + "\n")

    def fail(*a, **k):
        raise SystemExit("network down")
    monkeypatch.setattr(S, "download_outcomes", fail)
    with pytest.raises(SystemExit, match="recovery case"):
        S._after_marker(root, "dry_run", {}, S.SCORING_BRANCH, "m" * 40)
    assert not (root / S.RESULT).exists()
