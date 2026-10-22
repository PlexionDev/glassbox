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
        ov.refuse({"reproduce": {"settings": {"status": ov.LABEL}}}, "scored")
    with pytest.raises(SystemExit, match="D-252"):
        ov.refuse({}, "published")
    ov.refuse({"reproduce": {"settings": {"status": "production"}}}, "scored")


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


@pytest.mark.skipif(not (ROOT / "data/asof/mpls_2040_2019/asof_manifest.json").exists(), reason="as-of build not present (make data)")
def test_the_flag_stamps_the_run_and_a_pin_cannot_slip_through():
    import shutil
    case = load_case("mpls_2040_2019")
    out = ROOT / "outputs/tests/d252_stamp"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    cmd = run_command(case, ROOT / "data/asof/mpls_2040_2019", out, ROOT / "validation/retrocasts/mpls_2040_2019")
    p = subprocess.run([*cmd, "--override-settings", "test"], cwd=ROOT, capture_output=True, text=True)
    assert p.returncode in (0, 2), p.stderr[-500:]
    run = json.loads((out / f"run_{case['state']}.json").read_text())
    assert run["reproduce"]["settings"]["status"] == ov.LABEL and "mm_portland_rate_per_1000" in run["reproduce"]["settings"]["replaced"]
    assert "--override-settings" in run["reproduce"]["command"]
    with pytest.raises(SystemExit, match="D-252"):
        ov.refuse(run, "scored")
    # a refit folder with no overlay is production; a --set pin on a setting is an override
    refit = ROOT / "outputs/tests/d252_refit" / case["id"]  # D-253: the refit folder is named for its case
    shutil.rmtree(refit, ignore_errors=True)
    refit.mkdir(parents=True)
    for f in ("baseline_range_errors.json", "place_2_4_range_errors.json"):
        shutil.copy(ROOT / "validation/retrocasts/mpls_2040_2019" / f, refit / f)
    cmd2 = run_command(case, ROOT / "data/asof/mpls_2040_2019", out, refit)
    p2 = subprocess.run([*cmd2, "--set", "mm_portland_rate_per_1000=4"], cwd=ROOT, capture_output=True, text=True)
    assert p2.returncode not in (0, 2) and "pinned with --set: mm_portland_rate_per_1000" in p2.stderr, p2.stderr[-500:]


@pytest.mark.skipif(not (ROOT / "data/asof/mpls_2040_2019/asof_manifest.json").exists(), reason="as-of build not present (make data)")
def test_the_refit_folder_must_be_the_as_of_case():
    import shutil
    case = load_case("mpls_2040_2019")
    out = ROOT / "outputs/tests/d253_case"
    refit = out / "another_case"
    shutil.rmtree(out, ignore_errors=True)
    refit.mkdir(parents=True)
    for f in ("baseline_range_errors.json", "place_2_4_range_errors.json"):
        shutil.copy(ROOT / "validation/retrocasts/mpls_2040_2019" / f, refit / f)
    p = subprocess.run(run_command(case, ROOT / "data/asof/mpls_2040_2019", out, refit), cwd=ROOT, capture_output=True, text=True)
    assert p.returncode not in (0, 2) and "is not the as-of build's case" in p.stderr, p.stderr[-500:]


def test_no_pipeline_or_tool_passes_the_override_flag():
    hits = [str(f.relative_to(ROOT)) for d in ("pipeline", "tools") for f in (ROOT / d).rglob("*.py") if f.name != "override_settings.py" and "--override-settings" in f.read_text()]
    assert not hits, f"only a person may pass --override-settings (D-252): {hits}"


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
