"""E-129 lock-in measure and registered feasibility rule (pipeline/e129_lockin.py)."""

import pytest

from pipeline import e129_lockin as e


def _b(lt3, b34, b45, b56, ge6):
    return {"PCT_INTRATE_LT_3": lt3, "PCT_INTRATE_3_4": b34, "PCT_INTRATE_4_5": b45, "PCT_INTRATE_5_6": b56, "PCT_INTRATE_GE_6": ge6}


def test_share_below_interpolates_inside_the_bucket():
    b = _b(10, 30, 40, 15, 5)
    assert e.share_below(b, 4.0) == pytest.approx(0.40)
    assert e.share_below(b, 4.5) == pytest.approx(0.60)
    assert e.share_below(b, 2.0) == pytest.approx(0.0)
    assert e.share_below(b, 9.0) == pytest.approx(1.0)
    assert e.share_below(b, 7.0) == pytest.approx(0.975)  # >= 6% bucket spread over 6-8%


def test_share_below_normalises_rounded_percentages():
    assert e.share_below(_b(20, 20, 20, 20, 21), 8.0) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        e.share_below(_b(0, 0, 0, 0, 0), 4.0)


def test_channel_a_series_from_2013_cannot_inform_the_bust():
    r = e.channel_a(2013)
    assert r["informed_start_years_registered_lag"] == [2014, 2015, 2016, 2017, 2018, 2019]
    assert r["informed_start_years_lenient_lag0"][0] == 2013
    assert not r["checks"]["F_a1_bust_start_years_informed"]["pass"]
    assert not r["checks"]["F_a2_start_years_informed"]["pass"]
    assert r["non_overlapping_training_years"]["2016"] == []
    assert not r["feasible"]


def test_channel_a_long_series_is_feasible():
    r = e.channel_a(1998)
    assert r["feasible"] and len(r["informed_start_years_registered_lag"]) == 15


def test_channel_b_needs_the_whole_release_window():
    r = e.channel_b(2013)
    assert r["windows"][0]["years_missing"] == [2009]
    assert not r["feasible"]
    # Even full coverage of the single 2010-2020 window leaves 4 validation state-windows, below the registered 10.
    full = e.channel_b(2000)
    assert full["checks"]["F_b1_release_window_fully_covered"]["pass"]
    assert not full["checks"]["F_b2_validation_state_windows"]["pass"]


def _row(**kw):
    r = {"GEOLEVEL": "State", "GEOID": "PA", "MARKET": "All Mortgages", "SERIESID": "PCT_INTRATE_LT_3", "QUARTER": "4", "YEAR": "2015", "SUPPRESSED": "0", "VALUE1": "10"}
    r.update(kw)
    return r


def test_bucket_table_keeps_complete_q4_unsuppressed_rows_only():
    ids = [b for b, _, _ in e.BUCKETS]
    rows = [_row(SERIESID=i) for i in ids]
    rows += [_row(SERIESID=i, GEOID="NH") for i in ids[:-1]]           # missing a bucket
    rows += [_row(SERIESID=i, GEOID="VT", QUARTER="3") for i in ids]    # wrong quarter
    rows += [_row(SERIESID=i, GEOID="ME", MARKET="Enterprise Acquisitions") for i in ids]
    rows += [_row(SERIESID=ids[0], GEOID="RI", SUPPRESSED="1")] + [_row(SERIESID=i, GEOID="RI") for i in ids[1:]]
    rows += [_row(SERIESID=ids[0], GEOID="CT", VALUE1="")] + [_row(SERIESID=i, GEOID="CT") for i in ids[1:]]
    dropped: list = []
    t = e.bucket_table(rows, "State", dropped)
    assert list(t) == [("PA", 2015)]
    assert sorted(g for g, _ in dropped) == ["CT", "NH", "RI"]


def test_market_rate_uses_national_home_purchase_q4():
    rows = [_row(GEOLEVEL="National", MARKET="All Mortgages (Home Purchase)", SERIESID="AVE_INTRATE", VALUE1="4.2"),
            _row(GEOLEVEL="National", MARKET="All Mortgages", SERIESID="AVE_INTRATE", YEAR="2016", VALUE1="9"),
            _row(GEOLEVEL="National", MARKET="All Mortgages (Home Purchase)", SERIESID="AVE_INTRATE", YEAR="2017", QUARTER="2", VALUE1="9")]
    assert e.market_rate(rows) == {2015: 4.2}


def test_bucket_edges_and_fold_boundary():
    b = _b(10, 30, 40, 15, 5)
    assert e.share_below(b, 3.0) == pytest.approx(0.10)
    assert e.share_below(b, 6.0) == pytest.approx(0.95)
    f = e.oos_folds([2010, 2014, 2015])
    assert f[2010] == [2015]  # |difference| 4 excluded, 5 included
