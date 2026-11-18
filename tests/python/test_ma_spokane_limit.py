"""D-430: Model and Assumptions states the Spokane tuning case scored once (E-196) in its limits, as the registration's
fail_path names: a generated block whose numbers are anchors into the scored-once records, in plain words with no
codes and no dashes."""

from __future__ import annotations

import json
import re
from pathlib import Path

from pipeline import briefs

ROOT = Path(__file__).resolve().parents[2]
MA = ROOT / "docs/MODEL_AND_ASSUMPTIONS.md"


def block() -> str:
    m = re.search(r"<!-- gen:ma_e196 start -->\n(.*?)\n<!-- gen:ma_e196 end -->", MA.read_text(), re.S)
    assert m, "limit 99's generated Spokane block is missing"
    return m.group(1)


def test_registration_names_model_and_assumptions_limits():
    reg = json.loads((ROOT / "validation/registrations/e196_registration.json").read_text())
    assert "Model and Assumptions limits" in json.dumps(reg["fail_path"])


def test_limit_99_is_the_spokane_result():
    title, bias = briefs.ma_limit(99)
    assert title.startswith("Spokane, a tuning case scored once, failed")
    assert "directional" in title and bias == "unknown"


def test_block_reads_the_scored_once_records():
    r = json.loads((ROOT / "validation/accuracy/e196/result.json").read_text())["readings"]
    f = json.loads((ROOT / "validation/accuracy/e196/forecast.json").read_text())
    text = block()
    want = {
        ("e196", "/readings/actual"): r["actual"],
        ("e196f", "/forecast_80pct/p50"): f["forecast_80pct"]["p50"],
        ("e196f", "/benchmarks/no_reform_baseline_median/value"): f["benchmarks"]["no_reform_baseline_median"]["value"],
        ("e196", "/readings/d083/interval_score_80"): r["d083"]["interval_score_80"],
        ("e196", "/readings/d083/distribution_benchmark_interval_scores_80/no_reform_baseline_distribution"):
            r["d083"]["distribution_benchmark_interval_scores_80"]["no_reform_baseline_distribution"],
    }
    for (src, ptr), v in want.items():
        assert f'data-src="{src}" data-path="{ptr}" data-rule="int">{int(v):,}</span>' in text, (src, ptr)
    shown = re.sub(r"<[^>]+>", "", text)
    assert "FAIL" in shown and "directional" in shown and "inside both" in shown
    assert not re.search(r"\b[DE]-\d{3}\b", shown), "no decision or experiment codes"
    assert not re.search("[–—]", shown), "no en or em dashes"
