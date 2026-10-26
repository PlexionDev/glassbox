"""E-184 leakage guard (docs/BUILDER-ECONOMICS-R1.md section 6, risk 6): the BPS place reader refuses test-window permit
values until the scoring commit, and drops excluded, sealed and out-of-universe rows unread. Offline, synthetic files."""

import json
from pathlib import Path

import pytest

from pipeline import e184_place_reader as R

ROOT = Path(__file__).resolve().parents[2]
H08 = ("Survey,State,6-Digit,County,Census Place,FIPS Place,FIPS MCD,Pop,CSA,CBSA,Footnote,Central,Zip,Region,Division,Number of,Place,,"
       "1-unit,,,2-units,,,3-4 units,,,5+ units,,,1-unit rep,,,2-units rep,,,3-4 units rep,,,5+ units rep\n"
       "Date,Code,ID,Code,Code,Code,Code,  ,Code,Code,Code,City,Code,Code,Code,Months Rep,Name," + ",".join(["Bldgs,Units,Value"] * 8) + "\n\n")
H95 = ("Survey,State,6-Digit,County,MSA/,PMSA,Region,Division,Number of,,Place,,1-unit,,,2-units,,,3-4 units,,,5+ units,,,"
       "1-unit rep,,,2-units rep,,,3-4 units rep,,,5+ units rep\n"
       "Date,Code,ID,Code,CMSA,Code,Code,Code,Months Rep,,Name," + ",".join(["Bldgs,Units,Value"] * 8) + "\n\n")


def _vals(b2: str = "1") -> str:
    # imputed (1, 2, 3-4, 5+) then reported, each bldgs, units, value
    return ",".join(["3", "3", "600000", b2, "2" if b2 != "X" else "X", "300000", "0", "0", "0", "0", "0", "0"] * 2)


def _write(raw: Path, year: int, lines: list[str]) -> None:
    raw.mkdir(parents=True, exist_ok=True)
    head = H08 if year >= 2007 else H95
    for rr in R.REGIONS:
        (raw / f"{rr}{year}a.txt").write_text(head + ("\n".join(lines) + "\n" if rr == "so" else ""), encoding="latin-1")


def _line(year: int, st: str, county3: str, id6: str, name: str, vals: str) -> str:
    if year >= 2007:
        return f"{year},{st},{id6},{county3},    ,01080 ,01220 ,12000 ,278,25540, , ,06232      ,3,5,12,{name},{vals}"
    return f"{year % 100:02d}99,{st},{id6},{county3},3280,9999,3,5,12,12,{name},{vals}"


def _reg(tmp: Path, scored: bool = False) -> Path:
    reg = json.loads((ROOT / "validation/registrations/e184_registration.json").read_text())
    if scored:
        reg["scoring_commit"] = "abc123"
    p = tmp / "e184.json"
    p.write_text(json.dumps(reg))
    return p


def test_first_test_year_matches_the_registration():
    assert R.first_test_outcome_year() == R.FIRST_TEST_OUTCOME_YEAR == 2010
    assert max(R.registration()["test_set"]["fit_years"]) == R.FIRST_TEST_OUTCOME_YEAR - 1


def test_registered_file_has_no_scoring_commit_yet():
    assert R.scoring_commit() is None  # E-184 is registered and unscored (D-295); R2 and R3 run before its score


def test_refuses_test_window_values_before_opening_any_file(tmp_path):
    reg = _reg(tmp_path)
    missing = tmp_path / "no_such_dir"  # a file open would raise FileNotFoundError; the refusal comes first
    for years in ([2010], [2009, 2010], range(1995, 2026), [2025]):
        with pytest.raises(R.TestWindowRefused):
            R.read_place_rows(years, raw=missing, path=reg)


def test_fit_window_values_are_read(tmp_path):
    raw = tmp_path / "raw"
    _write(raw, 2009, [_line(2009, "01", "073", "001000", "Birmingham", _vals())])
    got = R.read_place_rows([2009], raw=raw, path=_reg(tmp_path))[2009]
    assert len(got) == 1 and got[0]["county"] == "01073" and got[0]["name"] == "Birmingham"
    assert got[0]["bldgs"] == {"1": 3, "2": 1, "3-4": 0, "5+": 0} and got[0]["units"]["2"] == 2


def test_pre_2007_layout_is_read(tmp_path):
    raw = tmp_path / "raw"
    _write(raw, 1995, [_line(1995, "01", "073", "001000", "Birmingham", _vals())])
    got = R.read_place_rows([1995], raw=raw, path=_reg(tmp_path))[1995]
    assert got[0]["name"] == "Birmingham" and got[0]["fips"] is None and got[0]["bldgs"]["2"] == 1


def test_identifiers_only_for_test_years(tmp_path):
    raw = tmp_path / "raw"
    _write(raw, 2015, [_line(2015, "01", "073", "001000", "Birmingham", _vals(b2="X"))])  # a value column is unparseable
    got = R.read_place_rows([2015], values=False, raw=raw, path=_reg(tmp_path))[2015]
    assert len(got) == 1 and "bldgs" not in got[0] and "units" not in got[0]


def test_opens_only_at_the_scoring_commit(tmp_path):
    raw = tmp_path / "raw"
    _write(raw, 2015, [_line(2015, "01", "073", "001000", "Birmingham", _vals())])
    with pytest.raises(R.TestWindowRefused):
        R.read_place_rows([2015], raw=raw, path=_reg(tmp_path))
    got = R.read_place_rows([2015], raw=raw, path=_reg(tmp_path, scored=True))[2015]
    assert got[0]["bldgs"]["2"] == 1


@pytest.mark.parametrize("st,county3,why", [
    ("27", "053", "Hennepin, excluded"), ("48", "453", "Travis, excluded"), ("41", "051", "Multnomah, excluded"),
    ("48", "201", "Harris, excluded"), ("37", "183", "Wake, excluded"), ("37", "063", "Durham, excluded"),
    ("26", "081", "Kent, excluded"), ("42", "003", "PA, outside the universe"), ("53", "063", "Spokane 2022, sealed"),
    ("30", "031", "Montana 2024, sealed"), ("01", "000", "a county total")])
def test_dropped_rows_are_never_parsed(tmp_path, st, county3, why):
    raw = tmp_path / "raw"
    year = 2024 if st == "30" else 2022
    bad = _line(year, st, county3, "009000", why, _vals(b2="X"))  # parsing its values would raise ValueError
    good = _line(year, "01", "073", "001000", "Birmingham", _vals())
    _write(raw, year, [bad, good])
    got = R.read_place_rows([year], raw=raw, path=_reg(tmp_path, scored=True))[year]
    assert [g["county"] for g in got] == ["01073"]


def test_sealed_years_before_the_seal_stay_in(tmp_path):
    raw = tmp_path / "raw"
    _write(raw, 2005, [_line(2005, "53", "063", "009000", "Spokane", _vals())])
    assert [g["county"] for g in R.read_place_rows([2005], raw=raw, path=_reg(tmp_path))[2005]] == ["53063"]


def test_no_count_of_refused_or_dropped_values():
    assert not [n for n in dir(R) if "withheld" in n.lower() or "dropped" in n.lower() or n.lower().startswith("count")]
