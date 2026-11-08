"""Tests for the shared scoring unlock (pipeline/scoring_unlock.py; guards G-F and G-G; D-338), on a throwaway repository."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from pipeline import scoring_unlock as su

FIXTURE = Path("tests/fixtures/prereg_lint/valid_registration.json")
REG = "validation/registrations/e900_registration.json"
UNLOCK = "validation/accuracy/e900_scoring_unlock.json"
MARKER = "validation/accuracy/e900_scoring_started.json"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com",
                           "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


def write(repo: Path, rel: str, obj) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj, indent=1))


def commit(repo: Path, msg: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture()
def repo(tmp_path):
    """A repository whose phase3/cross-validation tracks a bare remote: dry run, reviewed commit, then the review
    record and the unlock on top."""
    remote, r = tmp_path / "remote.git", tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "phase3/cross-validation", str(r)], check=True)
    write(r, "pipeline/e900_score.py", "print('score')\n")
    write(r, su.AI_LOG, "| Date | Tool | Use | Check |\n|---|---|---|---|\n| 2026-11-07 | t | registration | lint |\n")
    dry = commit(r, "dry run of the scoring path on dummy data")
    reg = json.loads(FIXTURE.read_text())
    reg["guards"]["G-F"]["dry_run_commit"] = dry
    write(r, REG, reg)
    scored = commit(r, "registration and code, reviewed")
    write(r, su.review_path(scored), {"commit": scored, "reviewer": "independent reviewer", "date": "2026-11-08",
                                      "findings": [], "verdict": "cleared for scoring"})
    write(r, UNLOCK, {"experiment": "E-900", "decision": "D-999", "scoring_commit": scored, "dry_run_commit": dry,
                      "registration": REG, "registration_sha256": hashlib.sha256((r / REG).read_bytes()).hexdigest()})
    commit(r, "review record and unlock")
    git(r, "remote", "add", "origin", str(remote))
    git(r, "push", "-q", "-u", "origin", "phase3/cross-validation")
    return {"root": r, "dry": dry, "scored": scored}


def probs(repo, allowed=()):
    return su.unlock_problems(UNLOCK, experiment="E-900", allowed_after=allowed, root=repo["root"])


def test_valid_unlock_passes_and_returns_what_it_binds(repo):
    assert probs(repo) == []
    info = su.require_scoring_unlock(UNLOCK, experiment="E-900", root=repo["root"])
    assert info["scoring_commit"] == repo["scored"] and info["dry_run_commit"] == repo["dry"]
    assert info["review_record"] == f"validation/reviews/{repo['scored']}.json"


def test_refuses_without_review_record(repo):
    r = repo["root"]
    (r / su.review_path(repo["scored"])).unlink()
    commit(r, "drop review")
    assert any("no review record" in p for p in probs(repo))
    with pytest.raises(su.ScoringRefused):
        su.require_scoring_unlock(UNLOCK, experiment="E-900", root=r)


def test_refuses_review_not_cleared(repo):
    r = repo["root"]
    rel = su.review_path(repo["scored"])
    rec = json.loads((r / rel).read_text())
    rec["verdict"] = "changes requested"
    del rec["reviewer"]
    write(r, rel, rec)
    commit(r, "review not cleared")
    out = probs(repo)
    assert any("verdict is not 'cleared for scoring'" in p for p in out)
    assert any("no reviewer" in p for p in out)


def test_refuses_unrecorded_dry_run(repo):
    r = repo["root"]
    rec = json.loads((r / UNLOCK).read_text())
    rec["dry_run_commit"] = repo["scored"]  # a real commit, but not the one the registration records
    write(r, UNLOCK, rec)
    commit(r, "wrong dry run")
    assert "unlock dry_run_commit is not the registration's G-F dry_run_commit" in probs(repo)


def test_refuses_branch_not_tracking_phase3(repo):
    r = repo["root"]
    git(r, "push", "-q", "origin", "phase3/cross-validation:main")
    git(r, "branch", "-q", "--set-upstream-to=origin/main")
    assert any("not phase3/cross-validation" in p for p in probs(repo))


def test_refuses_dirty_tree_and_untracked_file(repo):
    r = repo["root"]
    (r / "pipeline/e900_score.py").write_text("print('edited')\n")
    assert "the tree is not clean (modified, staged or untracked files)" in probs(repo)
    git(r, "checkout", "-q", "--", "pipeline/e900_score.py")
    (r / "stray.txt").write_text("x")
    assert "the tree is not clean (modified, staged or untracked files)" in probs(repo)


def test_refuses_unreviewed_change_after_reviewed_commit(repo):
    r = repo["root"]
    write(r, "pipeline/e900_score.py", "print('a last change')\n")
    commit(r, "unreviewed change")
    assert any("files changed after the reviewed commit (unreviewed)" in p for p in probs(repo))


def test_allows_the_scorers_start_marker(repo):
    r = repo["root"]
    write(r, MARKER, {"started": "2026-11-08T00:00:00Z"})
    commit(r, "start marker")
    assert any("unreviewed" in p for p in probs(repo))
    assert probs(repo, allowed=(MARKER,)) == []


def test_refuses_registration_without_guards_or_edited(repo):
    r = repo["root"]
    reg = json.loads((r / REG).read_text())
    del reg["guards"]["G-C"]
    write(r, REG, reg)
    commit(r, "registration edited")
    out = probs(repo)
    assert "unlock registration_sha256 is not the registration file's SHA-256" in out
    assert f"{REG}: G-C: missing" in out


def test_refuses_draft_registration(repo):
    r = repo["root"]
    reg = json.loads((r / REG).read_text())
    reg["status"] = "DRAFT: not registered"
    write(r, REG, reg)
    rec = json.loads((r / UNLOCK).read_text())
    rec["registration_sha256"] = hashlib.sha256((r / REG).read_bytes()).hexdigest()
    write(r, UNLOCK, rec)
    commit(r, "draft")
    assert f"{REG} is a draft; a draft is never scored" in probs(repo)


def test_refuses_wrong_experiment_and_missing_unlock(repo):
    assert any("not 'E-901'" in p for p in su.unlock_problems(UNLOCK, experiment="E-901", root=repo["root"]))
    assert su.unlock_problems("validation/accuracy/none.json", experiment="E-900", root=repo["root"]) == [
        "validation/accuracy/none.json does not exist"]


def test_cli_review_fields_prints_shape(capsys):
    assert su.main(["review-fields", "a" * 40]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["path"] == f"validation/reviews/{'a' * 40}.json"
    assert out["record"]["verdict"] == "cleared for scoring"


# ---------------------------------------------------------------- E-189 amendment 2 (D-344): R11 AI-log rows

ROW = "| 2026-11-08 | t | review record and unlock | none |\n"


def test_allows_ai_log_rows_appended_after_the_reviewed_commit(repo):
    r = repo["root"]
    (r / su.AI_LOG).write_text((r / su.AI_LOG).read_text() + ROW)
    commit(r, "review record, unlock and the AI-use row R11 asks for")
    assert probs(repo) == []
    (r / su.AI_LOG).write_text((r / su.AI_LOG).read_text() + ROW)
    commit(r, "a second appended row")
    assert probs(repo) == []


def test_refuses_an_ai_log_edit_that_is_not_an_append(repo):
    r = repo["root"]
    text = (r / su.AI_LOG).read_text()
    (r / su.AI_LOG).write_text(text.replace("| registration |", "| registration, edited |") + ROW)
    commit(r, "an existing row changed")
    assert any("other than by rows appended" in p for p in probs(repo))


def test_refuses_an_ai_log_line_removed(repo):
    r = repo["root"]
    lines = (r / su.AI_LOG).read_text().splitlines(keepends=True)
    (r / su.AI_LOG).write_text("".join(lines[:-1]) + ROW)
    commit(r, "a row removed, another added")
    assert any("other than by rows appended" in p for p in probs(repo))


def test_refuses_appended_text_that_is_not_a_row(repo):
    r = repo["root"]
    (r / su.AI_LOG).write_text((r / su.AI_LOG).read_text() + "print('code')\n")
    commit(r, "not a table row")
    assert any("not a table row" in p for p in probs(repo))


def test_refuses_ai_log_change_when_it_is_in_the_code_manifest(repo):
    r = repo["root"]
    (r / su.AI_LOG).write_text((r / su.AI_LOG).read_text() + ROW)
    commit(r, "appended row")
    got = su.unlock_problems(UNLOCK, experiment="E-900", root=r, code_manifest=(su.AI_LOG, "pipeline/e900_score.py"))
    assert any("is in the code manifest" in p for p in got)
