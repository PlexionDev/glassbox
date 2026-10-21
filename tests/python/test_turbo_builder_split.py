"""D-240: the builder-type split parser reads Census's columns by header, and its output is reproducible."""

import json
from pathlib import Path

from tools import turbo_builder_split as T

ROOT = Path(__file__).resolve().parents[2]


def test_split_is_reproducible_and_shares_sum_to_one():
    d = T.build()
    assert d == json.loads((ROOT / "validation/turbo/builder_split.json").read_text())
    ne = d["regions"]["Northeast"]
    for y in ("2023", "2024", "2025"):
        r = ne[y]
        assert abs(r["share_for_sale_builder"] + r["share_owner_commissioned"] + r["share_rental_investor"] - 1) < 0.02
    assert d["last_year"]["Northeast"] == max(ne)
