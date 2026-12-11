"""Tests for the registration lint of test guards G-A to G-G (tools/prereg_lint.py; Rules Gate R20; D-338)."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("prereg_lint", Path("tools/prereg_lint.py"))
lint = importlib.util.module_from_spec(spec)
sys.modules["prereg_lint"] = lint
spec.loader.exec_module(lint)

HEAD = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
FIXTURE = Path("tests/fixtures/prereg_lint/valid_registration.json")


def valid() -> dict:
    rec = json.loads(FIXTURE.read_text())
    rec["guards"]["G-F"]["dry_run_commit"] = HEAD
    return rec


def problems(rec) -> list[str]:
    return lint.lint_record(rec, lint.git_commit_exists())


def test_valid_fixture_passes():
    assert problems(valid()) == []


def test_no_guards_block_fails():
    rec = valid()
    del rec["guards"]
    assert problems(rec) == ["no guards block (G-A to G-G, D-338)"]


@pytest.mark.parametrize("gid", lint.GUARDS)
def test_each_missing_guard_fails(gid):
    rec = valid()
    del rec["guards"][gid]
    out = problems(rec)
    assert f"{gid}: missing" in out


# One failing fixture per guard: the required field removed or wrong.
BROKEN = {
    "G-A": (lambda g: g["G-A"].pop("per_phase"), "G-A: no per_phase spec"),
    "G-B": (lambda g: g["G-B"].pop("arms"), "G-B: no arms list"),
    "G-C": (lambda g: g["G-C"].pop("fallback_arm"), "G-C: no fallback_arm"),
    "G-D": (lambda g: g["G-D"].pop("coefficients"), "G-D: no coefficients list"),
    "G-E": (lambda g: g["G-E"].pop("component_audit"), "G-E: no component_audit table"),
    "G-F": (lambda g: g["G-F"].pop("dry_run_commit"), "G-F: dry_run_commit must be a 40-hex commit"),
    "G-G": (lambda g: g["G-G"].pop("review_record"), "G-G: review_record must be 'validation/reviews/<commit>.json'"),
}


@pytest.mark.parametrize("gid", sorted(BROKEN))
def test_each_guard_without_its_required_field_fails(gid):
    rec = valid()
    mutate, msg = BROKEN[gid]
    mutate(rec["guards"])
    assert msg in problems(rec)


def test_ga_unit_without_phase_and_unit_in_two_phases():
    rec = valid()
    rec["guards"]["G-A"]["per_phase"]["units"].append(2011)
    rec["guards"]["G-A"]["per_phase"]["phases"]["recovery"].append(2005)
    out = problems(rec)
    assert any("units with no phase: [2011]" in p for p in out)
    assert any("2005" in p and "onset" in p and "recovery" in p for p in out)


def test_ga_missing_margin_for_a_metric():
    rec = valid()
    del rec["guards"]["G-A"]["per_phase"]["margins"]["wis"]
    assert "G-A: no numeric margin for metric 'wis'" in problems(rec)


def test_gb_bundled_change_fails_unless_it_has_its_own_gate():
    rec = valid()
    rec["guards"]["G-B"]["arms"] = [{"id": "incumbent", "changes": []}, {"id": "bundle", "changes": ["C1", "C2"]}]
    rec["guards"]["G-C"] = {"primary_arm": "bundle", "fallback_arm": "incumbent"}
    out = problems(rec)
    assert any("'C1' has neither its own arm nor its own gate" in p for p in out)
    rec["guards"]["G-B"]["change_gates"] = {"C1": "coverage gate on C1 alone", "C2": "bias gate on C2 alone"}
    assert problems(rec) == []


def test_gc_fallback_must_be_a_declared_arm_other_than_primary():
    rec = valid()
    rec["guards"]["G-C"]["fallback_arm"] = "no_such_arm"
    assert "G-C: fallback_arm 'no_such_arm' is not an arm of G-B" in problems(rec)
    rec["guards"]["G-C"]["fallback_arm"] = "ranges_drift"
    assert "G-C: fallback_arm is the primary arm" in problems(rec)


def test_gd_hand_fixed_strength_fails():
    rec = valid()
    rec["guards"]["G-D"]["coefficients"][0] = {"name": "k", "source": "fixed", "value": 2,
                                               "horizons": ["1-5"], "tested_horizons": ["1-5"]}
    assert any("hand-fixed strength is not allowed" in p for p in problems(rec))


def test_gd_untested_horizon_fails():
    """E-188: k = 2 was set on years 1 to 5 and carried to 2.5 for years 2 to 6, a horizon never tested."""
    rec = valid()
    c = rec["guards"]["G-D"]["coefficients"][0]
    c["horizons"], c["tested_horizons"] = ["1-5", "2-6"], ["1-5"]
    assert any("untested horizons ['2-6'] (extrapolation)" in p for p in problems(rec))


def test_gd_estimated_needs_cap_and_reasoned_needs_sensitivity():
    rec = valid()
    del rec["guards"]["G-D"]["coefficients"][0]["cap"]
    del rec["guards"]["G-D"]["coefficients"][1]["sensitivity"]
    out = problems(rec)
    assert any("needs a numeric cap" in p for p in out)
    assert any("needs a sensitivity reading" in p for p in out)


def test_gd_empty_list_needs_reason():
    rec = valid()
    rec["guards"]["G-D"]["coefficients"] = []
    assert "G-D: empty coefficients list needs none_reason" in problems(rec)
    rec["guards"]["G-D"]["none_reason"] = "frozen forecasts; nothing is fitted"
    assert problems(rec) == []


def test_ge_passing_component_must_still_be_audited_in_every_phase():
    rec = valid()
    rec["guards"]["G-E"]["component_audit"] = [r for r in rec["guards"]["G-E"]["component_audit"]
                                               if not (r["component"] == "C2" and r["phase"] == "onset")]
    assert "G-E: component 'C2' has no audit row for phase 'onset'" in problems(rec)


def test_ge_row_needs_every_metric():
    rec = valid()
    del rec["guards"]["G-E"]["component_audit"][0]["readings"]["wis"]
    assert any("C1/onset has no development reading for 'wis'" in p for p in problems(rec))


def test_gf_dry_run_commit_must_exist_and_steps_complete():
    rec = valid()
    rec["guards"]["G-F"]["dry_run_commit"] = "0" * 40
    rec["guards"]["G-F"]["steps"] = ["commit", "push"]
    out = problems(rec)
    assert any("is not a commit in this repository" in p for p in out)
    assert "G-F: dry run steps missing ['gitleaks', 'branch_tracking', 'unlock']" in out


def test_gg_required_true():
    rec = valid()
    rec["guards"]["G-G"]["required"] = False
    assert "G-G: required must be true" in problems(rec)


def test_scope_grandfathers_and_drafts():
    assert lint.scope("validation/accuracy/e188_registration.json", {"experiment": "E-188"}) == "grandfathered"
    assert lint.scope("validation/registrations/e300_registration.json", {"experiment": "E-150"}) == "grandfathered"
    assert lint.scope("validation/registrations/x_registration.json", {"registered": "2026-11-06"}) == "grandfathered"
    assert lint.scope("validation/registrations/e189_registration.json",
                      {"experiment": "E-189", "status": "DRAFT, not registered"}) == "draft"
    assert lint.scope("validation/registrations/e189_registration_draft.json", {"experiment": "E-189"}) == "draft"
    assert lint.scope("validation/registrations/e189_registration.json", {"experiment": "E-189"}) == "lint"
    assert lint.scope("validation/registrations/x.json", {"registered": "2026-11-07"}) == "lint"


def test_is_registration_globs_and_exclusions():
    assert lint.is_registration("validation/registrations/e189_registration.json")
    assert lint.is_registration("validation/accuracy/e189_registration.json")
    assert lint.is_registration("validation/retrocasts/x/prereg.json")
    assert not lint.is_registration("validation/retrocasts/x/prereg_timestamp.json")
    assert not lint.is_registration("validation/accuracy/e189_result.json")
    assert not lint.is_registration("tests/fixtures/prereg_lint/valid_registration.json")


def test_lint_text_on_new_registration_without_guards():
    sc, out = lint.lint_text("validation/registrations/e189_registration.json", json.dumps({"experiment": "E-189"}))
    assert sc == "lint" and out == ["no guards block (G-A to G-G, D-338)"]


def test_every_registration_in_the_repository_passes_or_is_grandfathered():
    for p in lint.repo_registrations():
        sc, out = lint.lint_text(p, Path(p).read_text(encoding="utf-8"))
        assert out == [], (p, out)


def test_r20_is_wired_into_the_rules_gate():
    rs = importlib.util.spec_from_file_location("rules_check", Path("tools/rules_check.py"))
    rules_check = importlib.util.module_from_spec(rs)
    sys.modules["rules_check"] = rules_check
    rs.loader.exec_module(rules_check)
    good = rules_check.r20_guards([])
    assert good.rule == "R20" and good.status == "PASS"
    src = Path("tools/rules_check.py").read_text()
    assert "r20_guards(files)]" in src  # runs in full, staged (commit hook) and CI modes alike


def test_r20_fails_a_new_registration_without_guards(tmp_path, monkeypatch):
    rs = importlib.util.spec_from_file_location("rules_check_r20", Path("tools/rules_check.py"))
    rules_check = importlib.util.module_from_spec(rs)
    sys.modules["rules_check_r20"] = rules_check
    rs.loader.exec_module(rules_check)
    texts = {"validation/registrations/e189_registration.json": json.dumps({"experiment": "E-189"}),
             "validation/registrations/e190_registration.json": json.dumps(valid())}
    monkeypatch.setattr(rules_check, "read_text", lambda f: texts[f])
    res = rules_check.r20_guards(sorted(texts))
    assert res.status == "FAIL"
    assert res.details == ["validation/registrations/e189_registration.json: no guards block (G-A to G-G, D-338)"]


def test_the_default_file_list_skips_every_sealed_path():
    """The no-argument mode lists no file under a sealed path; checked against the guards' own list, without opening,
    listing or hashing any sealed file (D-493)."""
    sealed = lint.sealed_paths()
    from pipeline import sealed as guard, spokane_score
    root = Path(lint.ROOT)
    assert guard.SEALED_FILE.relative_to(root).as_posix() in sealed
    assert set(spokane_score.SEALED_PATHS) <= set(sealed)
    paths = lint.repo_registrations()
    assert paths and not [p for p in paths if lint.is_sealed_path(p, sealed)]
    assert lint.is_sealed_path(sealed[0] + "/x.json", sealed) and not lint.is_sealed_path(sealed[0] + "x/y.json", sealed)


_SOURCES = (".ignore", "pipeline/spokane_score.py", "pipeline/sealed.py")


def _copy_sources(tmp_path, skip=None):
    for rel in _SOURCES:
        if rel != skip:
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / rel).write_bytes((Path(lint.ROOT) / rel).read_bytes())


@pytest.mark.parametrize("missing", _SOURCES)
def test_the_sealed_list_fails_closed_when_a_source_is_missing(tmp_path, missing):
    """No sealed-path source, no file list: the lint refuses rather than list a sealed folder (D-494)."""
    _copy_sources(tmp_path, skip=missing)
    with pytest.raises(lint.SealedListMissing):
        lint.sealed_paths(tmp_path)
    with pytest.raises(lint.SealedListMissing):
        lint.repo_registrations(tmp_path)


def test_the_sealed_list_fails_closed_when_it_lacks_the_guard_file(tmp_path):
    """The guard's own file (pipeline/sealed.py SEALED_FILE) must be on the list; taken from the guard, never typed."""
    from pipeline import sealed as guard
    _copy_sources(tmp_path)
    gone = guard.SEALED_FILE.relative_to(Path(lint.ROOT)).as_posix()
    keep = [ln for ln in (tmp_path / ".ignore").read_text().splitlines() if gone not in ln]
    (tmp_path / ".ignore").write_text("\n".join(keep) + "\n")
    src = (tmp_path / "pipeline/spokane_score.py").read_text()
    (tmp_path / "pipeline/spokane_score.py").write_text(src.replace(f'"{gone}",', ""))
    with pytest.raises(lint.SealedListMissing, match="SEALED_FILE"):
        lint.sealed_paths(tmp_path)


