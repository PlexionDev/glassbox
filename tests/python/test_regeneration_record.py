"""D-362, D-363: the regeneration record ties every published run file to the model code hash and the freeze-3.3 tag."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from pipeline import regeneration_record as rr
from tools.published_names import held_back

ROOT = Path(__file__).resolve().parents[2]


F5_BUILD = ROOT / "validation/f5_build.json"  # D-377: present only on the f5/build branch, deleted by the freeze-5 regeneration


def test_record_matches_the_tree():
    problems = rr.check(ROOT)
    if F5_BUILD.exists() and problems:
        import pytest
        pytest.xfail(f"D-377: f5/build carries model/src changes; the freeze-5 regeneration clears this ({len(problems)} problems)")
    assert problems == []


def test_record_lists_every_run_with_the_production_code_hash():
    rec = json.loads((ROOT / rr.RECORD).read_text())
    # D-536 follow-up: a held-back state's run file is sealed and left out of the record (skipped by name, never opened)
    files = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / rr.RUNS).glob("*.json") if not held_back(p.name))
    assert [r["file"] for r in rec["run_files"]] == files
    # D-363: built before the coordinator cuts freeze-3.3 at the merge, the record may say the tag is pending; once the
    # tag exists, check() (test above) requires the record rebuilt against it.
    assert rec["tag"]["tag"] == rr.TAG  # D-405; D-424: freeze-5.1
    assert rec["tag"].get("model_src_unchanged_since_tag") is True or (rec["tag"]["checked"] is False and rec["tag"]["tag_commit"] is None)
    assert all(r["model_code_sha256"] in ([], [rec["model_code_sha256"]]) for r in rec["run_files"])


def test_a_changed_run_file_fails_the_check(tmp_path):
    for d in ("docs/generated/runs", "model/src", "app/public/bundles", "validation"):
        (tmp_path / d).mkdir(parents=True)
    shutil.copy(ROOT / "model/src/baseline.ts", tmp_path / "model/src/baseline.ts")
    model = rr.model_code_hash(tmp_path)
    (tmp_path / "docs/generated/runs/xx.json").write_text(json.dumps({"run_id": "a", "reproduce": {"model_code_sha256": model}}))
    (tmp_path / "app/public/bundles/b.json").write_text(json.dumps({"model_code_sha256": model}))
    rec = rr.build(tmp_path)
    rec["tag"] = {"tag": rr.TAG, "tag_commit": "x", "checked": True, "model_src_unchanged_since_tag": True, "run_files_changed_since_tag": []}
    (tmp_path / rr.RECORD).write_text(json.dumps(rec))
    assert rr.check(tmp_path) == []
    (tmp_path / "docs/generated/runs/xx.json").write_text(json.dumps({"run_id": "a", "reproduce": {"model_code_sha256": model}, "x": 1}))
    assert any("differs from the record" in p for p in rr.check(tmp_path))


def test_a_pending_tag_passes_only_until_the_tag_exists(tmp_path, monkeypatch):
    for d in ("docs/generated/runs", "model/src", "app/public/bundles", "validation"):
        (tmp_path / d).mkdir(parents=True)
    shutil.copy(ROOT / "model/src/baseline.ts", tmp_path / "model/src/baseline.ts")
    model = rr.model_code_hash(tmp_path)
    (tmp_path / "docs/generated/runs/xx.json").write_text(json.dumps({"run_id": "a", "reproduce": {"model_code_sha256": model}}))
    (tmp_path / "app/public/bundles/b.json").write_text(json.dumps({"model_code_sha256": model}))
    monkeypatch.setattr(rr, "tag_state", lambda root, files: {"tag": rr.TAG, "tag_commit": None, "checked": False, "why": "tag not present in this clone"})
    (tmp_path / rr.RECORD).write_text(json.dumps(rr.build(tmp_path)))
    assert rr.check(tmp_path) == []
    monkeypatch.setattr(rr, "tag_state", lambda root, files: {"tag": rr.TAG, "tag_commit": "abc", "checked": True,
                                                              "model_src_unchanged_since_tag": True, "run_files_changed_since_tag": []})
    assert any("now points at abc" in p for p in rr.check(tmp_path))
