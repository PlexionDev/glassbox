"""Lot-fit bins (D-382; F4 levers setbacks and max_stories, D-373 register).

Checks that can fail:
- regenerating validation/lot_size_cap_bins.json with the new lot-fit thresholds leaves the 6,000, 10,000 and 20,000
  sq ft values (and the split-lot homes) identical to the committed file, and the committed file is what the pipeline
  writes now (skipped when the processed ACS and land tables are absent);
- each threshold is computed on its own (adding thresholds cannot move another threshold's share);
- the class mean of bin shares gives the mean of the counties' shares at any threshold (the model reads it that way);
- assumptions/levers/lot_fit.yaml copies the committed bin shares exactly.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from pipeline import lot_size_cap_bins as lsb

ROOT = Path(__file__).resolve().parents[2]
COMMITTED = json.loads((ROOT / "validation/lot_size_cap_bins.json").read_text())
HAVE_DATA = all((ROOT / "data/processed" / f).exists() for f in ("acs5_housing.parquet", "county_land_area.parquet"))


def test_thresholds_are_independent():
    bins = {"lt_0115": 10, "b0115_025": 30, "b025_1": 25, "b1_10": 20, "ge_10": 5, "missing": 99}
    alone = {t: lsb.share_at_least(bins, t) for t in lsb.THRESHOLDS_SQFT}
    together = {t: lsb.share_at_least(bins, t) for t in lsb.THRESHOLDS_SQFT + lsb.LOT_FIT_THRESHOLDS_SQFT}
    assert all(alone[t] == together[t] for t in alone)
    # The share falls as the threshold rises.
    ts = sorted(together)
    assert all(together[a] >= together[b] for a, b in zip(ts, ts[1:]))


def test_mean_of_bin_shares_is_mean_of_county_shares():
    counties = [{"lt_0115": 5, "b0115_025": 40, "b025_1": 30, "b1_10": 20, "ge_10": 5},
                {"lt_0115": 50, "b0115_025": 10, "b025_1": 3, "b1_10": 1, "ge_10": 0, "missing": 7}]
    shares = [lsb.bin_shares(c) for c in counties]
    mean = {k: sum(s[k] for s in shares) / len(shares) for k, _, _ in lsb.BINS}
    for t in (4_000, 6_498.4, 9_000, 30_000):
        direct = sum(lsb.share_at_least(c, t) for c in counties) / len(counties)
        assert abs(lsb.share_at_least(mean, t) - direct) < 1e-12


def test_existing_values_unchanged_by_new_thresholds():
    """The committed file keeps the cap lever's thresholds and adds the lot-fit ones beside them."""
    assert COMMITTED["thresholds_sqft"] == [6_000, 10_000, 20_000]
    assert COMMITTED["lot_fit_thresholds_sqft"] == lsb.LOT_FIT_THRESHOLDS_SQFT
    for cls, v in COMMITTED["by_class"].items():
        for t in lsb.THRESHOLDS_SQFT + lsb.LOT_FIT_THRESHOLDS_SQFT:
            q = v[f"ge_{t}"]
            assert 0 <= q["p10"] <= q["p50"] <= q["p90"] <= 1, (cls, t)
        assert abs(sum(v["bin_shares_mean"].values()) - 1) < 1e-5, cls


# The values before D-382 (validation/lot_size_cap_bins.json at a6e01dda), written out so a change to them fails here
# even if the committed file were regenerated with it (coordinator ruling F3).
BEFORE_D382 = {
    "rural": {"ge_6000": (0.802, 0.905, 0.956), "ge_10000": (0.509, 0.783, 0.89), "ge_20000": (0.34, 0.604, 0.727),
              "homes_per_split_lot_cap_3000": (3.24, 3.7, 3.84), "homes_per_split_lot_cap_5000": (3.46, 3.63, 3.74),
              "homes_per_split_lot_cap_10000": (3.38, 3.51, 3.66)},
    "suburban": {"ge_6000": (0.765, 0.888, 0.949), "ge_10000": (0.481, 0.734, 0.855), "ge_20000": (0.302, 0.501, 0.688),
                 "homes_per_split_lot_cap_3000": (3.22, 3.6, 3.79), "homes_per_split_lot_cap_5000": (3.38, 3.5, 3.7),
                 "homes_per_split_lot_cap_10000": (3.11, 3.38, 3.62)},
    "urban": {"ge_6000": (0.78, 0.891, 0.955), "ge_10000": (0.488, 0.75, 0.872), "ge_20000": (0.302, 0.537, 0.699),
              "homes_per_split_lot_cap_3000": (3.2, 3.66, 3.81), "homes_per_split_lot_cap_5000": (3.38, 3.59, 3.73),
              "homes_per_split_lot_cap_10000": (3.14, 3.46, 3.65)},
}


def _check_before(by_class: dict) -> None:
    for cls, keys in BEFORE_D382.items():
        for k, (p10, p50, p90) in keys.items():
            assert by_class[cls][k] == {"p10": p10, "p50": p50, "p90": p90}, (cls, k)


def test_committed_file_keeps_values_before_d382():
    _check_before(COMMITTED["by_class"])


@pytest.mark.skipif(not HAVE_DATA, reason="processed ACS and land tables not built (make data)")
def test_regeneration_matches_committed_file():
    out = lsb.build()
    _check_before(out["by_class"])
    for cls, v in COMMITTED["by_class"].items():
        new = out["by_class"][cls]
        for k in ("n", "states", "ge_6000", "ge_10000", "ge_20000", "homes_per_split_lot_cap_3000",
                  "homes_per_split_lot_cap_5000", "homes_per_split_lot_cap_10000"):
            assert new[k] == v[k], (cls, k)
        assert new == v, cls
    assert {k: v for k, v in out.items() if k != "by_class"} == {k: v for k, v in COMMITTED.items() if k != "by_class"}


def test_lot_fit_yaml_copies_bin_shares():
    params = {p["id"]: p for p in yaml.safe_load((ROOT / "assumptions/levers/lot_fit.yaml").read_text())["parameters"]}
    for cls, v in COMMITTED["by_class"].items():
        for k, x in v["bin_shares_mean"].items():
            p = params[f"lf_bin_share_{cls}_{k}"]
            assert p["value"] == x and p["distribution"] == {"type": "fixed"}, (cls, k)
