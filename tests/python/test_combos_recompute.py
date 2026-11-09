"""D-367 (review M4c): an independent recomputation of combined bills, not written by the builder.

From each bill's own statewide draws (validation/combos/state_draws.json, copied from the run's ledger dump), this
recomputes in Python: each bill alone against the published answer bundle, and for every combination that needs no lot
ledger (no ADU bill together with HB 2185) the combined figure and the interaction, draw by draw, against the committed
bundle (app/public/bundles/pa/combos.json). Percentiles are linear between order statistics, as model/src/stats.ts."""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DRAWS = json.loads((ROOT / "validation/combos/state_draws.json").read_text())
BUNDLE = json.loads((ROOT / "app/public/bundles/pa/combos.json").read_text())
ANSWERS = json.loads((ROOT / "app/public/bundles/pa/answers.json").read_text())


def _q(xs: list[float], q: float) -> float:
    s = sorted(xs)
    h = (len(s) - 1) * q
    lo = math.floor(h)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (h - lo) * (s[hi] - s[lo])


def _triple(xs: list[float]) -> list[int]:
    return [math.floor(_q(xs, q) + 0.5) for q in (0.1, 0.5, 0.9)]  # Math.round


def test_alone_draws_reproduce_the_published_figures():
    choices = {c["id"]: c for c in ANSWERS["choices"]}
    for econ, bills in DRAWS["economies"].items():
        for b, xs in bills.items():
            assert len(xs) == BUNDLE["draws"]
            f = choices[b]["conditions"][econ]["five_year"]
            assert _triple(xs) == [f["p10"], f["p50"], f["p90"]], (econ, b)


def test_composable_combinations_recomputed_independently():
    checked = 0
    for c in BUNDLE["combos"]:
        bills = c["bills"]
        if c["shared_lots"]:
            continue
        for econ, e in c["economies"].items():
            d = DRAWS["economies"][econ]
            adu = "hb2186" if "hb2186" in bills else "sb1346" if "sb1346" in bills else None  # union reach: HB 2186's
            parts = ([adu] if adu else []) + [b for b in ("hb2185", "hb2155") if b in bills]
            n = BUNDLE["draws"]
            combined = [sum(d[p][i] for p in parts) for i in range(n)]
            inter = [combined[i] - sum(d[b][i] for b in bills) for i in range(n)]
            assert _triple(combined) == e["combined"]["q"], (c["id"], econ, "combined")
            assert _triple(inter) == e["interaction"]["q"], (c["id"], econ, "interaction")
            if "hb2186" in bills and "sb1346" in bills:
                assert all(abs(inter[i] + d["sb1346"][i]) < 1e-6 for i in range(n)), "interaction is minus SB 1346 alone"
            checked += 1
    assert checked == 5 * 3  # five composable combinations, three economies
