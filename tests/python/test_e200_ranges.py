"""E-200 (D-441): the registered calibration rule and the committed scale file cli/run.ts reads."""

import json
import math
from pathlib import Path

from pipeline import e200_ranges as E

ROOT = Path(__file__).resolve().parents[2]


def test_conformal_rule_floor_and_cap():
    # k = ceil((n + 1) 0.9): with 9 scores the 9th smallest; floored at 1, capped at 3
    assert E.conformal([0.1 * i for i in range(1, 10)]) == 1.0
    assert E.conformal([1.0 + 0.1 * i for i in range(9)]) == 1.8
    assert E.conformal([5.0] * 9) == 3.0


def test_widen_keeps_the_median_and_moves_ends_on_log1p():
    m, p10 = 100.0, 40.0
    w = E.widen(p10, m, 2.0)
    assert abs(math.log1p(w) - (math.log1p(m) + 2 * (math.log1p(p10) - math.log1p(m)))) < 1e-12
    assert E.widen(m, m, 2.0) == m


def test_cells_fall_back_to_pooled_below_the_floor():
    rows = [{"level": "county", "regime": "above", "group": "small", "a": 1.0, "q": [1, 2, 3, 4, 5], "s": "01", "o": 1995}] * 10
    cells = E.fit(rows)
    assert set(cells) == {"all"}
    assert E.pick(cells, rows[0]) == (cells["all"]["lo"], cells["all"]["hi"])


def test_committed_scales_file():
    f = json.loads((ROOT / "validation/e200/range_scales.json").read_text())
    assert f["decision"] == "D-441" and f["regime_origin"] == 2025
    assert f["registration_sha256"] == E.sha256(E.REGISTRATION)
    for w in ("h1_5", "h2_6"):
        for lev in ("state", "county"):
            cells = f["scales"][w][lev]
            assert "all" in cells
            for c in cells.values():
                assert 1.0 <= c["lo"] <= 3.0 and 1.0 <= c["hi"] <= 3.0
    assert f["production_window"]["report_start_minus_last_data_year"] == {"1": "h1_5", "2": "h2_6"}


def test_calm_check_reads_the_public_archive_copies_only():
    # Paul, 2026-11-26: the calm check reads the Census archive's public copies, never the sealed folder
    chk = json.loads((ROOT / "validation/e200/bps_archive_check.json").read_text())
    assert chk["summary"] == {"files": 30, "match": 30, "mismatch": 0, "not_recorded": 0}
    src = (ROOT / "pipeline/e200_bps_archive.py").read_text() + (ROOT / "pipeline/e200_ranges.py").read_text()
    assert "raw_" + "asof" not in src and "e188_pools.state_series" not in src.replace("pipeline.e188_pools.state_series", "")
    cal = json.loads((ROOT / "validation/e200/calibration.json").read_text())
    assert cal["calm_period"]["status"].startswith("run on the Census Building Permits Survey archive")


def test_c4_closed_after_its_gate_failed():
    # the registered gate was scored once and failed, so the county spread enters no model calculation
    rec = json.loads((ROOT / "validation/e200/c4_gate_record.json").read_text())
    gate = json.loads((ROOT / "validation/e200/c4_gate.json").read_text())
    assert rec["result"] == "FAIL" and gate["pass"] is False and gate["worse"] is True
    users = [p for p in (ROOT / "model/src").glob("*.ts") if "county_yield_spread" in p.read_text()]
    users += [p for p in [ROOT / "cli/run.ts"] if "county_yield_spread" in p.read_text()]
    assert users == []
