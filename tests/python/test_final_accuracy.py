"""make final-accuracy (D-229, freeze checklist item 11): refuses before the freeze tag; scores the locked ADU set."""

import json
import subprocess
from pathlib import Path

import pytest

from pipeline import crossval, final_accuracy
from pipeline import freeze_tag as F


def _no_run(*a, **k):
    raise AssertionError("nothing may run before the freeze tag")


def test_refuses_before_the_freeze_tag(monkeypatch, tmp_path):
    monkeypatch.setattr(F, "freeze_tag_at_head", lambda root=None: None)
    monkeypatch.setattr(crossval, "FINAL", tmp_path / "final_accuracy.json")
    with pytest.raises(SystemExit, match="refused until the freeze tag exists"):
        final_accuracy.main(run=_no_run)
    assert not (tmp_path / "final_accuracy.json").exists()


def test_refuses_a_dirty_tree_at_the_tag(monkeypatch, tmp_path):
    monkeypatch.setattr(F, "freeze_tag_at_head", lambda root=None: "model-freeze-1")
    monkeypatch.setattr(F, "tree_clean", lambda root=None: False)
    monkeypatch.setattr(crossval, "FINAL", tmp_path / "final_accuracy.json")
    with pytest.raises(SystemExit, match="tracked files differ"):
        final_accuracy.main(run=_no_run)


def test_scores_the_locked_adu_set_after_the_tag(monkeypatch, tmp_path):
    monkeypatch.setattr(F, "freeze_tag_at_head", lambda root=None: "model-freeze-1")
    monkeypatch.setattr(F, "tree_clean", lambda root=None: True)
    monkeypatch.setattr(crossval, "FINAL", tmp_path / "final_accuracy.json")
    from pipeline import eligible_lots, fee_validation, zoning_siblings
    monkeypatch.setattr(eligible_lots, "validate", lambda *a, **k: {"lot_count": {"test": {}}, "lot_room": {"test": {}}})
    monkeypatch.setattr(zoning_siblings, "validate", lambda *a, **k: {"locked": {}})
    monkeypatch.setattr(fee_validation, "validate", lambda *a, **k: {"locked": {}})
    calls = []

    def fake_run(cmd, cwd=None, check=None):
        calls.append(cmd)
        Path(cmd[-1]).write_text(json.dumps({"pass": True, "test_set": {"every_test_county_year_in_the_data_scored": True}}))

    assert final_accuracy.main(run=fake_run) == 0
    assert calls and calls[0][:3] == ["node", "cli/calibrate-sigma.ts", "--final-test"]
    out = json.loads((tmp_path / "final_accuracy.json").read_text())
    assert isinstance(out["adu_uptake"], dict) and out["adu_uptake"]["pass"] is True and out["freeze_tag"] == "model-freeze-1"


def test_rule_is_stated_before_scoring():
    lock = json.loads((final_accuracy.ROOT / "validation/locked_test_set.json").read_text())
    assert lock["adu_uptake_final_rule"]["band"] == [0.5, 2.0]
    # scored once, at model-freeze-3 (D-282)
    assert not crossval.FINAL.exists() or json.loads(crossval.FINAL.read_text())["freeze_tag"] == "model-freeze-3"


def test_freeze_tag_rules(tmp_path):
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=test", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q"); (tmp_path / "f").write_text("x"); git("add", "f"); git("commit", "-qm", "c")
    git("tag", "-a", "model-freeze-candidate-1", "-m", "c"); git("tag", "model-freeze-2")
    assert F.freeze_tag_at_head(tmp_path) is None
    git("tag", "-a", "model-freeze-3", "-m", "f")
    assert F.freeze_tag_at_head(tmp_path) == "model-freeze-3" and F.require_freeze_tag("t", tmp_path) == "model-freeze-3"
    (tmp_path / "f").write_text("changed")
    with pytest.raises(SystemExit, match="tracked files differ"):
        F.require_freeze_tag("t", tmp_path)
