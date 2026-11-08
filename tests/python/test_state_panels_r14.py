"""R14 extension for the state panels (D-353): tools/brief_check.py state_panel_problems finds no problem in the
committed panels and catches a changed figure, a run record that differs from the answer bundle, and a changed
baseline. Offline: reads committed bundles only (run files are compared only when present)."""

import json
import shutil
from pathlib import Path

from tools.brief_check import state_panel_problems

ROOT = Path(__file__).resolve().parents[2]


def _tree(tmp: Path, abbr: str) -> Path:
    d = tmp / "app/public/bundles" / abbr
    d.mkdir(parents=True)
    for f in ("state_panel.json", "answers.json"):
        shutil.copy(ROOT / "app/public/bundles" / abbr / f, d / f)
    return d / "state_panel.json"


def test_committed_panels_clean():
    probs, n, files = state_panel_problems(ROOT)
    assert probs == []
    assert files >= 4 and n > 1000


def test_changed_baseline_and_run_record_caught(tmp_path):
    p = _tree(tmp_path, "ks")
    doc = json.loads(p.read_text())
    doc["baseline"]["state"]["five_year"]["q"][1] += 1
    doc["runs"]["current"]["sha256"] = "0" * 64
    p.write_text(json.dumps(doc))
    probs, _, _ = state_panel_problems(tmp_path)
    assert any("differs from the answer bundle" in x for x in probs)
    assert any("run current differs" in x for x in probs)


def test_unordered_triple_caught(tmp_path):
    p = _tree(tmp_path, "ok")
    doc = json.loads(p.read_text())
    doc["baseline"]["counties"][0]["five_year"]["q"] = [3, 2, 1]
    p.write_text(json.dumps(doc))
    probs, _, _ = state_panel_problems(tmp_path)
    assert any("not an ordered" in x for x in probs)
