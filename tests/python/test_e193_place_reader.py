"""E-193 leakage guard (registration `reader`; lane P): the BPS place reader refuses every 2026 value of a closed
tranche and every value past the vintage before any file is opened, and drops Pennsylvania, the excluded counties,
sealed and locked units on identifiers before any value column is parsed. Offline, synthetic files."""

from pathlib import Path

import pytest

from pipeline import e193_place_reader as R

H = ("Survey,State,6-Digit,County,Census Place,FIPS Place,FIPS MCD,Pop,CSA,CBSA,Footnote,Central,Zip,Region,Division,Number of,Place,,"
     "1-unit,,,2-units,,,3-4 units,,,5+ units,,,1-unit rep,,,2-units rep,,,3-4 units rep,,,5+ units rep\n"
     "Date,Code,ID,Code,Code,Code,Code,  ,Code,Code,Code,City,Code,Code,Code,Months Rep,Name," + ",".join(["Bldgs,Units,Value"] * 8) + "\n \n")


def _vals(b2: str = "1") -> str:
    return ",".join(["3", "3", "600000", b2, "2" if b2 != "X" else "X", "300000", "0", "0", "0", "0", "0", "0"] * 2)


def _line(st: str, county3: str, fips5: str, pop: int, vals: str, name: str = "Town") -> str:
    return f"2014,{st},000100,{county3},    ,{fips5} ,00000 ,{pop} ,999,99999, , ,00000      ,3,5,12,{name},{vals}"


def _write(raw: Path, name: str, lines: list[str]) -> None:
    raw.mkdir(parents=True, exist_ok=True)
    for rr in R.REGIONS:
        (raw / f"{rr}{name}").write_text(H + ("\n".join(lines) + "\n" if rr == "so" else ""), encoding="latin-1")


def test_2026_values_refused_before_any_file_opens(tmp_path, monkeypatch):
    # root=tmp_path: no unlock, marker or registration exists there, so nothing can reach a real file
    opened = []
    real = Path.open
    monkeypatch.setattr(Path, "open", lambda self, *a, **k: opened.append(self) or real(self, *a, **k))
    for tr in (("A",), ("B",), ("A", "B")):
        with pytest.raises(R.TestWindowRefused):
            R.read_rows("sep_ytd", [2026], tranches=tr, raw=tmp_path, root=tmp_path)
        with pytest.raises(R.TestWindowRefused):
            R.read_rows("sep_ytd", [2026], values=False, tranches=tr, raw=tmp_path, root=tmp_path)
    with pytest.raises(R.TestWindowRefused):
        R.fetch_test_files(root=tmp_path, dest=tmp_path / "x")
    with pytest.raises(R.TestWindowRefused):  # P6: the SOC public use file is gated like the 2026 rows
        R.fetch_soc_puf(root=tmp_path, dest=tmp_path / "x")
    assert not [p for p in opened if "2609y" in p.name or p.name == "soc25.xlsx"]
    assert not (tmp_path / "x").exists()


def test_values_after_the_vintage_refused(tmp_path):
    for kind, y in (("annual", 2025), ("sep_ytd", 2025), ("annual", 2026)):
        with pytest.raises(R.TestWindowRefused):
            R.read_rows(kind, [y], raw=tmp_path)
    with pytest.raises(R.TestWindowRefused):
        R.fetch_fit_files([2025])


def test_tranche_b_needs_its_fresh_registration(tmp_path):
    probs = []
    try:
        R.check_request("sep_ytd", [2026], values=True, tranches=("B",), root=tmp_path)
    except R.TestWindowRefused as e:
        probs.append(str(e))
    assert probs and "tranche B is closed" in probs[0]


def test_drops_on_identifiers_before_values(tmp_path):
    # unparseable value columns ("X") on every row that must be dropped: parsing any of them would raise
    lines = [
        _line("42", "003", "61000", 300000, _vals("X"), "Pittsburgh"),           # Pennsylvania
        _line("48", "453", "05000", 900000, _vals("X"), "Austin"),               # excluded county (Travis)
        _line("30", "031", "08950", 50000, _vals("X"), "Bozeman"),               # outside the universe (Montana)
        _line("48", "000", "00000", 0, _vals("X"), "County total"),              # county total
        _line("48", "201", "35000", 2000000, _vals("X"), "Houston"),             # excluded county (Harris)
        _line("48", "113", "00000", 9000, _vals("X"), "No place code"),          # no FIPS place
        _line("48", "029", "65000", 1400000, _vals("1"), "San Antonio"),         # kept unless locked
    ]
    _write(tmp_path, "1409y.txt", lines)
    counts: dict = {}
    locked = R._Drops(R.ROOT).locked
    if "48029" in locked:
        pytest.skip("Bexar is a locked demand unit (guard call); the kept-row case needs an unlocked county")
    rows = R.read_rows("sep_ytd", [2014], raw=tmp_path, counts=counts)[2014]
    assert [r["fips"] for r in rows] == ["4865000"]
    assert rows[0]["bldgs"]["2"] == 1
    assert counts == {"pennsylvania": 1, "excluded_county": 2, "state_outside_universe": 1, "county_total": 1, "no_fips_place": 1}


def test_locked_counties_dropped_through_the_guard_call(tmp_path):
    locked = sorted(c for c in R._Drops(R.ROOT).locked if c[:2] in R._Drops(R.ROOT).states and c not in R._Drops(R.ROOT).excluded)
    assert locked, "the demand family has locked counties in the universe states"
    c = locked[0]
    _write(tmp_path, "1409y.txt", [_line(c[:2], c[2:], "11111", 50000, _vals("X"))])
    counts: dict = {}
    assert R.read_rows("sep_ytd", [2014], raw=tmp_path, counts=counts)[2014] == []
    assert counts == {"locked_county": 1}


def test_sealed_county_year_dropped_on_identifiers(tmp_path, monkeypatch):
    import pipeline.sealed as sealed
    monkeypatch.setattr(sealed, "is_sealed", lambda g, y: g == "48491" and y >= 2014)  # synthetic seal (the guard call is replaced)
    _write(tmp_path, "1409y.txt", [_line("48", "491", "22222", 60000, _vals("X"))])
    counts: dict = {}
    assert R.read_rows("sep_ytd", [2014], raw=tmp_path, counts=counts)[2014] == []
    assert counts == {"sealed_county_year": 1}


def test_reader_opens_no_sealed_or_locked_file_itself():
    text = (R.ROOT / "pipeline/e193_place_reader.py").read_text()
    for banned in ("locked_test_set", "sealed_county_years", "retrocasts/", "fresh_adu", "data/asof"):
        assert banned not in text
