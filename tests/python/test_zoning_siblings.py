"""Sibling zoning validation (D-045) reproduces from the committed table."""

import json

from pipeline.zoning_siblings import OUT, SIBLINGS, validate


def test_validation_reproduces():
    assert validate() == json.loads(OUT.read_text())


def test_only_unreformed_same_state_rows_are_siblings():
    rows = json.loads(SIBLINGS.read_text())["rows"]
    assert all(r["state"] in ("PA", "NH") for r in rows if r["use_as_sibling"])
    assert all(r["unit"] == "town" for r in rows if r["state"] == "NH")
    assert not any(r["use_as_sibling"] for r in rows if r["state"] in ("WA", "OR"))
    for r in rows:
        lo, hi = r["share_sf_only_low"], r["share_sf_only_high"]
        if lo is not None:
            assert lo <= r["share_sf_only"] <= hi
