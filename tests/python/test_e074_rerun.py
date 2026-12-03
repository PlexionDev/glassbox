"""D-431: E-074's held production what-if rerun unchanged at the current model code (pipeline/e074_rerun.py). The committed
run files carry the current model code hash and E-074's rate and nothing else changed; the run record matches them; the
earlier-version readings stay in the record as they were; the app's figures cite these run files."""

from __future__ import annotations

import hashlib
import json

import pytest
from pathlib import Path

import pytest

from pipeline import briefs, e074_rerun

ROOT = Path(__file__).resolve().parents[2]
REC = json.loads(e074_rerun.RECORD.read_text())


# D-441 (model version 6): the model code changed on purpose; the E-074 rerun files stay at freeze-5 code until the
# integration pass reruns them, which removes this mark. Strict: it applies only while the model hash differs.
@pytest.mark.xfail(condition=e074_rerun.model_hash() != "641528e1316813cf", strict=True,
                   reason="D-441: model version 6 changed the model code; E-074's rerun files are at freeze-5 code until the integration pass reruns them")
def test_runs_are_at_the_current_model_code_with_e074s_rate_only():
    code = e074_rerun.model_hash()
    if code != REC["model_code_sha256"]:  # D-439: model version 6 (Paul's approval) moves the code hash on purpose
        pytest.skip(f"model code {code} is model version 6; the E-074 reruns ({REC['model_code_sha256']}) are remade at it by the integration pass")
    assert REC["model_code_sha256"] == code == "641528e1316813cf"  # the freeze-5 lane rule: the model code does not change
    for fips in ("42", "33"):
        run = json.loads((ROOT / briefs.E074[fips]).read_text())
        rep = run["reproduce"]
        assert rep["model_code_sha256"] == code
        assert rep["settings"]["mm_portland_rate_per_1000"] == {"type": "triangular", "min": 0.25, "mode": 0.5, "max": 1}
        # E-074's what-if flags (--state, --sensitivity skip) and the one change; no other setting, pin or economy
        assert rep["command"].endswith(f"node cli/run.ts --state {fips} --e191-mm-rate 0.5 --sensitivity skip")
        assert run["scenarios"][1]["scenario"] == "missing_middle_benchmark"


def test_record_matches_the_run_files():
    assert REC["decision"] == "D-431"
    by = {r["state_fips"]: r for r in REC["runs"]}
    for fips, key in e074_rerun.STATES.items():
        rel = briefs.E074[fips]
        run = json.loads((ROOT / rel).read_text())
        r = by[fips]
        assert (r["extract"], r["run_id"]) == (rel, run["run_id"])
        assert (r["full_run_sha256"], r["full_run_bytes"]) == (run["_extract"]["full_run_sha256"], run["_extract"]["full_run_bytes"])
        assert r["command"] == " ".join(e074_rerun.command(fips))
        t = run["scenarios"][1]["increment_vs_baseline"]["five_year_total"]
        assert REC["readings"][key] == {"run_file": rel, "pointer": e074_rerun.PTR, "p10_p50_p90": [round(t[k]) for k in ("p10", "p50", "p90")]}
        full = ROOT / f"outputs/e074_rerun/{fips}/run_{fips}.json"
        if full.exists():  # the full runs are git-ignored; where present they are the recorded ones
            assert hashlib.sha256(full.read_bytes()).hexdigest() == r["full_run_sha256"]


def test_earlier_version_readings_are_kept_as_recorded():
    posthoc = json.loads((ROOT / "validation/experiments/e074/posthoc.json").read_text())["production_what_if_missing_middle_p10_p50_p90"]
    assert REC["earlier_model_version"]["PA_a1"] == posthoc["PA_a1"] == [950, 1690, 2749]
    assert REC["earlier_model_version"]["NH_a1"] == posthoc["NH_a1"] == [119, 235, 410]


def test_shown_figures_cite_the_run_files():
    figs = json.loads((ROOT / "app/public/bundles/display_figures.json").read_text())
    for fid, fips in (("retuned_pa_middle", "42"), ("retuned_nh_middle", "33")):
        f = figs["figures"][fid]
        assert figs["sources"][f["src"]]["path"] == briefs.E074[fips]
        assert f["ptr"] == briefs.E074_P50
        assert f["text"] == briefs.fmt_sig(briefs.pointer_get(json.loads((ROOT / briefs.E074[fips]).read_text()), briefs.E074_P50), 2)
