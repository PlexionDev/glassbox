"""G2 (D-215): signal construction and origin-safe drift fits (E-160 onward)."""

import math

import pytest

from pipeline import g2_signals as S


def test_claims_year_sum_needs_50_weeks(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "RAW", tmp_path)
    lines = ['"st","rptdate","c1","c2","c3"']
    for w in range(52):
        lines.append(f'"PA","2001-01-{1 + w % 28:02d}",{w},2001-03-01,100')
    for w in range(49):
        lines.append(f'"PA","2002-01-{1 + w % 28:02d}",{w},2002-03-01,100')
    (tmp_path / "ar539.csv").write_text("\n".join(lines) + "\n")
    c = S.claims_by_year()
    assert c["42"] == {2001: 5200.0}


def test_fit_uses_only_rows_whose_outcomes_end_by_the_origin(monkeypatch):
    seen = []
    monkeypatch.setattr(S, "x_of", lambda sig, o, s: (seen.append(o), 0.1 * (o % 3))[1])
    rows = [{"o": o, "s": s, "A": 100.0, "L": 20.0} for o in range(1990, 2020) for s in ("01", "02", "42")]
    f = S.fit("claims", rows, 2008, "42")
    assert seen and max(seen) <= 2008 and f["n"] == 2 * (2008 - 1990 + 1)


def test_F_is_the_five_year_factor():
    assert S.F(0.0) == 0.0
    g = 0.05
    assert abs(S.F(g) - math.log(sum(math.exp(g * h) for h in range(1, 6)) / 5)) < 1e-12


@pytest.mark.skipif(not (S.ROOT / S.EP).exists(), reason="the as-of early permit file is not built on this machine (D-322)")
def test_backtests_seal_the_early_permit_file_and_report_the_drop():
    S.check_ep_sealed()  # refuses a sealed county-year in the 1990s file
    import json
    for n in ("champion", "claims"):
        f = S.out_dir(n) / "rows.json"
        if f.exists():  # outputs are not committed; when present, the back-test's own drop is recorded
            assert json.loads(f.read_text())["settings"]["sealed_excluded"]["county_years_dropped"] > 0


def test_fdic_signal_is_the_log_change_of_december_balances(tmp_path, monkeypatch):
    import json as _j
    monkeypatch.setattr(S, "RAW", tmp_path)
    (tmp_path / S.SIGNALS["fdic"]["file"]).write_text(_j.dumps({"2007": {"PA": 200.0, "XX": 5}, "2008": {"PA": 100.0}, "2009": {"PA": 0}}))
    S._X.pop("fdic", None)
    assert abs(S.x_of("fdic", 2008, "42") - math.log(0.5)) < 1e-12
    assert S.x_of("fdic", 2009, "42") is None  # a zero balance leaves x missing
    S._X.pop("fdic", None)


def test_qcew_signal_is_lagged_one_year(tmp_path, monkeypatch):
    import json as _j
    monkeypatch.setattr(S, "RAW", tmp_path)
    (tmp_path / S.SIGNALS["qcew"]["file"]).write_text(_j.dumps({"42": {"2007": {"2361": 50.0, "238": 50.0}, "2008": {"2361": 25.0, "238": 25.0},
                                                                         "2009": {"2361": None, "238": 10.0}}}))
    S._X.pop("qcew", None)
    # x at start year 2009 uses 2008 over 2007 (2009's averages are not public by 1 June 2010)
    assert abs(S.x_of("qcew", 2009, "42") - math.log(0.5)) < 1e-12
    assert S.x_of("qcew", 2010, "42") is None  # a suppressed component leaves the year missing
    S._X.pop("qcew", None)


def test_nrc_signal_is_regional_starts_over_completions(tmp_path, monkeypatch):
    import json as _j
    monkeypatch.setattr(S, "RAW", tmp_path)
    reg = {r: {"2009": 100.0} for r in ("Northeast", "Midwest", "South", "West")}
    comps = {r: {"2009": 200.0} for r in reg}
    (tmp_path / S.SIGNALS["nrc"]["file"]).write_text(_j.dumps({"starts": reg, "comps": comps}))
    S._X.pop("nrc", None)
    assert abs(S.x_of("nrc", 2009, "42") - math.log(0.5)) < 1e-12 and S.x_of("nrc", 2009, "06") == S.x_of("nrc", 2009, "42")
    S._X.pop("nrc", None)
