"""D-345: the written G-A response to E-189's raised flag, read by pipeline/per_phase.py (guard G-A).

The result (validation/accuracy/e189_result.json) is never edited; its responses sit beside it in
validation/accuracy/e189_ga_response.json under guards.G-A.<metric>.response, and unaddressed_flags() must find none left.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pipeline.per_phase import unaddressed_flags

ROOT = Path(__file__).resolve().parents[2]
RESULT = ROOT / "validation/accuracy/e189_result.json"
RESPONSE = ROOT / "validation/accuracy/e189_ga_response.json"


def test_response_names_the_unedited_result():
    resp = json.loads(RESPONSE.read_text())
    assert resp["experiment"] == "E-189" and resp["decision"] == "D-345"
    assert resp["result"] == "validation/accuracy/e189_result.json"
    assert resp["result_sha256"] == hashlib.sha256(RESULT.read_bytes()).hexdigest()


def test_every_raised_flag_is_answered():
    res = json.loads(RESULT.read_text())
    resp = json.loads(RESPONSE.read_text())
    reports = res["per_phase"]["reports"]
    assert res["per_phase"]["unaddressed_flags"] == ["county_coverage80_no_worse_points"]  # as scored, before the response
    assert unaddressed_flags(reports, resp) == []
    # a response for a flag that was never raised would be noise
    raised = {r["metric"] for r in reports if r["flag"]["raised"]}
    assert set(resp["guards"]["G-A"]) == raised