_FAKE = ("fake/sealed_dir", "fake/sealed_file.json")  # synthetic sealed list: no real sealed path is named here


@pytest.mark.parametrize("path", ["fake/sealed_dir/r.json", "./fake/sealed_dir/r.json", "fake/other/../sealed_dir/r.json",
                                  "FAKE/Sealed_Dir/r.json", "fake/sealed_file.json", "fake/sealed_dir"])
def test_an_explicit_path_under_a_sealed_folder_is_refused_from_its_text(tmp_path, path):
    """Refused from the path text alone; the file does not even exist, so nothing could have been read (D-496)."""
    assert "sealed folder" in lint.refusal(path, _FAKE, tmp_path)


@pytest.mark.parametrize("path", ["../outside.json", "/etc/hosts", "fake/../../outside.json"])
def test_an_explicit_path_outside_the_repository_is_refused(tmp_path, path):
    assert "outside the repository" in lint.refusal(path, _FAKE, tmp_path)


def test_a_symlink_into_a_sealed_folder_is_refused(tmp_path):
    (tmp_path / "fake/sealed_dir").mkdir(parents=True)
    (tmp_path / "reg").mkdir()
    os.symlink(tmp_path / "fake/sealed_dir", tmp_path / "reg/link")
    assert "sealed folder" in lint.refusal("reg/link/r.json", _FAKE, tmp_path)


