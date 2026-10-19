"""G0 item 3 (D-206, E-155): BPS reporting metadata drops masked, sealed and Connecticut rows before any value is read;
the stable rule is the registered one."""

from pipeline import g0_bps_reporting as G


def _row(year, st, co, est, rep):
    e = [0] * 12
    r = [0] * 12
    e[1], r[1] = est, rep  # 1-unit units
    return ",".join([str(year), st, co, "1", "1", "Name"] + [str(x) for x in e] + [str(x) for x in r])


def test_parse_drops_masked_sealed_and_connecticut(tmp_path):
    f = tmp_path / "co2023a.txt"
    f.write_text("h1\nh2\n \n" + "\n".join([_row(2023, "42", "001", 100, 90), _row(2023, "53", "063", 50, 50),
                                            _row(2023, "09", "001", 10, 10), _row(2023, "26", "081", 5, 5)]) + "\n")
    rows = G.parse(f)
    assert [r["geoid"] for r in rows] == ["42001"]
    assert abs(rows[0]["imputed_share"] - 0.1) < 1e-12


def test_stable_rule_as_registered():
    meta = {("42001", y): (100, 100, 0.0) for y in range(2008, 2016)}
    assert G.stable(meta, "42001", 2010) is True
    meta[("42001", 2012)] = (0, 0, 0.0)  # a year with no permits: not "reported units > 0"
    assert G.stable(meta, "42001", 2010) is False
    assert G.stable(meta, "42001", 2010, zero_years_ok=True) is True
    meta[("42001", 2013)] = (100, 90, 0.1)  # 10% imputed
    assert G.stable(meta, "42001", 2010, zero_years_ok=True) is False
    assert G.stable(meta, "42099", 2010) is None  # no metadata: neither group


def test_parse_drops_a_sealed_county_year_outside_the_masked_states(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "is_sealed", lambda geoid, year: geoid == "42003" and year >= 2023)
    f = tmp_path / "co2023a.txt"
    f.write_text("h1\nh2\n \n" + "\n".join([_row(2023, "42", "001", 100, 90), _row(2023, "42", "003", 50, 50)]) + "\n")
    assert [r["geoid"] for r in G.parse(f)] == ["42001"]


def test_anchor_only_rule_ignores_outcome_years():
    meta = {("42001", y): (100, 100, 0.0) for y in range(2008, 2011)}
    assert G.stable(meta, "42001", 2010, anchor_only=True) is True
    assert G.stable(meta, "42001", 2010) is None  # outcome years missing
