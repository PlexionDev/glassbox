"""R14 for the live levers and the accuracy extract (Phase F, D-350): the committed extracts pass, and a changed figure,
a changed held-out error or a changed calibration-card copy each fails the number check."""

import importlib.util
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

FILES = ["app/public/bundles/pa/levers.json", "app/public/bundles/pa/workspace.json", "app/public/bundles/pa/answers.json",
         "app/public/bundles/accuracy.json", "validation/calibration_card.json"]


def _tree(tmp_path: Path) -> Path:
    for f in FILES:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, tmp_path / f)
    return tmp_path


def test_committed_extracts_pass(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_LEVER_OUTPUTS", raising=False)
    root = _tree(tmp_path)
    lp, ln = bc.levers_problems(root)
    ap, an = bc.accuracy_problems(root)
    assert lp == [] and ln > 10000
    assert ap == [] and an > 50


def test_changed_lever_figure_or_error_fails(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_LEVER_OUTPUTS", raising=False)
    root = _tree(tmp_path)
    p = root / "app/public/bundles/pa/levers.json"
    doc = json.loads(p.read_text())
    doc["blocks"]["official_hb2185"]["missing_middle_benchmark"]["counties"]["42003"]["q"][1] += 1
    doc["emulator"]["fee_cut"]["checks"][0]["estimate_state"][1] += 5
    p.write_text(json.dumps(doc))
    probs, _ = bc.levers_problems(root)
    assert any("official_hb2185" in x and "differs from the published run" in x for x in probs)
    assert any("emulator fee_cut" in x for x in probs)


def test_changed_accuracy_copy_fails(tmp_path):
    root = _tree(tmp_path)
    p = root / "app/public/bundles/accuracy.json"
    doc = json.loads(p.read_text())
    next(i for i in doc["items"] if i["kind"] == "blind")["value"]["actual"] += 1
    p.write_text(json.dumps(doc))
    probs, _ = bc.accuracy_problems(root)
    assert any("differs from the card" in x for x in probs)
