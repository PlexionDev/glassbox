"""D-314: docs/COST-GAP-2-4.md is generated from its committed records and carries its label. Offline."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_cost_gap_doc_is_current():
    r = subprocess.run([sys.executable, "-m", "pipeline.cost_gap_doc", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_cost_gap_label_and_no_recommendation_words():
    text = (ROOT / "docs/COST-GAP-2-4.md").read_text()
    assert "Disclosed analysis, not a validated forecast; illustrative." in text
    assert "not recommendations" in text
    low = text.lower()
    assert not any(w in low for w in ("we recommend", "should adopt", "must adopt"))


def test_diagnosis_record_is_labelled():
    import json
    d = json.loads((ROOT / "validation/builder_econ/diagnosis_ranking.json").read_text())
    assert d["label"].startswith("diagnostic, development data, not a test")
    assert d["auc_log_housing_units"] > d["auc_best_margin"] and d["lr_p_value"] > 0.05
