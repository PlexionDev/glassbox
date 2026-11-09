"""D-362: the regeneration record ties every published run file to the model code hash and the freeze-3.2 tag."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from pipeline import regeneration_record as rr

ROOT = Path(__file__).resolve().parents[2]


def test_record_matches_the_tree():
    assert rr.check(ROOT) == []


def test_record_lists_every_run_with_the_production_code_hash():
    rec = json.loads((ROOT / rr.RECORD).read_text())
    files = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / rr.RUNS).glob("*.json"))
    assert [r["file"] for r in rec["run_files"]] == files
    assert rec["tag"]["tag"] == "freeze-3.2" and rec["tag"]["model_src_unchanged_since_tag"] is True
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
