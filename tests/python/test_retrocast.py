"""Retrocast harness (D-072): publication lags, ACS vintages, case checks, the outcome gate, adapter parsing."""

import datetime as dt
import json
import subprocess
from pathlib import Path

import pytest

from adapters.national import census_acs_seq as seq
from adapters.national import census_bps as bps
from adapters.national import census_bps_place as bpsp
from pipeline import retrocast as R


def test_last_published_year_follows_each_series_lag():
    # BPS annual county files come out about May: on 2016-12-31 the latest full year is 2015.
    assert R.last_published_year(dt.date(2016, 12, 31), 5) == 2015
    assert R.last_published_year(dt.date(2017, 4, 30), 5) == 2015
    assert R.last_published_year(dt.date(2017, 5, 1), 5) == 2016
    # QCEW (about September) and Treasury (January).
    assert R.last_published_year(dt.date(2017, 8, 31), 9) == 2015
    assert R.last_published_year(dt.date(2017, 1, 1), 1) == 2016


def test_acs_vintage_public_on_the_date():
    assert R.acs_vintage(dt.date(2016, 12, 31)) == 2015  # 2011–2015 released December 2016
    assert R.acs_vintage(dt.date(2016, 12, 1)) == 2014
    assert R.acs_vintage(dt.date(2022, 1, 1)) == 2019  # 2016–2020 was delayed to March 2022
    assert R.acs_vintage(dt.date(2022, 7, 1)) == 2020


def _case(tmp_path, monkeypatch, **over):
    monkeypatch.setattr(R, "CASES", tmp_path)
    c = {"id": "x", "label": "tuning", "reform": "r", "as_of_date": "2016-12-31", "state": "06", "horizon_start_year": 2017,
         "forecast": {"geography": "state", "measure": "increment", "scenario": "adu_benchmark"}, "scoring_rule": "inside 80%"} | over
    (tmp_path / f"{c['id']}.json").write_text(json.dumps(c))
    return c["id"]


def test_case_file_checks(tmp_path, monkeypatch):
    assert R.load_case(_case(tmp_path, monkeypatch))["label"] == "tuning"
    with pytest.raises(SystemExit):
        R.load_case(_case(tmp_path, monkeypatch, id="y", label="blind"))


def test_smoke_cases_are_never_preregistered_or_scored(tmp_path, monkeypatch):
    cid = _case(tmp_path, monkeypatch, id="s", label="smoke")
    for f in (R.prereg, R.score):
        with pytest.raises(SystemExit, match="smoke"):
            f(cid)


def test_outcome_gate_needs_a_committed_unchanged_prereg(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "validation/retrocasts/c").mkdir(parents=True)
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
    git("init", "-q")
    monkeypatch.setattr(R, "ROOT", repo)
    monkeypatch.setattr(R, "CASE_OUT", repo / "validation/retrocasts")
    assert not R.may_load_outcomes("c")  # no prereg
    p = repo / "validation/retrocasts/c/prereg.json"
    p.write_text("{}")
    assert not R.may_load_outcomes("c")  # written, not committed
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qm", "prereg")
    assert R.may_load_outcomes("c")
    p.write_text('{"changed": 1}')
    assert not R.may_load_outcomes("c")  # edited after the commit


def test_extract_reads_the_preregistered_quantity():
    run = {"baseline": {"five_year_total": {"p10": 1, "p50": 2, "p90": 3}},
           "scenarios": [{"scenario": "adu_benchmark", "increment_vs_baseline": {"five_year_total": {"p10": 4, "p50": 5, "p90": 6}}}],
           "place": {"baseline": {"five_year_total": {"p10": 7, "p50": 8, "p90": 9}},
                     "scenarios": {"adu_benchmark": {"increment_vs_baseline_five_year": {"p50": 10}, "with_reform_five_year_total": {"p50": 11}}}}}
    assert R.extract(run, {"geography": "state", "measure": "increment", "scenario": "adu_benchmark"})["p50"] == 5
    assert R.extract(run, {"geography": "state", "measure": "baseline"})["p50"] == 2
    assert R.extract(run, {"geography": "place", "measure": "with_reform", "scenario": "adu_benchmark"})["p50"] == 11


def test_1990s_bps_survey_dates_parse_to_years(tmp_path):
    f = tmp_path / "co1990a.txt"
    f.write_text("Survey , FIPS\nDate , State\n\n9099  ,     01  , 001  , 3  , 6  , Autauga County  , 87  , 87  , 4491772  , 0  , 0  , 0  , 0  , 0  , 0  , 0  , 0  , 0  , 87  , 87  , 4491772  , 0  , 0  , 0  , 0  , 0  , 0  , 0  , 0  , 0\n")
    r = bps.parse_file(f)[0]
    assert (r["year"], r["geoid"], r["units_1"]) == (1990, "01001", 87)


def _lookup(newest="Built 2014 or later"):
    rows = ["File ID,Table ID,Sequence Number,Line Number,Start Position,Total Cells in Table,Total Cells in Sequence,Table Title,Subject Area"]
    pos = 7
    for t, cols in seq.COLUMNS.items():
        n = max(int(x) for x in cols)
        rows.append(f"ACSSF,{t.upper()},0001,,{pos},{n} CELLS,,TITLE,Housing")
        for ln in range(1, n + 1):
            label = seq.LABELS.get((t, f"{ln:03d}"), "something").replace("{newest}", newest)
            rows.append(f'ACSSF,{t.upper()},0001,{ln},,,,"{label}",')
        pos += n
    return "\n".join(rows)


def test_acs_sequence_lookup_checks_line_meanings():
    cells = seq._lookup_cells(_lookup(), 2015)
    assert cells["b25001"]["001"] == 6  # 0-based column of start position 7
    assert "003" not in cells["b25034"]  # year-built bands that change meaning by vintage are not read
    with pytest.raises(ValueError, match="B25034 line 002"):
        seq._lookup_cells(_lookup(newest="Built 2010 or later"), 2015)


def test_bps_place_regions():
    assert bpsp._region("42") == ("Northeast", "ne") and bpsp._region("53") == ("West", "we") and bpsp._region("48") == ("South", "so")
