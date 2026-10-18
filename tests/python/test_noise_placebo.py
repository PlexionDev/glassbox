"""Placebo permutation keeps each start year's set of drifts and gives every county of a state one value. Offline."""

from __future__ import annotations

from pipeline.noise_placebo import permute_drifts


def test_permutation_keeps_drifts_and_state_blocks():
    d = {"2005": {"01001": 0.1, "01003": 0.1, "02010": -0.2, "04013": 0.0, "05001": 0.3}}
    a, b = permute_drifts(d, 7), permute_drifts(d, 7)
    assert a == b  # seeded
    got = a["2005"]
    assert got["01001"] == got["01003"]
    assert sorted({c[:2]: g for c, g in got.items()}.values()) == sorted([0.1, -0.2, 0.0, 0.3])


def test_derangement_has_no_fixed_points():
    from pipeline import noise_placebo as n
    d = {str(o): {f"{s:02d}001": float(s) for s in range(1, 52)} for o in range(2005, 2020)}
    n.permute_drifts(d, 2026)
    assert all(a != b for m in n.ASSIGN.values() for a, b in m.items())


def test_bootstrap_median_change_zero_for_identical_pairs():
    from pipeline import noise_placebo as n
    pairs = {s: [(0.1 * i, 0.1 * i) for i in range(5)] for s in ("01", "02", "04")}
    assert n._boot_median_change(pairs) == 0.0
