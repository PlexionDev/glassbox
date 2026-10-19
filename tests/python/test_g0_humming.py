"""G0 follow-up (D-206, E-157): humming's back-test calibration status rests on origin-safe (rolling-origin) widths; the
all-origin figure, whose 2010-2014 widths use later outcomes, is shown beside it and never gates."""

import json
from pathlib import Path

from pipeline import humming as H

ROOT = Path(__file__).resolve().parents[2]


def test_backtest_gating_rows_are_origin_safe():
    c1 = next(c for c in json.loads((ROOT / "validation/humming.json").read_text())["criteria"] if c["id"] == 1)
    bt = [r for r in c1["rows"] if r["source"] in (H.SRC_ROLLING, H.SRC_OLD)]
    assert any(r["gating"] for r in bt)
    assert all(r["source"] == H.SRC_ROLLING for r in bt if r["gating"])
    old = [r for r in bt if r["source"] == H.SRC_OLD]
    assert old and not any(r["gating"] for r in old)


def test_rolling_rows_come_from_rolling_pools_only():
    main = json.loads((ROOT / H.ROLLING_MAIN).read_text())
    assert main["settings"]["calibration"]["mode"].startswith("rolling origin")
    for o, pool in main["settings"]["pools"].items():
        assert all(int(x) + 5 <= int(o) for x in pool["origins"]), o
