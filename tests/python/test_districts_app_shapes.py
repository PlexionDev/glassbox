"""districts/app_shapes.py (D-174): WKB reading and shared-border simplification for the app's district map."""

import struct

import pytest

from districts.app_shapes import douglas_peucker, read_wkb_multipolygon, simplify_chamber
from districts.build import to_wkb


def test_wkb_round_trip():
    ring = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]
    assert read_wkb_multipolygon(to_wkb([[ring]])) == [[ring]]
    assert read_wkb_multipolygon(b"") == []
    with pytest.raises(ValueError):
        read_wkb_multipolygon(struct.pack("<BII", 1, 3, 0))


def test_douglas_peucker_keeps_ends_and_drops_small_wiggles():
    pts = [(0.0, 0.0), (1.0, 0.0001), (2.0, 0.0), (3.0, 1.0)]
    assert douglas_peucker(pts, 0.01) == [(0.0, 0.0), (2.0, 0.0), (3.0, 1.0)]


def test_shared_border_is_identical_in_both_neighbours():
    # Two squares sharing a wiggly border x = 1; the wiggle is below tolerance.
    border = [(1.0, 0.0), (1.00001, 0.25), (1.0, 0.5), (1.00001, 0.75), (1.0, 1.0)]
    left = [(0.0, 0.0), *border, (0.0, 1.0), (0.0, 0.0)]
    right = [*border[::-1], (2.0, 1.0), (2.0, 0.0), (1.0, 0.0)]
    out = simplify_chamber([("A", [[left]]), ("B", [[right]])], tol=0.001)
    a = {p for p in out["A"][0][0]}
    b = {p for p in out["B"][0][0]}
    shared_a = sorted(p for p in a if p[0] == 1.0)
    shared_b = sorted(p for p in b if p[0] == 1.0)
    assert shared_a == shared_b == [(1.0, 0.0), (1.0, 1.0)]
    assert not any(p[0] == 1.00001 for p in a | b), "wiggle dropped in both neighbours"


def _edges(out):
    from collections import Counter
    c = Counter()
    for ps in out.values():
        for p in ps:
            for r in p:
                for u, v in zip(r, r[1:]):
                    c[tuple(sorted((u, v)))] += 1
    return c


def test_three_district_junction_and_enclosed_district_have_no_gaps():
    # A (left) and B (right) split a 4x2 box; C is an island inside B (B has a hole); D sits on top of A and B.
    wig = lambda x0, y0, x1, y1, n=8: [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n + (0.00001 if 0 < i < n else 0)) for i in range(n + 1)]
    mid = wig(2.0, 0.0, 2.0, 2.0)  # A|B border, wiggle below tolerance
    top_a = wig(0.0, 2.0, 2.0, 2.0)
    top_b = wig(2.0, 2.0, 4.0, 2.0)
    a = [(0.0, 0.0), *mid, *top_a[::-1][1:], (0.0, 0.0)]
    hole = [(2.5, 0.5), (2.5, 1.5), (3.5, 1.5), (3.5, 0.5), (2.75, 0.5), (2.5, 0.5)]
    b = [(2.0, 0.0), (4.0, 0.0), (4.0, 2.0), *top_b[::-1][1:], *mid[::-1][1:]]
    c = hole[::-1]
    d = [(0.0, 2.0), *top_a[1:], *top_b[1:], (4.0, 3.0), (0.0, 3.0), (0.0, 2.0)]
    out = simplify_chamber([("A", [[a]]), ("B", [[b, hole]]), ("C", [[c]]), ("D", [[d]])], tol=0.001)
    e = _edges(out)
    single = [k for k, n in e.items() if n == 1]
    # every interior edge is used exactly twice; single-use edges are only the outer boundary of the whole box
    outer = lambda p: p[0] in (0.0, 4.0) or p[1] in (0.0, 3.0)
    assert all(outer(u) and outer(v) for u, v in single), single
    assert all(n in (1, 2) for n in e.values())
    assert all(r[0] == r[-1] for ps in out.values() for p in ps for r in p)
