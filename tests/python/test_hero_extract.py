"""R14 extension for the hero prototype's compact extract (tools/brief_check.py hero_problems; Paul, 2026-10-25)."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)
FILES = ["app/public/bundles/hero.json", "app/public/bundles/pa/answers.json", "app/public/bundles/nh/answers.json",
         "docs/generated/runs/pa_hb2185.json", "docs/generated/runs/pa.json", "docs/generated/runs/nh.json"]


def _tree(tmp: Path) -> Path:
    for rel in FILES:
        (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp / rel)
    return tmp


def _edit(root: Path, fn) -> None:
    p = root / FILES[0]
    d = json.loads(p.read_text())
    fn(d)
    p.write_text(json.dumps(d))


def test_committed_extract_passes(monkeypatch):
    monkeypatch.delenv("GLASSBOX_FREEZE3_OUTPUTS", raising=False)
    probs, n = bc.hero_problems(ROOT)
    assert probs == [] and n >= 51 * 3 + 3 * 67 * 3


def test_a_changed_county_figure_fails(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_FREEZE3_OUTPUTS", raising=False)
    root = _tree(tmp_path)
    _edit(root, lambda d: d["counties"]["PA"]["hb2185"]["typical"]["rows"][2].__setitem__("p50", d["counties"]["PA"]["hb2185"]["typical"]["rows"][2]["p50"] + 1))
    assert any("hb2185 counties differ" in p for p in bc.hero_problems(root)[0])


def test_a_changed_run_record_fails(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_FREEZE3_OUTPUTS", raising=False)
    root = _tree(tmp_path)
    _edit(root, lambda d: d["runs"]["pa_hb2186"].__setitem__("sha256", "0" * 64))
    assert any("hb2186 run record differs" in p for p in bc.hero_problems(root)[0])


def test_figures_are_checked_against_a_pinned_run_file(tmp_path, monkeypatch):
    root = _tree(tmp_path / "repo")
    d = json.loads((root / FILES[0]).read_text())
    b = next(x for x in d["baselines"] if x["run"].startswith("all_states_"))
    rec = d["runs"][b["run"]]
    run = {"baseline": {"five_year_total": {"p10": b["p10"], "p50": b["p50"] + 5, "p90": b["p90"]}}}
    raw = json.dumps(run).encode()
    out = tmp_path / "outputs"
    (out / rec["path"]).parent.mkdir(parents=True)
    (out / rec["path"]).write_bytes(raw)
    _edit(root, lambda x: x["runs"][b["run"]].__setitem__("sha256", hashlib.sha256(raw).hexdigest()))
    monkeypatch.setenv("GLASSBOX_FREEZE3_OUTPUTS", str(out))
    probs = bc.hero_problems(root)[0]
    assert any(f"baseline {b['abbr']} differs" in p for p in probs)
    assert any("missing from" in p for p in probs)  # every other recorded run must be in the pinned folder


def test_pa_and_nh_show_their_published_baselines(tmp_path, monkeypatch):
    monkeypatch.delenv("GLASSBOX_FREEZE3_OUTPUTS", raising=False)
    d = json.loads((ROOT / FILES[0]).read_text())
    pa = next(b for b in d["baselines"] if b["abbr"] == "PA")
    assert pa["p50"] == 138620 and d["runs"][pa["run"]]["committed"] and d["runs"][pa["run"]]["draws"] == 5000
    root = _tree(tmp_path)
    _edit(root, lambda x: next(b for b in x["baselines"] if b["abbr"] == "PA").__setitem__("p50", 138036))
    assert any("baseline PA" in p for p in bc.hero_problems(root)[0])
