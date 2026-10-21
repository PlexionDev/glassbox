"""Census 2000 national ages adapter (D-246): tables located by published totals and structure; the fixture extract
reads back with the eight H16 bands, householders summing to the national occupied total."""

from pathlib import Path

import pytest

from adapters.national import census_2000_national_age as A

ROOT = Path(__file__).resolve().parents[2]


def test_tables_found_by_total_and_structure():
    owner, renter = [1, 2, 3, 4, 5, 6, 7, 8], [8, 7, 6, 5, 4, 3, 2, 1]
    total = sum(owner) + sum(renter)
    v = [7, total, sum(owner), *owner, sum(renter), *renter, 3]
    old = A.TOTAL_OCC
    try:
        A.TOTAL_OCC = total
        assert A.find_h16(v) == 1
        with pytest.raises(ValueError):
            A.find_h16([total] * 25)
    finally:
        A.TOTAL_OCC = old


def test_fixture_extract():
    df = A.clean(ROOT / "data/sample/census_2000_national_age", {})
    assert df["age_band"].to_list() == A.BANDS
    assert df["householders"].sum() == A.TOTAL_OCC
    assert (df["population"] > df["householders"]).all()
