"""G0 item 1 (D-206, E-156): the measurement map pins each output's definition and validation source."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAP = json.loads((ROOT / "validation/g0/measurement_map.json").read_text())
CASES = ROOT / "validation/retrocasts/cases"


def test_outputs_bps_does_not_count_are_never_scored_against_bps():
    for o in MAP["outputs"]:
        if o["in_bps"] is False:
            assert not any("BPS" in s for s in o["validated_against"]), o["output"]


def test_adu_cases_score_on_adu_reports_and_bps_cases_on_new_construction():
    for name in ("ca_adu_2017", "nh_adu_2017"):
        src = json.loads((CASES / f"{name}.json").read_text())["outcome"]["source"]
        assert "BPS" not in src, name
    for name in ("mpls_2040_2019", "houston_lot_size_2013", "austin_home_2023", "portland_rip_2020"):
        case = json.loads((CASES / f"{name}.json").read_text())
        assert "BPS" in case["outcome"]["source"], name
        # no committed case scores on record-level city permits, whose adapters do not collapse a project's records
        assert case.get("permit_truth") is None, f"{name}: city permit truth needs per-project dedup first (measurement_map.json)"


def test_run_labels_say_what_is_counted():
    src = (ROOT / "cli/run.ts").read_text()
    assert "for new construction (Census BPS)" in src and "junior ADUs, which BPS does not\"" in src
    assert "other demolitions are not modeled" in src and "and of demolitions (observed" not in src
