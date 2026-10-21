"""D-252: retrocasts run on production settings only; past scored records are labelled and still recompute."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from pipeline import override_settings as ov
from pipeline.retrocast import load_case, run_command

ROOT = Path(__file__).resolve().parents[2]


def test_refuse_blocks_override_and_unrecorded_runs():
    with pytest.raises(SystemExit, match="D-252"):
        ov.refuse({"settings": {"status": ov.LABEL}}, "scored")
    with pytest.raises(SystemExit, match="D-252"):
        ov.refuse({}, "published")
    ov.refuse({"settings": {"status": "production"}}, "scored")


def test_harness_never_passes_the_override_flag():
    case = load_case("mpls_2040_2019")
    cmd = run_command(case, ROOT / "data/asof/mpls_2040_2019", ROOT / "outputs/x", ROOT / "validation/retrocasts/mpls_2040_2019")
    assert "--override-settings" not in cmd
    for f in ("pipeline/retrocast.py", "pipeline/brief_runs.py"):
        assert "refuse_override(" in (ROOT / f).read_text(), f
    assert 'pre.get("settings_status") != "production"' in (ROOT / "pipeline/retrocast.py").read_text()


@pytest.mark.skipif(not (ROOT / "data/asof/mpls_2040_2019/asof_manifest.json").exists(), reason="as-of build not present (make data)")
def test_a_retrocast_cannot_silently_use_its_override_overlay():
    case = load_case("mpls_2040_2019")
    out = ROOT / "outputs/tests/d252_guard"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"run_{case['state']}.json").unlink(missing_ok=True)
    cmd = run_command(case, ROOT / "data/asof/mpls_2040_2019", out, ROOT / "validation/retrocasts/mpls_2040_2019")
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    assert p.returncode != 0 and "D-252" in p.stderr, p.stderr[-500:]
    assert not (out / f"run_{case['state']}.json").exists()


def test_scored_records_are_labelled_and_match_their_overlays():
    labels = json.loads(ov.LABELS.read_text())
    card = json.loads(ov.CARD.read_text())
    prod = ov.production_ids()
    for r in card["retrocasts"]:
        lab = labels["cases"][r["case"]]
        assert lab["label"] == ov.LABEL and r["settings"].startswith(ov.LABEL)
        assert {k: lab[k] for k in ("replaced", "added")} == ov.case_overrides(r["case"], prod)


def test_past_scored_records_still_recompute():
    p = subprocess.run(["uv", "run", "--frozen", "python", "-m", "pipeline.eval_recompute", "--test", "retrocasts"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout[-1500:]
