"""Search lane: the committed place indexes (app/public/bundles/<st>/places.json) rebuild from the Census files on disk."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline import district_places as dp

ROOT = Path(__file__).resolve().parents[2]
NEEDS = [dp.BLOCKS, dp.PL_DIR / "dc2020.pl.zip", dp.PL_DIR / "nh2020.pl.zip"]


@pytest.mark.skipif(not all(p.exists() for p in NEEDS), reason="needs the Census PL files and make districts output")
@pytest.mark.parametrize("st", ["11", "33"])
def test_committed_index_rebuilds(st: str) -> None:
    import polars as pl

    blocks = pl.read_parquet(dp.BLOCKS, columns=["block", "state_fips", "sldl_district", "sldu_district"]).filter(pl.col("state_fips") == st)
    doc = dp.build_state(st, blocks)
    committed = json.loads((ROOT / "app/public/bundles" / doc["abbr"].lower() / "places.json").read_text())
    assert doc == committed


def test_skips_pennsylvania_and_montana() -> None:
    assert set(dp.SKIP) == {"42", "30"}
    assert not (ROOT / "app/public/bundles/mt").exists()
