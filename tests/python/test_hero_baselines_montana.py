"""pipeline/hero_baselines.py never runs, reads or writes Montana (D-535; coordinator, 2026-12-12): Montana is held back
and sealed, so the default state list leaves it out and an explicit --only list naming it is refused."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pipeline import hero_baselines as hb

SRC = (Path(__file__).resolve().parents[2] / "pipeline" / "hero_baselines.py").read_text()


def test_default_list_leaves_montana_out():
    codes = hb.state_codes(None)
    assert "MT" not in codes and "30" not in codes.values()
    assert len(codes) == len(hb.CODE) - 1 == 50  # 49 states and DC


@pytest.mark.parametrize("only", ["MT", "mt", "PA,MT", " co , Mt "])
def test_only_naming_montana_is_refused(only):
    with pytest.raises(SystemExit, match="Montana is held back and sealed"):
        hb.state_codes(only)


def test_only_list_is_honoured():
    assert hb.state_codes("pa, co") == {"PA": "42", "CO": "08"}
    with pytest.raises(SystemExit, match="unknown states"):
        hb.state_codes("XX")


def test_every_loop_goes_through_state_codes():
    # the run, compare and write loops read the filtered list, never the full CODE table
    body = SRC[SRC.index("def main()"):]
    assert "codes = state_codes(a.only)" in body
    assert not re.search(r"CODE\.(items|values|keys)\(\)", body), "main() must not iterate the full state table"
