"""Builder economics R2/R3 derived inputs (pipeline/builder_econ_inputs.py): the pure helpers. Offline, synthetic data."""

import math

from pipeline import builder_econ_inputs as B


def test_age_zero_matches_the_typescript_rule():
    ages = [B.band_age(2024, 2020, None), B.band_age(2024, 2010, 2019), B.band_age(2024, 2000, 2009)]
    assert ages == [0.5, 7.5, 17.5]
    v = B.age_zero([1500, 1300, 1100], ages)
    ys = [math.log(x) for x in (1500, 1300, 1100)]
    ma, my = sum(ages) / 3, sum(ys) / 3
    slope = sum((a - ma) * (y - my) for a, y in zip(ages, ys)) / sum((a - ma) ** 2 for a in ages)
    assert v >= 1500 and abs(v - 1500 * math.exp(-slope * 0.5)) < 1e-9  # the hand calculation of rebuild-r2.test.ts fix 3a
    assert B.age_zero([1500, 1600], ages[:2]) == 1500  # a rising gradient is not extrapolated
    assert B.age_zero([None, 1300], ages[:2]) is None  # no newest band: the state premium is used


def test_shrinkage_falls_back_to_the_state():
    out, mean, tau2 = B.eb_shrink({"a": (math.log(1.4), 0.05), "b": (math.log(1.2), 0.05), "c": (None, float("nan"))})
    assert out["c"]["source"] == "state" and out["c"]["log"] == mean
    assert min(out["a"]["log"], out["b"]["log"]) >= math.log(1.2) - 1e-12


def test_product_adjustment_shrinks_toward_one_by_records():
    pr = {"pumas": {"state": {"median": {"num": 1000.0, "den": 2000.0}, "n": {"num": 0, "den": 500}}}}
    assert B.product_adjustment(pr, "num", "den")["adjustment"] == 1.0  # no records: no adjustment
    pr["pumas"]["state"]["n"]["num"] = 200
    a = B.product_adjustment(pr, "num", "den")
    assert abs(a["adjustment"] - math.exp(0.5 * math.log(0.5))) < 1e-12  # n / (n + 200) = 0.5


def test_year_built_codes():
    assert B._built_within("2016", "YRBLT", 2024) and not B._built_within("2014", "YRBLT", 2024)
    # YBL (2013-2017 PUMS): 08 = 2000-2004, 09 = 2005, ..., 21 = 2017; the last decade of 2017 starts in 2008 (code 12)
    assert B._built_within("12", "YBL", 2017) and not B._built_within("11", "YBL", 2017) and not B._built_within("08", "YBL", 2017)


def test_rhfs_old_codes_mean_more_than_ten_years():
    assert B.RHFS_OLD == {2015: 4, 2021: 5}  # 2015 code 4 = 2000-2004; 2021 code 5 = 2005-2009 (codebooks)


def test_no_place_permit_reader_is_used():
    src = (B.ROOT / "pipeline/builder_econ_inputs.py").read_text()
    assert "census_bps_place" not in src and "e184_place_reader" not in src
