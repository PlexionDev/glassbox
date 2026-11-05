"""D-273: the forecast ledger lists every published forecast and is append-only."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from pipeline import forecast_ledger as fl

ROOT = Path(__file__).resolve().parents[2]
GITC = ["-c", "user.email=ledger-test", "-c", "user.name=t", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def test_committed_ledger_covers_every_published_run():
    assert fl.check(ROOT) == []


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "docs/generated/runs").mkdir(parents=True)
    (tmp_path / "validation").mkdir()
    (tmp_path / "docs/generated/runs/pa.json").write_text(json.dumps({"run_id": "abc", "reproduce": {"model_code_sha256": "m1"}}))
    (tmp_path / "docs/generated/runs/pins.json").write_text(json.dumps({"about": "no run id"}))
    for cmd in (["git", "init", "-q"], ["git", *GITC, "commit", "-q", "--allow-empty", "-m", "init"]):
        subprocess.run(cmd, cwd=tmp_path, check=True)
    return tmp_path


def _commit(root: Path) -> None:
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", *GITC, "commit", "-q", "-m", "x"], cwd=root, check=True)


def test_append_adds_new_hashes_only_and_check_refuses_edits(tmp_path):
    root = _repo(tmp_path)
    assert fl.check(root)  # no ledger yet
    new = fl.append(root)
    assert [r["run_id"] for r in new] == ["abc"] and fl.check(root) == []
    assert fl.append(root) == []  # same file, same hash: nothing added
    _commit(root)
    (root / "docs/generated/runs/pa.json").write_text(json.dumps({"run_id": "abc", "reproduce": {"model_code_sha256": "m2"}}))
    assert any("not in" in p for p in fl.check(root))
    assert len(fl.append(root)) == 1 and fl.check(root) == []
    _commit(root)
    path = root / fl.REL
    rows = path.read_text().splitlines()
    path.write_text(rows[1] + "\n")  # drop the first committed row
    assert any("append-only" in p for p in fl.check(root))
    _commit(root)  # committing the edit does not make it pass: every earlier committed version must stay a prefix
    assert any("append-only" in p for p in fl.check(root))
    path.write_text(rows[0] + "\n" + rows[1] + "\n" + "{not json\n")
    assert any("not JSON" in p for p in fl.check(root))


def test_merged_lines_that_each_appended_rows_stand_and_nothing_slips_in(tmp_path):
    """D-320: two lines append rows and are merged with both kept; neither line's committed rows may change."""
    root = _repo(tmp_path)
    fl.append(root)
    _commit(root)
    base = (root / fl.REL).read_text()
    run = lambda *c: subprocess.run(["git", *GITC, *c], cwd=root, check=True, capture_output=True)
    row = lambda rid: json.dumps({"date": "2026-11-05", "file": f"docs/generated/runs/{rid}.json", "model_code_sha256": "m",
                                  "run_id": rid, "sha256": rid * 4}, sort_keys=True) + "\n"
    run("checkout", "-q", "-b", "a")
    (root / fl.REL).write_text(base + row("aa"))
    _commit(root)
    run("checkout", "-q", "-b", "b", "HEAD~1")
    (root / fl.REL).write_text(base + row("bb"))
    _commit(root)
    subprocess.run(["git", *GITC, "merge", "-q", "a", "-m", "m"], cwd=root, capture_output=True)
    (root / fl.REL).write_text(base + row("bb") + row("aa"))
    for p in ("aa", "bb"):
        (root / f"docs/generated/runs/{p}.json").write_text(json.dumps({"run_id": p}))
    # the published files carry other hashes than the made-up rows: only the append-only rule is looked at here
    ok = lambda: not [p for p in fl.check(root) if "append-only" in p]
    assert subprocess.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=root, capture_output=True).returncode == 0
    assert ok(), "during the merge (not committed): this line's version is a prefix, the incoming rows are known"
    run("add", "-A")
    run("commit", "-q", "-m", "merge both kept")
    assert ok()
    # fixing forward: the other line's rows first; the merge commit's own order is not a record (D-320)
    (root / fl.REL).write_text(base + row("aa") + row("bb"))
    assert ok()
    (root / fl.REL).write_text(base + row("bb") + row("aa"))
    (root / fl.REL).write_text(base + row("bb") + row("zz") + row("aa"))  # a row slipped in between
    assert any("append-only" in p for p in fl.check(root))
    (root / fl.REL).write_text(base + row("aa"))  # line b's row removed
    assert any("append-only" in p for p in fl.check(root))
