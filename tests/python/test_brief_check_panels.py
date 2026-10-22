"""R14 sensitivity-panel provenance (D-254): a published run whose panel was built by another run fails the number check.

At E-177 the SB 1346 bill run (--exclude-places) built the Pennsylvania panel under the production cache key and the
production briefs published it; the briefs matched their run files, so R14 passed. This check closes that gap."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bc)

OWN = json.dumps([["state", "42"]])
SB1346 = json.dumps([["adu-headline", "all_types"], ["approval-clock", "pa_sb1346"], ["exclude-places", "4260000:42101,4261000:42003"], ["state", "42"]])


def _tree(tmp_path: Path, sens: dict, reproduce: dict) -> Path:
    runs = tmp_path / bc.GENERATED / "runs"
    runs.mkdir(parents=True)
    (runs / "pa.json").write_text(json.dumps({"sensitivity": {"scenarios": {}, **sens}, "reproduce": reproduce}))
    return tmp_path


def test_panel_built_by_another_run_fails(tmp_path):
    root = _tree(tmp_path, {"cache": "outputs/cache/sensitivity_42_x.json", "computed_for": SB1346}, {"panel_flags": OWN})
    (p,) = bc.panel_problems(root)
    assert "built by another run" in p


def test_panel_from_cache_without_its_builder_fails(tmp_path):
    root = _tree(tmp_path, {"cache": "outputs/cache/sensitivity_42_x.json"}, {"panel_flags": OWN})
    assert len(bc.panel_problems(root)) == 1


def test_own_panel_passes(tmp_path):
    assert bc.panel_problems(_tree(tmp_path, {"cache": "c.json", "computed_for": OWN}, {"panel_flags": OWN})) == []
    assert bc.panel_problems(_tree(tmp_path / "b", {}, {"panel_flags": OWN})) == []  # computed in the run itself


def test_baseline_only_extract_is_checked(tmp_path):
    runs = tmp_path / bc.GENERATED / "runs"
    runs.mkdir(parents=True)
    (runs / "nh.json").write_text(json.dumps({"sensitivity": {"baseline": [], "cache": "c.json", "computed_for": SB1346}, "reproduce": {"panel_flags": OWN}}))
    assert len(bc.panel_problems(tmp_path)) == 1


def test_bundle_build_refuses_a_borrowed_panel():
    src = (ROOT / "app/scripts/build-bundles.ts").read_text()
    assert "run.sensitivity.computed_for === undefined || run.sensitivity.computed_for !== run.reproduce?.panel_flags" in src and "built by another run" in src


def test_run_without_panel_flags_fails(tmp_path):
    assert len(bc.panel_problems(_tree(tmp_path, {}, {"command": "node cli/run.ts --state 42"}))) == 1


def test_committed_runs_pass():
    assert bc.panel_problems(ROOT) == []
