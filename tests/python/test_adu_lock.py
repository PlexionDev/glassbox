"""ADU uptake hold-out guard (D-082, E-057): the final test set's county-years never reach tuning code."""

import json
import re
import subprocess
from pathlib import Path

import pytest

from pipeline import crossval

ROOT = Path(__file__).resolve().parents[2]
SPEC = crossval.adu_final_test()
HELD = sorted(crossval.locked("adu_uptake"))


def test_final_test_set_is_the_never_read_county_years():
    assert sorted(SPEC["counties"]) == HELD and len(HELD) == 21
    assert SPEC["years"] == [2020, 2021, 2022, 2023] and SPEC["all_counties_years"] == [2024, 2025]
    assert SPEC["exposed_retired"]["years"] == [2018, 2019]


@pytest.mark.parametrize("row", [{"county_name": HELD[0], "year": 2021}, {"county_name": HELD[-1] + " County", "year": 2023},
                                 {"county_name": "Los Angeles", "year": 2024}, {"county_name": "Alameda", "year": "2025"}])
def test_synthetic_violations_fail(row):
    with pytest.raises(RuntimeError, match="D-082"):
        crossval.assert_adu_final_untouched([row], "synthetic")
    with pytest.raises(RuntimeError):
        crossval.assert_adu_tuning_rows([row], "synthetic")


def test_hold_out_counties_never_reach_a_fit_in_any_year():
    with pytest.raises(RuntimeError, match="hold-out"):
        crossval.assert_adu_tuning_rows([{"county_name": HELD[0], "year": 2018}], "synthetic")


def test_current_readers_pass():
    import polars as pl
    # Retrocast scoring and attribution of California 2017 read 2018-2019 (exposed, retired from the test set).
    scored = pl.DataFrame({"county_name": HELD + ["Los Angeles"], "year": [2018] * 22})
    crossval.assert_adu_final_untouched(scored, "ca_adu_2017 outcome years")
    # Production calibration: tuning counties, 2022-2023.
    crossval.assert_adu_tuning_rows([{"county_name": "Los Angeles", "year": y} for y in (2022, 2023)], "production fit")


def test_every_reader_of_the_ca_adu_table_calls_a_guard():
    """New tuning code that reads ca_adu_county_year must call a guard, or be listed here with its reason."""
    exempt = {"adapters/national/hcd_apr_adu.py": "writes the table",
              "pipeline/retrocast.py": "as-of build copies rows up to the cutoff; run.ts guards what a run reads"}
    guards = re.compile(r"assertAduTuningRows|assert_adu_final_untouched|assert_adu_tuning_rows")
    files = subprocess.run(["git", "grep", "-l", "ca_adu_county_year", "--", "*.py", "*.ts"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    files = [f for f in files if not f.startswith("tests/")]
    assert "cli/run.ts" in files
    for f in files:
        if f in exempt:
            continue
        assert guards.search((ROOT / f).read_text()), f"{f} reads ca_adu_county_year without the D-082 guard"


def test_lock_keeps_the_final_test_entry(tmp_path, monkeypatch):
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"locked": {}, crossval.ADU_FINAL_KEY: SPEC}))
    monkeypatch.setattr(crossval, "LOCK_FILE", lock)
    crossval.lock({"fees": ["a"]})
    assert json.loads(lock.read_text())[crossval.ADU_FINAL_KEY] == SPEC
