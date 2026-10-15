"""Pennsylvania county parcel policy (D-035)."""

import pytest

from adapters.pa.policy import load_policy, local_parcel_counties, require_local_parcels


def test_counts_match_the_survey():
    policy = load_policy()
    assert len(policy) == 67 and len({c["fips"] for c in policy}) == 67
    by = {}
    for c in policy:
        by.setdefault(c["policy"], []).append(c["county"])
    assert len(by["use_local_parcels"]) == 35
    assert sorted(by["national_fallback_restricted_terms"]) == ["Berks", "Chester", "Greene", "Juniata", "Lehigh", "Wyoming"]
    assert sorted(by["national_fallback_no_terms"]) == [
        "Cameron", "Clinton", "Huntingdon", "Lackawanna", "Lawrence", "Northampton", "Pike", "Sullivan", "Susquehanna"]


def test_only_open_counties_may_be_fetched():
    assert "42003" in local_parcel_counties()  # Allegheny: open terms
    require_local_parcels("42003")
    with pytest.raises(PermissionError):
        require_local_parcels("42029")  # Chester: restrictive terms
    with pytest.raises(PermissionError):
        require_local_parcels("42095")  # Northampton: no terms published
    with pytest.raises(KeyError):
        require_local_parcels("36001")
