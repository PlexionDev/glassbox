"""R14 extension for every state answer bundle outside Pennsylvania (D-460 (states lane)): tools/brief_check.py
answer_bundle_problems finds no problem in the committed bundles and catches a changed current-law path, a district
state total that differs from the answer, a failed per-draw check and an unordered range. Offline: committed files only
(run files are compared only when present)."""

import json
import shutil
from pathlib import Path

from tools.brief_check import answer_bundle_problems

ROOT = Path(__file__).resolve().parents[2]


def _tree(tmp: Path, abbr: str) -> Path:
    d = tmp / "app/public/bundles" / abbr
    shutil.copytree(ROOT / "app/public/bundles" / abbr / "districts", d / "districts")
    shutil.copy(ROOT / "app/public/bundles" / abbr / "answers.json", d / "answers.json")
    pub = ROOT / "docs/generated/runs" / f"{abbr}.json"
    (tmp / "docs/generated/runs").mkdir(parents=True, exist_ok=True)
    shutil.copy(pub, tmp / "docs/generated/runs" / pub.name)
    return d


def test_committed_bundles_clean():
    probs, n, files = answer_bundle_problems(ROOT)
    assert probs == []
    assert files >= 4 and n > 1000


def test_changed_path_total_and_check_caught(tmp_path):
    d = _tree(tmp_path, "ks")
    a = json.loads((d / "answers.json").read_text())
    a["context"]["baseline_five_year"]["p50"] += 1
    (d / "answers.json").write_text(json.dumps(a))
    dr = json.loads((d / "districts/draws.json").read_text())
    dr["per_draw_check"]["passed"] = False
    first = next(iter(dr["state_total"]))
    dr["state_total"][first]["p50"] += 1
    ch = next(iter(dr["districts"]["house"]))
    dr["districts"]["house"][ch][first] = {"p10": 3, "p50": 2, "p90": 1}
    (d / "districts/draws.json").write_text(json.dumps(dr))
    probs, _, _ = answer_bundle_problems(tmp_path)
    assert any("current-law path differs" in x for x in probs)
    assert any("do not add to the state" in x for x in probs)
    assert any(f"state total for {first} differs" in x for x in probs)
    assert any("not an ordered" in x for x in probs)