@pytest.mark.parametrize("path", ["fake/sealed_dirx/r.json", "validation/registrations/r.json", "fake/sealed_file.json.bak"])
def test_an_ordinary_path_is_not_refused(tmp_path, path):
    assert lint.refusal(path, _FAKE, tmp_path) is None


def test_main_refuses_a_sealed_explicit_path_before_opening_it(monkeypatch, capsys):
    """main() decides from the path and never opens the file: any read would raise here."""
    monkeypatch.setattr(lint, "sealed_paths", lambda root=lint.ROOT: _FAKE)
    def no_read(*a, **k):
        raise AssertionError("a refused path was opened")
    monkeypatch.setattr(lint.Path, "read_text", no_read)
    assert lint.main(["prereg_lint.py", "fake/sealed_dir/r.json", "fake/sealed_file.json"]) == 1
    out = capsys.readouterr().out
    assert out.count("REFUSED") == 2


def test_an_ignore_line_joins_the_sealed_list(tmp_path):
    """A folder added to .ignore (as the raw as-of folder is, D-496) is on the lint's list; synthetic folder here."""
    _copy_sources(tmp_path)
    with open(tmp_path / ".ignore", "a") as f:
        f.write("/fake/sealed_dir/\n")
    assert "fake/sealed_dir" in lint.sealed_paths(tmp_path)
    assert set(lint.sealed_paths()) <= set(lint.sealed_paths(tmp_path))
