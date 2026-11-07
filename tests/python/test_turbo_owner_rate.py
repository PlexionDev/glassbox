"""D-240: the owner wanting-to-build rate reads Northeast counties only and is reproducible."""

import json
from pathlib import Path

import pytest

from pipeline.run import built_from_fixtures
from tools import turbo_owner_rate as T

ROOT = Path(__file__).resolve().parents[2]


def test_every_state_in_one_region_and_the_northeast_has_no_masked_state():
    allf = [f for r in T.REGIONS.values() for f in r]
    assert len(allf) == len(set(allf)) == 51
    assert set(T.NORTHEAST) == {"09", "23", "25", "33", "34", "36", "42", "44", "50"}
    assert not set(T.NORTHEAST) & {"53", "37", "26", "30"}


def test_reproducible_and_plausible():
    tables = ("acs5_housing", "treasury_yields_annual")
    if not all((ROOT / f"data/processed/{t}.parquet").exists() for t in tables):
        pytest.skip("ACS county housing and Treasury yield tables not built (make data-live)")
    if built_from_fixtures("acs5_housing"):  # make data FIXTURES=1 (CI): sample counties, not every county
        pytest.skip("the ACS county housing table here is the offline fixture; owner_rate.json is derived from the published table (D-322)")
    d = T.build()
    assert d == json.loads((ROOT / "validation/turbo/owner_rate.json").read_text())
    assert 0 < d["rate_per_qualified_household_per_year"] < 0.05 and d["income_qualified_households"] < d["households"]
    assert set(d["regions"]) == {"Northeast", "Midwest", "South", "West"}
    for r in d["regions"].values():
        assert 0 < r["rate_per_qualified_household_per_year"] < 0.05


def test_afford_share_is_one_half_at_the_median_income():
    # the payment at which required income equals the median gives a share of one half
    med, p80 = 80000.0, 140000.0
    lo, hi = 1e4, 2e6
    for _ in range(80):
        m = (lo + hi) / 2
        r = (0.04 + 0.018) / 12
        need = (m * 0.9 * r / (1 - (1 + r) ** -360) * 12) / 0.28
        lo, hi = (m, hi) if need < med else (lo, m)
    assert abs(T.afford_share(lo, lo, 0.0, med, p80, 0.04) - 0.5) < 1e-6
