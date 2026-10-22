"""Retrocast harness (D-072): publication lags, ACS vintages, case checks, the outcome gate, adapter parsing."""

import datetime as dt
import json
import os
import subprocess
from pathlib import Path

import pytest

from adapters.national import census_acs_seq as seq
from adapters.national import census_bps as bps
from adapters.national import census_bps_place as bpsp
from pipeline import retrocast as R


def test_last_published_year_uses_each_series_public_month_with_a_margin():
    # BPS annual county files come out about May; taken as public from 1 June. Inside the release month: not yet.
    month = R.SERIES["permits_county_annual"][0]
    assert R.last_published_year(dt.date(2016, 12, 31), month) == 2015
    assert R.last_published_year(dt.date(2017, 5, 20), month) == 2015
    assert R.last_published_year(dt.date(2017, 6, 1), month) == 2016
    # QCEW (about September): public from 1 October.
    assert R.last_published_year(dt.date(2017, 9, 15), R.SERIES["qcew_county_annual"][0]) == 2015


def test_acs_vintage_public_on_the_date():
    assert R.acs_vintage(dt.date(2016, 12, 31)) == 2015  # 2011–2015 released 8 December 2016
    assert R.acs_vintage(dt.date(2016, 12, 8)) == 2014  # release day itself: not yet
    assert R.acs_vintage(dt.date(2019, 12, 18)) == 2017  # 2014–2018 came out 19 December 2019
    assert R.acs_vintage(dt.date(2022, 1, 1)) == 2019  # 2016–2020 was delayed to March 2022
    assert R.acs_vintage(dt.date(2022, 3, 18)) == 2020
    assert R.acs_vintage(dt.date(2014, 12, 20)) == 2012  # unknown release dates: public only from 1 January two years on


def _case(tmp_path, monkeypatch, **over):
    monkeypatch.setattr(R, "CASES", tmp_path)
    c = {"id": "x", "label": "tuning", "reform": "r", "reform_date": "2017-01-01", "as_of_date": "2016-12-31", "state": "06", "horizon_start_year": 2017,
         "forecast": {"geography": "state", "measure": "increment", "scenario": "adu_benchmark"}, "scoring_rule": "inside 80%"} | over
    (tmp_path / f"{c['id']}.json").write_text(json.dumps(c))
    return c["id"]


def test_case_file_checks(tmp_path, monkeypatch):
    assert R.load_case(_case(tmp_path, monkeypatch))["label"] == "tuning"
    for bad in ({"label": "blind"}, {"horizon_start_year": 2016}, {"reform_date": "2016-06-01"},
                {"place": {"geoid": "0644000", "county": "06037"}}):  # a city case must state single_county
        with pytest.raises(SystemExit):
            R.load_case(_case(tmp_path, monkeypatch, id="y", **bad))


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
    commit = lambda: (git("add", "."), git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qm", "prereg"))
    p.write_text("{}")
    commit()
    assert not R.may_load_outcomes("c")  # committed but malformed
    good = {k: "x" for k in R.PREREG_KEYS} | {"case_id": "c", "forecast_80pct": {"p10": 1, "p50": 2, "p90": 3}}
    p.write_text(json.dumps(good))
    assert not R.may_load_outcomes("c")  # written, not committed
    commit()
    assert R.may_load_outcomes("c")
    p.write_text(json.dumps(good | {"run_id": "changed"}))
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
    with pytest.raises(ValueError, match="B25034 line 011"):  # a renumbered table fails loudly
        seq._lookup_cells(_lookup().replace("built 1939 or earlier", "Built 1940 to 1949"), 2015)


def _lookup_2011():
    """The 2007–2011 release's lookup layout (E-071): other header names, '.' placeholders, quoted fields, and
    B25034 with one band fewer (oldest band on line 10)."""
    rows = ['"fileid","Table ID","seq","Line Number Decimal M Lines","position","cells","total","Long Table Title","subject_area"']
    pos = 7
    for t, cols in seq.COLUMNS.items():
        n = max(int(x) for x in cols) - (1 if t == "b25034" else 0)
        rows.append(f'"ACSSF","{t.upper()}","0001",".","{pos}","{n} CELLS",".","TITLE","Housing"')
        rows.append(f'"ACSSF","{t.upper()}","0001",".",".","",".","Universe:  Housing units",""')
        for ln in range(1, n + 1):
            key = (t, f"{ln:03d}")
            label = ("Built 1939 or earlier" if t == "b25034" and ln == n else "Built 1940 to 1949" if t == "b25034" and ln == n - 1
                     else seq.LABELS.get(key, "something").replace("{newest}", "Built 2005 or later"))
            rows.append(f'"ACSSF","{t.upper()}","0001","{ln}",".","",".","{label}",""')
        pos += n
    return "\n".join(rows)


def test_acs_2011_release_lookup_layout_and_moved_line():
    text = _lookup_2011()
    assert seq.newest_year(text) == 2005
    cells = seq._lookup_cells(text, 2011)
    start = cells["b25034"]["001"]
    assert cells["b25034"]["011"] == start + 9  # "built 1939 or earlier" found on line 10 by its label
    assert seq.requests({"fetch": {"vintage": 2011}})[0][0].endswith("2011/documentation/5_year/user_tools/Sequence_Number_and_Table_Number_Lookup.txt")
    assert seq.requests({"fetch": {"vintage": 2015}})[0][0].endswith("2015/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt")


def test_bps_place_regions():
    assert bpsp._region("42") == ("Northeast", "ne") and bpsp._region("53") == ("West", "we") and bpsp._region("48") == ("South", "so")


def test_newest_band_year_is_read_from_each_release():
    assert seq.newest_year(_lookup()) == 2014
    assert seq.newest_year(_lookup(newest="Built 2010 or later")) == 2010  # 2011–2014 releases
    assert seq._lookup_cells(_lookup(newest="Built 2010 or later"), 2013)["b25034"]["002"] > 0


def test_acs_sequence_clean_reads_logrecno_and_geoid_positions(tmp_path):
    import zipfile
    (tmp_path / seq.LOOKUP).write_text(_lookup(), encoding="latin-1")
    geo = ["ACSSF", "PA", "160", "00", "0000042"] + [""] * 43 + ["16000US4261000", "Pittsburgh city"]
    (tmp_path / "g20155pa.csv").write_text(",".join(geo) + "\n", encoding="latin-1")
    cells = seq._lookup_cells(_lookup(), 2015)
    ncol = max(c for t in cells.values() for k, c in t.items() if k != "_seq") + 1
    row = ["ACSSF", "2015e5", "pa", "000", "0001", "0000042"] + ["0"] * (ncol - 6)
    row[cells["b25001"]["001"]] = "154509"
    row[cells["b25024"]["002"]] = "68284"
    with zipfile.ZipFile(tmp_path / "20155pa0001000.zip", "w") as z:
        z.writestr("e20155pa0001000.txt", ",".join(row) + "\n")
    df = seq.clean(tmp_path, {"fetch": {"vintage": 2015, "states": ["42"]}})
    r = df.row(0, named=True)
    assert (r["geoid"], r["summary_level"], r["housing_units"], r["units_1_detached"]) == ("4261000", "160", 154509, 68284)
    assert r["built_2010_2019"] is None  # bands that change meaning by release are not read


def test_acs_sequence_refuses_an_unlabelled_column(monkeypatch):
    monkeypatch.setitem(seq.COLUMNS, "b25001", {"001": "housing_units", "002": "something_new"})
    with pytest.raises(ValueError, match="no expected label"):
        seq._lookup_cells(_lookup(), 2015)


def test_bps_place_matches_early_years_by_bps_id(tmp_path):
    head = "Survey,State,6-Digit,County,Census Place,FIPS Place,FIPS MCD,Pop,CSA,CBSA,Footnote,Central,Zip,Region,Division,Number of,Place,,1-unit\nDate,Code\n\n"
    early_head = "Survey,State,6-Digit,County,Place,MSA/,PMSA\nDate,Code\n\n"
    nums = lambda u: ",".join(str(x) for x in [1, u, 100, 0, 0, 0, 0, 0, 0, 0, 0, 0] * 2)
    (tmp_path / "ne2006a.txt").write_text(early_head + f"2006,42,538000,003,0070,9999,9999, ,15219,1,2,12,,Pittsburgh,{nums(5)}\n")
    (tmp_path / "ne2007a.txt").write_text(head + f"2007,42,538000,003,0070,61000 ,00000 ,300000 ,430,38300, ,1,15219,1,2,12,Pittsburgh,{nums(7)}\n")
    df = bpsp.clean(tmp_path, {"fetch": {"places": ["4261000"], "years": [2006, 2007]}})
    assert df.select("year", "units_total").rows() == [(2006, 5), (2007, 7)]


def test_prereg_refuses_uncommitted_changes(tmp_path, monkeypatch):
    cid = _case(tmp_path, monkeypatch, id="d")
    monkeypatch.setattr(R, "CASE_OUT", tmp_path / "out")
    monkeypatch.setattr(R, "ROOT", tmp_path)
    monkeypatch.setattr(R, "_git", lambda *a: " M model/src/baseline.ts" if a[0] == "status" else "")
    with pytest.raises(SystemExit, match="commit code"):
        R.prereg(cid)


def test_score_refuses_a_changed_case_file(tmp_path, monkeypatch):
    cid = _case(tmp_path, monkeypatch, id="e")
    out = tmp_path / "out" / "e"
    out.mkdir(parents=True)
    (out / "prereg.json").write_text(json.dumps({"case_file_sha256": "0" * 16, "forecast_80pct": {}}))
    monkeypatch.setattr(R, "CASE_OUT", tmp_path / "out")
    monkeypatch.setattr(R, "ROOT", tmp_path)
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: True)
    monkeypatch.setattr(R, "_git", lambda *a: "")
    with pytest.raises(SystemExit, match="case file changed"):
        R.score(cid)


def test_every_permit_geography_gets_a_county_type():
    import polars as pl
    from adapters.national import census_counties_2010 as co
    table = pl.DataFrame({"geoid": ["01001", "09110"], "housing_units": [22135.0, 5000.0], "land_sqmi": [594.4, 100.0], "basis": ["c", "r"]})
    years = {"01001": 26, "09110": 26, "41000": 26, "02201": 15, "43001": 1}
    out = co.cover(table, years)
    assert set(out["geoid"]) == set(years)  # statewide row, renumbered Alaska area and a short territory row all covered
    with pytest.raises(ValueError, match="no 2010 county type"):
        co.cover(table, years | {"06999": 26})  # an ordinary county with a full history and no row is an error


def test_county_types_table_uses_the_as_of_acs_where_it_exists():
    import polars as pl
    gaz = pl.DataFrame({"geoid": ["42003", "01001"], "housing_units": [583646.0, 22135.0], "land_sqmi": [730.1, 594.4], "basis": ["2010", "2010"]})
    acs = pl.DataFrame({"geoid": ["42003", "42", "4261000"], "summary_level": ["050", "040", "160"], "housing_units": [589681.0, 5.6e6, 154509.0]})
    land = pl.DataFrame({"geoid": ["42003"], "land_sqmi": [730.08]})
    t = R.county_types_table(gaz, acs, land)
    row = t.filter(pl.col("geoid") == "42003").row(0, named=True)
    assert (row["housing_units"], row["land_sqmi"], row["basis"]) == (589681.0, 730.08, "as-of ACS county")
    assert set(t["geoid"]) == {"42003", "01001"}  # states and places are not counties


def test_extract_scoring_years_quantities():
    run = {"score_years": {"years": [2018, 2019], "baseline": {"p50": 1},
                           "scenarios": {"adu_benchmark": {"increment_net": {"p50": 2}, "adu_permits_gross": {"p50": 3}}}}}
    f = {"geography": "state", "scenario": "adu_benchmark", "years": [2018, 2019]}
    assert R.extract(run, f | {"measure": "adu_gross"})["p50"] == 3
    assert R.extract(run, f | {"measure": "increment"})["p50"] == 2
    assert R.extract(run, f | {"measure": "baseline"})["p50"] == 1
    with pytest.raises(SystemExit):
        R.extract(run, f | {"measure": "adu_gross", "years": [2017, 2021]})  # run made for other years
    with pytest.raises(SystemExit):
        R.extract({}, {"geography": "state", "measure": "adu_gross", "scenario": "adu_benchmark"})  # gross needs years


def test_outcome_loader_refuses_while_sealed(monkeypatch):
    from pipeline import retrocast_outcomes as O
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: False)
    with pytest.raises(SystemExit, match="sealed"):
        O.ca_adu_permits({"id": "ca_adu_2017", "outcome": {"years": [2018, 2019]}})


def test_extract_rejects_unknown_measures_and_scenarios():
    run = {"score_years": {"years": [2018, 2019], "baseline": {"p50": 1},
                           "scenarios": {"adu_benchmark": {"increment_net": {"p50": 2}, "adu_permits_gross": {"p50": 3}, "adu_permits_gross_before_absorption": {"p50": 4}},
                                         "missing_middle_benchmark": {"increment_net": {"p50": 5}}}}}
    f = {"geography": "state", "years": [2018, 2019]}
    assert R.extract(run, f | {"measure": "adu_gross_before_absorption", "scenario": "adu_benchmark"})["p50"] == 4
    for bad in ({"measure": "with_reform", "scenario": "adu_benchmark"}, {"measure": "incremnt", "scenario": "adu_benchmark"},
                {"measure": "adu_gross", "scenario": "missing_middle_benchmark"}, {"measure": "increment", "scenario": "nope"}):
        with pytest.raises(SystemExit):
            R.extract(run, f | bad)


def test_all_types_total_is_scorable_after_e054_and_absent_runs_refuse():
    run = {"score_years": {"years": [2018, 2019], "baseline": {"p50": 1}, "scenarios": {"adu_all_types": {"adu_permits_gross": {"p50": 9}}}}}
    f = {"geography": "state", "measure": "adu_gross", "scenario": "adu_all_types", "years": [2018, 2019]}
    assert R.extract(run, f)["p50"] == 9
    with pytest.raises(SystemExit):  # an as-of run without the variant has no all-types entry
        R.extract({"score_years": {"years": [2018, 2019], "baseline": {"p50": 1}, "scenarios": {}}}, f)


def test_extract_city_2_4_quantity():
    run = {"place": {"structure_2_4": {"with_reform_five_year_total": {"p50": 7}}, "baseline": {"five_year_total": {"p50": 1}}, "scenarios": {}}}
    assert R.extract(run, {"geography": "place", "measure": "with_reform_2_4"})["p50"] == 7
    with pytest.raises(SystemExit):
        R.extract({"place": {"baseline": {}, "scenarios": {}}}, {"geography": "place", "measure": "with_reform_2_4"})


def test_extract_city_1_unit_quantities():
    """E-071: the city 1-unit series with the lot-size scenario (with-reform and its no-reform baseline)."""
    run = {"place": {"structure_1": {"with_reform_five_year_total": {"p50": 11}, "baseline_five_year_total": {"p50": 9}}, "baseline": {}, "scenarios": {}}}
    assert R.extract(run, {"geography": "place", "measure": "with_reform_1"})["p50"] == 11
    assert R.extract(run, {"geography": "place", "measure": "baseline_1"})["p50"] == 9
    with pytest.raises(SystemExit):
        R.extract({"place": {"structure_2_4": {}, "baseline": {}, "scenarios": {}}}, {"geography": "place", "measure": "with_reform_1"})


def test_place_structures_cover_2_4_and_1_unit():
    assert R.PLACE_STRUCTURES["2-4"][:2] == (("units_2", "units_34"), "place_2_4")  # Minneapolis's files keep their names
    assert R.PLACE_STRUCTURES["1"][:2] == (("units_1",), "place_1")


def test_1_unit_loader_refuses_sealed_regions_too(monkeypatch):
    from pipeline import retrocast_outcomes as O
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: True)
    monkeypatch.setattr(R, "sealed_places", lambda: [{"case_id": "other", "geoid": "3755000", "first_sealed_year": 2021}])
    case = {"id": "not_excepted", "outcome": {"years": [2020, 2024]}, "place": {"geoid": "4835000"}}
    with pytest.raises(SystemExit, match="sealed outcome years"):
        O.place_units_1(case)
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: False)
    with pytest.raises(SystemExit, match="sealed until"):
        O.place_units_1({**case, "outcome": {"years": [2014, 2018]}})


def test_1990s_bps_place_survey_dates(tmp_path):
    f = tmp_path / "mw1994a.txt"
    nums = ",".join(["1", "2", "100", "0", "0", "0", "0", "0", "0", "0", "0", "0"] * 2)
    f.write_text("Survey,State\nDate,Code\n\n" + f"9499,17,001000,095,9999,9999,2,3,12,12,Abingdon,{nums}\n")
    r = bpsp._rows(f)[0]
    assert (r["year"], r["state_fips"], r["bps_id"], r["place_name"], r["units_1"]) == (1994, "17", "001000", "Abingdon", 2)


def test_filtered_place_rows_keep_only_the_case_place():
    from pipeline import retrocast_outcomes as O
    head = "Survey,State,6-Digit,County,Census Place,FIPS Place,FIPS MCD,Pop,CSA,CBSA,Footnote,Central,Zip,Region,Division,Number of,Place,,1-unit\nDate,Code\n\n"
    row = lambda st, fips, name, u2, u34: f"2021,{st},000001,053,0070,{fips} ,00000 ,1 ,1,1, , ,1,2,4,12,{name}," + ",".join(str(x) for x in [1, 1, 1, 1, u2, 1, 1, u34, 1, 0, 0, 0] * 2)
    data = (head + "\n".join([row("27", "43000", "Minneapolis", 4, 9), row("26", "34000", "Grand Rapids", 99, 99), row("27", "58000", "St Paul", 7, 7)]) + "\n").encode("latin-1")
    rows = O._filtered_place_rows(data, "27", "43000")
    assert rows == [{"year": 2021, "units_1": 1, "units_2": 4, "units_34": 9}]


def test_loader_refuses_sealed_regions_without_an_exception(monkeypatch):
    from pipeline import retrocast_outcomes as O
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: True)
    monkeypatch.setattr(R, "sealed_places", lambda: [{"case_id": "other", "geoid": "2634000", "first_sealed_year": 2018}])
    case = {"id": "not_excepted", "outcome": {"years": [2020, 2024]}, "place": {"geoid": "2743000"}}
    with pytest.raises(SystemExit, match="sealed outcome years"):
        O.place_units_2_4(case)


# --- D-083: fresh cases must be able to fail --------------------------------------------------------------------
def _repo(tmp_path):
    repo = tmp_path / "frz"
    repo.mkdir()
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    (repo / "a").write_text("1")
    git("add", "a")
    git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qm", "one")
    return repo, git


def test_freeze_binding_needs_an_annotated_model_freeze_tag_on_the_commit(tmp_path):
    repo, git = _repo(tmp_path)
    head = git("rev-parse", "HEAD")
    assert R.freeze_tag_of(head, repo) is None
    git("tag", "model-freeze-light")  # lightweight: does not count
    assert R.freeze_tag_of(head, repo) is None
    git("-c", "user.name=t", "-c", "user.email=test", "tag", "-a", "other-tag", "-m", "x")  # wrong name
    assert R.freeze_tag_of(head, repo) is None
    git("-c", "user.name=t", "-c", "user.email=test", "tag", "-a", "model-freeze-2026-11-13", "-m", "freeze")
    assert R.freeze_tag_of(head, repo) == "model-freeze-2026-11-13"
    assert R.require_freeze(head[:10], repo) == "model-freeze-2026-11-13"
    (repo / "a").write_text("2")
    git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qam", "two")
    with pytest.raises(SystemExit, match="model-freeze"):
        R.require_freeze(git("rev-parse", "HEAD"), repo)  # a later commit is not the frozen model


def test_score_refuses_a_fresh_case_without_the_freeze_tag(tmp_path, monkeypatch):
    cid = _case(tmp_path, monkeypatch, id="f", label="fresh")
    out = tmp_path / "out" / "f"
    out.mkdir(parents=True)
    (out / "prereg.json").write_text(json.dumps({"label": "fresh", "case_file_sha256": R._case_sha(cid), "code_commit": "abc", "forecast_80pct": {}}))
    monkeypatch.setattr(R, "CASE_OUT", tmp_path / "out")
    monkeypatch.setattr(R, "ROOT", tmp_path)
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: True)
    monkeypatch.setattr(R, "_git", lambda *a: "")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))
    with pytest.raises(SystemExit, match="model-freeze"):
        R.score(cid)


def test_fresh_gate_needs_rule_benchmarks_freeze_exposure_and_timestamp_field(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "validation/retrocasts/c").mkdir(parents=True)
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
    git("init", "-q")
    monkeypatch.setattr(R, "ROOT", repo)
    monkeypatch.setattr(R, "CASE_OUT", repo / "validation/retrocasts")
    p = repo / "validation/retrocasts/c/prereg.json"
    base = {k: "x" for k in R.PREREG_KEYS} | {"case_id": "c", "label": "fresh", "forecast_80pct": {"p10": 1, "p50": 2, "p90": 3}}
    p.write_text(json.dumps(base))
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qm", "a")
    assert not R.may_load_outcomes("c")  # fresh without the D-083 fields
    ts = {"tag": "prereg/c", "ots_proof": "prereg.json.ots"}
    bench = {"no_reform_baseline_median": {"value": 2}, "last5_average_x_years": {"value": 3.5},
             "no_reform_baseline_distribution": {"quantiles": {"p10": 1, "p50": 2, "p90": 4}}}
    full = base | {"pass_fail_rule": {}, "freeze_tag": "model-freeze-x", "exposure": [], "external_timestamp": ts, "benchmarks": bench}

    def put(d, msg, proof=True):
        p.write_text(json.dumps(d))
        if proof:
            _fake_proof(p)
        git("add", ".")
        git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qam", msg)
        return R.may_load_outcomes("c")

    assert not put(full, "b")  # rule without its keys: refused before any outcome is loaded
    rule = {"abs_log_error_max": 0.69, "pit_range": [0.1, 0.9], "interval_score_80_better_than": ["no_reform_baseline_median", "last5_average_x_years"],
            "interval_score_80_better_than_distribution": ["no_reform_baseline_distribution"]}
    assert put(full | {"pass_fail_rule": rule}, "c")
    old_rule = {k: v for k, v in rule.items() if k != "interval_score_80_better_than_distribution"}
    assert not put(full | {"pass_fail_rule": old_rule}, "c2")  # the three-condition rule is no longer accepted
    assert not put(full | {"pass_fail_rule": rule, "benchmarks": {k: v for k, v in bench.items() if k != "last5_average_x_years"}}, "d")
    assert not put(full | {"pass_fail_rule": rule, "benchmarks": {k: v for k, v in bench.items() if k != "no_reform_baseline_distribution"}}, "e")
    assert not put(full | {"pass_fail_rule": rule, "external_timestamp": {"reference": None}}, "f")  # no tag / proof named
    assert put(full | {"pass_fail_rule": rule, "run_id": "y"}, "g")
    (p.parent / "prereg.json.ots").unlink()
    assert not R.may_load_outcomes("c")  # fresh: the OpenTimestamps proof must exist
    p.with_name("prereg.json.ots").write_bytes(R.OTS_MAGIC + b"\x01\x08" + bytes(32) + b"\x00")
    assert not R.may_load_outcomes("c")  # ...and commit to this file's SHA-256


def test_proper_scores_and_the_fresh_rule():
    q = {"p10": 100, "p50": 200, "p90": 400}
    assert R.interval_score(q, 250) == 300
    assert R.interval_score(q, 500) == 300 + 10 * 100
    assert R.pinball(q, 200) == {"p10": 10.0, "p50": 0.0, "p90": 20.0, "mean": 10.0}
    assert R.pit(q, 200) == pytest.approx(0.5) and R.pit(q, 100) == pytest.approx(0.1, abs=1e-9) and R.pit(q, 400) == pytest.approx(0.9, abs=1e-9)
    assert R.pit(q, 50) < 0.1 < R.pit(q, 150) < 0.5 < R.pit(q, 300) < 0.9 < R.pit(q, 800)
    fc = json.loads(R.FRESH.read_text())
    rule = fc["pass_fail_rule"]
    assert rule["interval_score_80_better_than_distribution"] == ["no_reform_baseline_distribution"]
    wide = {"no_reform_baseline_distribution": {"quantiles": {"p10": 20, "p50": 120, "p90": 900}}}
    bench = {"no_reform_baseline_median": {"value": 120}, "last5_average_x_years": {"value": 150}} | wide
    r = R.apply_fresh_rule(rule, q, bench, 230)
    assert r["verdict"] == "pass" and len(r["checks"]) == 4 and r["distribution_benchmark_interval_scores_80"] == {"no_reform_baseline_distribution": 880}
    assert R.apply_fresh_rule(rule, q, bench, 600)["verdict"] == "fail"  # outside the range, log error > ln 2
    near = {"no_reform_baseline_median": {"value": 245}, "last5_average_x_years": {"value": 150}} | wide
    r = R.apply_fresh_rule(rule, q, near, 250)  # a point benchmark this close beats the range
    assert r["verdict"] == "fail" and not r["checks"]["interval_score_beats_both_benchmarks"]
    tight = bench | {"no_reform_baseline_distribution": {"quantiles": {"p10": 150, "p50": 200, "p90": 300}}}
    r = R.apply_fresh_rule(rule, q, tight, 230)  # the no-reform range scores 150 < the model's 300: fails condition 4 only
    assert r["verdict"] == "fail" and [k for k, v in r["checks"].items() if not v] == ["interval_score_beats_no_reform_distribution"]
    with pytest.raises(SystemExit, match="missing"):
        R.apply_fresh_rule(rule, q, {k: v for k, v in bench.items() if k != "no_reform_baseline_distribution"}, 230)
    with pytest.raises(SystemExit, match="distribution"):
        R.apply_fresh_rule({k: v for k, v in rule.items() if k != "interval_score_80_better_than_distribution"}, q, bench, 230)


def test_minneapolis_would_fail_the_fourth_condition_illustration_only():
    """D-083 amendment: tuning case Minneapolis (calibration card) beats both point benchmarks but not its own
    no-reform baseline range: 1,186 vs 940. Illustration only; Minneapolis is not a fresh case."""
    card = next(c for c in json.loads((R.ROOT / "validation/calibration_card.json").read_text())["retrocasts"] if c["case"] == "mpls_2040_2019")
    y, base = card["actual"], {"p10": 22, "p50": 111, "p90": 962}  # the comparator's quantiles as recorded on the card
    bench = {"no_reform_baseline_median": {"value": 111}, "last5_average_x_years": {"value": card["no_reform_comparator"]["last5_average_x_years"]["value"]},
             "no_reform_baseline_distribution": {"quantiles": base}}
    r = R.apply_fresh_rule(json.loads(R.FRESH.read_text())["pass_fail_rule"], card["forecast_80pct"], bench, y)
    assert r["interval_score_80"] == 1186 and r["distribution_benchmark_interval_scores_80"]["no_reform_baseline_distribution"] == 940
    assert r["checks"]["interval_score_beats_both_benchmarks"] and not r["checks"]["interval_score_beats_no_reform_distribution"]
    assert r["verdict"] == "fail"


# --- External timestamp (D-083 amendment): temporary repos, the ots client mocked (no network, R17) -----------------
@pytest.fixture(autouse=True)
def _no_real_ots_client(monkeypatch):
    """Safety net: no test may run the real OpenTimestamps client (it contacts public servers); tests that need it
    replace R._ots with _fake_ots."""
    def refuse(*a, **k):
        raise AssertionError("the real ots client must not run in tests")
    monkeypatch.setattr(R, "_ots", refuse)


def _fake_proof(target, pending=True):
    """A minimal detached .ots proof: header, SHA-256 op, the target's digest, then a stand-in body."""
    import hashlib
    target.with_name(target.name + ".ots").write_bytes(R.OTS_MAGIC + b"\x01\x08" + hashlib.sha256(target.read_bytes()).digest() + b"\x00stub")


def _fake_ots(calls, verify="pending"):
    """Stand-in for R._ots: `stamp` writes a proof; `verify`/`info` answer as a pending, attested or verified proof."""
    def run(*args, cwd):
        calls.append(args)
        cmd, name = args[0], args[-1]
        if cmd == "stamp":
            _fake_proof(Path(cwd) / name)
            return subprocess.CompletedProcess(args, 0, "", "Submitting to remote calendar")
        if verify == "missing_client":
            return subprocess.CompletedProcess(args, 127, "", "not runnable")
        if verify == "broken_client":  # uvx present but the client cannot be fetched or crashes
            return subprocess.CompletedProcess(args, 1, "", "error: failed to fetch")
        if cmd == "verify":
            ok = verify == "verified"
            return subprocess.CompletedProcess(args, 0 if ok else 1, "", "Success! Bitcoin block 900000 attests existence as of 2026-10-17 UTC" if ok
                                               else "Pending confirmation in Bitcoin blockchain")
        if cmd == "info":
            att = "verify BitcoinBlockHeaderAttestation(900000)" if verify in ("verified", "attested") else "verify PendingAttestation('https://a.pool.opentimestamps.org')"
            return subprocess.CompletedProcess(args, 0, f"File sha256 hash: x\n{att}\n", "")
        return subprocess.CompletedProcess(args, 0, "", "")
    return run


def _pushed_prereg(tmp_path, monkeypatch, case_id="c"):
    """A temporary repo with prereg.json committed and pushed to a local bare remote; no global or system git config."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "no-global-config"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k, v in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "test"), ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "test")):
        monkeypatch.setenv(k, v)
    remote, repo = tmp_path / "remote.git", tmp_path / "repo"
    git = lambda *a, cwd=repo: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    (repo / f"validation/retrocasts/{case_id}").mkdir(parents=True)
    git("init", "-q")
    git("remote", "add", "origin", str(remote))
    p = repo / f"validation/retrocasts/{case_id}/prereg.json"
    p.write_text(json.dumps({"case_id": case_id, "label": "fresh"}))
    git("add", ".")
    git("commit", "-qm", "prereg")
    git("push", "-q", "origin", "HEAD:refs/heads/main")
    git("fetch", "-q", "origin")
    monkeypatch.setattr(R, "ROOT", repo)
    monkeypatch.setattr(R, "CASE_OUT", repo / "validation/retrocasts")
    return repo, remote, git, p


def test_ots_digest_reads_the_proof_header(tmp_path):
    t = tmp_path / "prereg.json"
    t.write_text("{}")
    assert R.ots_digest(tmp_path / "prereg.json.ots") is None
    _fake_proof(t)
    import hashlib
    assert R.ots_digest(tmp_path / "prereg.json.ots") == hashlib.sha256(b"{}").hexdigest()
    (tmp_path / "prereg.json.ots").write_bytes(b"not a proof")
    assert R.ots_digest(tmp_path / "prereg.json.ots") is None


def test_timestamp_refuses_an_unpushed_prereg(tmp_path, monkeypatch):
    repo, remote, git, p = _pushed_prereg(tmp_path, monkeypatch)
    p.write_text(json.dumps({"case_id": "c", "edited": True}))
    git("commit", "-qam", "local only")
    calls = []
    monkeypatch.setattr(R, "_ots", _fake_ots(calls))
    with pytest.raises(SystemExit, match="push the pre-registration"):
        R.timestamp("c")
    assert calls == []


def test_timestamp_without_a_signing_key_makes_an_unsigned_annotated_tag_and_a_proof(tmp_path, monkeypatch, capsys):
    repo, remote, git, p = _pushed_prereg(tmp_path, monkeypatch)
    calls = []
    monkeypatch.setattr(R, "_ots", _fake_ots(calls))
    assert not R.signing_key_configured(repo)
    R.timestamp("c")
    assert "UNSIGNED" in capsys.readouterr().err
    commit = git("rev-parse", "HEAD")
    assert git("cat-file", "-t", "refs/tags/prereg/c") == "tag" and git("rev-parse", "prereg/c^{commit}") == commit
    assert git("rev-parse", "refs/tags/prereg/c", cwd=remote) == git("rev-parse", "refs/tags/prereg/c")  # pushed
    import hashlib
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    assert sha in git("cat-file", "tag", "prereg/c")  # the tag message carries the file's digest
    assert calls == [("stamp", "prereg.json")]
    assert R.ots_digest(p.with_name("prereg.json.ots")) == sha
    rec = json.loads(p.with_name(R.TIMESTAMP_RECORD).read_text())
    assert rec["tag"]["signature"] == "unsigned" and rec["tag"]["signature_verifies"] is None and rec["prereg_sha256"] == sha
    assert rec["ots"]["status_at_creation"] == "pending" and "timestamp-verify c" in rec["ots"]["upgrade_and_verify"]
    R.timestamp("c")  # re-running reuses the tag and the matching proof: no second stamp
    assert calls == [("stamp", "prereg.json")]


def test_timestamp_signs_the_tag_when_a_key_is_configured(tmp_path, monkeypatch):
    repo, remote, git, p = _pushed_prereg(tmp_path, monkeypatch)
    monkeypatch.setattr(R, "_ots", _fake_ots([]))
    monkeypatch.setattr(R, "signing_key_configured", lambda root=None: True)
    issued, real = [], R._run

    def run(cmd, cwd):  # no key exists here: record the signing command, then make the tag unsigned
        if cmd[:2] == ["git", "tag"]:
            issued.append(cmd[2])
            cmd = [*cmd[:2], "-a", *cmd[3:]]
        return real(cmd, cwd)
    monkeypatch.setattr(R, "_run", run)
    R.timestamp("c")
    assert issued == ["-s"]


def test_tag_state_reports_signature_and_verification(monkeypatch):
    def fake(verify_rc):
        def run(cmd, cwd):
            if cmd[1:3] == ["cat-file", "-t"]:
                return subprocess.CompletedProcess(cmd, 0, "tag\n", "")
            if cmd[1] == "rev-parse":
                return subprocess.CompletedProcess(cmd, 0, "abc123\n", "")
            if cmd[1:3] == ["cat-file", "tag"]:
                return subprocess.CompletedProcess(cmd, 0, "object abc\n\nmsg\n-----BEGIN SSH SIGNATURE-----\nx\n-----END SSH SIGNATURE-----\n", "")
            if cmd[1] == "verify-tag":
                return subprocess.CompletedProcess(cmd, verify_rc, "", "Good signature" if verify_rc == 0 else "no allowed signers")
            return subprocess.CompletedProcess(cmd, 1, "", "")
        return run
    monkeypatch.setattr(R, "_run", fake(0))
    s = R.tag_state("prereg/c", Path("."))
    assert s["signature"] == "signed" and s["signature_verifies"] is True and s["commit"] == "abc123"
    monkeypatch.setattr(R, "_run", fake(1))
    assert R.tag_state("prereg/c", Path("."))["signature_verifies"] is False


@pytest.mark.parametrize("mode,status", [("pending", "pending"), ("attested", "bitcoin_attested_unchecked"), ("verified", "verified"),
                                         ("missing_client", "client_unavailable"), ("broken_client", "client_unavailable")])
def test_ots_state_statuses_and_the_committed_proof_is_untouched(tmp_path, monkeypatch, mode, status):
    t = tmp_path / "prereg.json"
    t.write_text("{}")
    assert R.ots_state(t)["status"] == "missing"
    _fake_proof(t)
    before = (tmp_path / "prereg.json.ots").read_bytes()
    calls = []
    monkeypatch.setattr(R, "_ots", _fake_ots(calls, verify=mode))
    assert R.ots_state(t, upgrade=True)["status"] == status
    assert calls[0][0] == "upgrade" and all(Path(c[-1]).name == "prereg.json.ots" for c in calls)
    assert (tmp_path / "prereg.json.ots").read_bytes() == before  # upgraded only in a temporary copy
    t.write_text('{"changed": 1}')
    assert R.ots_state(t)["status"] == "mismatch"


def test_score_timestamp_check_for_fresh_cases(tmp_path, monkeypatch):
    repo, remote, git, p = _pushed_prereg(tmp_path, monkeypatch)
    commit = git("rev-parse", "HEAD")
    monkeypatch.setattr(R, "_ots", _fake_ots([]))
    assert R.timestamp_check("c", commit, required=False) is None  # tuning cases: nothing to record, nothing required
    with pytest.raises(SystemExit, match="prereg/c"):
        R.timestamp_check("c", commit, required=True)  # no tag
    git("tag", "-a", "-m", "x", "prereg/c", commit)
    with pytest.raises(SystemExit, match="prereg.json.ots"):
        R.timestamp_check("c", commit, required=True)  # tag, but no proof
    _fake_proof(p)
    with pytest.raises(SystemExit, match="commit"):
        R.timestamp_check("c", commit, required=True)  # proof on disk only
    git("add", ".")
    git("commit", "-qm", "proof")
    with pytest.raises(SystemExit, match="push"):
        R.timestamp_check("c", commit, required=True)  # committed, not pushed
    git("push", "-q", "origin", "HEAD:refs/heads/main")
    git("fetch", "-q", "origin")
    with pytest.raises(SystemExit, match="pending as committed"):
        R.timestamp_check("c", commit, required=True)  # D-229: a pending proof is not final; the upgrade step comes first
    monkeypatch.setattr(R, "_ots", _fake_ots([], verify="attested"))  # the committed proof now carries a Bitcoin attestation
    ext = R.timestamp_check("c", commit, required=True)
    assert ext["ots"]["committed_status"] == "bitcoin_attested_unchecked" and ext["tag"]["signature"] == "unsigned"  # unsigned: allowed, recorded
    git("tag", "-d", "prereg/c")
    git("tag", "-a", "-m", "x", "prereg/c", git("commit", "--allow-empty", "-qm", "later") or git("rev-parse", "HEAD"))
    with pytest.raises(SystemExit, match="prereg/c"):
        R.timestamp_check("c", commit, required=True)  # a tag on another commit does not count


def test_score_refuses_a_fresh_case_without_its_timestamp_before_loading_outcomes(tmp_path, monkeypatch):
    repo, remote, git, p = _pushed_prereg(tmp_path, monkeypatch, case_id="f")
    cases = tmp_path / "cases"
    cases.mkdir()
    (cases / "f.json").write_text(json.dumps({"id": "f", "label": "fresh", "outcome": {"loader": "nowhere:never"}}))
    monkeypatch.setattr(R, "CASES", cases)
    monkeypatch.setattr(R, "load_case", lambda c: json.loads((cases / "f.json").read_text()))
    p.write_text(json.dumps({"case_id": "f", "label": "fresh", "case_file_sha256": R._case_sha("f"), "code_commit": "HEAD", "forecast_80pct": {"p10": 1, "p50": 2, "p90": 3}}))
    git("commit", "-qam", "prereg")
    git("push", "-q", "origin", "HEAD:refs/heads/main")
    git("fetch", "-q", "origin")
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: True)
    monkeypatch.setattr(R, "require_freeze", lambda c, root=None: "model-freeze-x")
    monkeypatch.setattr(R, "_ots", _fake_ots([]))
    monkeypatch.setattr(R.importlib, "import_module", lambda m: (_ for _ in ()).throw(AssertionError("outcome loader reached")))
    with pytest.raises(SystemExit, match="prereg/f"):
        R.score("f")


def test_extract_county_weights_for_town_cases():
    # D-101: towns scored as weighted shares of their counties' gross ADUs over the scoring years.
    w = {"33011": 0.1, "33015": 0.2}
    run = {"score_years": {"years": [2018, 2019], "scenarios": {"adu_benchmark": {
        "adu_permits_gross": {"p10": 1, "p50": 9, "p90": 99},
        "adu_permits_gross_weighted": {"p10": 1, "p50": 2, "p90": 4, "weights": dict(w)}}}}}
    f = {"geography": "county_weights", "measure": "adu_gross", "scenario": "adu_benchmark", "years": [2018, 2019], "weights": w}
    assert R.extract(run, f) == {"p10": 1, "p50": 2, "p90": 4}
    with pytest.raises(SystemExit):
        R.extract(run, f | {"weights": {"33011": 0.1, "33015": 0.3}})  # run made with other weights
    with pytest.raises(SystemExit):
        R.extract(run, f | {"measure": "increment"})  # weighted gross only
    with pytest.raises(SystemExit):
        R.extract(run, f | {"geography": "state"})  # weights belong to the county_weights geography
    no_w = {"score_years": {"years": [2018, 2019], "scenarios": {"adu_benchmark": {"adu_permits_gross": {"p50": 9}}}}}
    with pytest.raises(SystemExit):
        R.extract(no_w, f)  # run made without --score-weights


def test_nh_town_loader_gated_and_totals_only(monkeypatch, tmp_path):
    from pipeline import retrocast_outcomes as O
    case = {"id": "nh_adu_2017", "reform_date": "2017-06-01",
            "outcome": {"years": [2018, 2019], "towns": ["A", "B"], "measure": "permits_issued"}}
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: False)
    with pytest.raises(SystemExit, match="sealed"):
        O.nh_adu_town_permits(case)
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: True)
    rows = ["state,town,county,year,adu_count,measure", "NH,A,X,2016,1,permits_issued", "NH,B,Y,2016,2,permits_issued",
            "NH,A,X,2018,3,permits_issued", "NH,B,Y,2018,4,permits_issued", "NH,A,X,2019,5,permits_issued",
            "NH,B,Y,2019,6,permits_issued", "NH,A,X,2019,99,completed", "NH,C,Z,2019,99,permits_issued"]
    (tmp_path / "nh_towns_se.csv").write_text("\n".join(rows) + "\n")
    monkeypatch.setenv("GLASSBOX_ADU_TRANSFER_DIR", str(tmp_path))
    r = O.nh_adu_town_permits(case)
    assert (r["value"], r["by_year_over_towns"], r["no_reform_comparator"]["value"]) == (18, {2018: 7, 2019: 11}, 6)
    (tmp_path / "nh_towns_se.csv").write_text("\n".join(rows[:-3]) + "\n")  # B 2019 missing: no imputation
    with pytest.raises(SystemExit, match="missing"):
        O.nh_adu_town_permits(case)


def test_timestamp_verify_records_the_upgrade_step(tmp_path, monkeypatch):
    """D-229: the record keeps 'pending' from creation and gains the upgrade step's status; scoring reads the proof."""
    case = tmp_path / "c"
    case.mkdir()
    p = case / "prereg.json"
    p.write_text("{}")
    _fake_proof(p)
    (case / R.TIMESTAMP_RECORD).write_text(json.dumps({"ots": {"status_at_creation": "pending"}}))
    monkeypatch.setattr(R, "CASE_OUT", tmp_path)
    monkeypatch.setattr(R, "tag_state", lambda *a, **k: {"exists": False})
    monkeypatch.setattr(R, "_ots", _fake_ots([], verify="attested"))
    R.timestamp_verify("c")
    rec = json.loads((case / R.TIMESTAMP_RECORD).read_text())
    assert rec["ots"]["status_at_creation"] == "pending" and rec["ots"]["upgrade"]["status"] == "bitcoin_attested_unchecked"


# --- D-275 (A3): the fresh-case run without the ADU component ---------------------------------------------------------
def test_run_command_adds_the_no_adu_option_only_for_a_fresh_case_with_a_truncated_adu_table():
    tmp_path = R.ROOT / "outputs/tests/no_adu_cmd"
    tmp_path.mkdir(parents=True, exist_ok=True)

    def cmd(label, status):
        (tmp_path / "asof_manifest.json").write_text(json.dumps({"tables": {"ca_adu_county_year": {"status": status}}}))
        case = {"id": "raleigh_missing_middle_2021", "label": label, "state": "37", "as_of_date": "2020-12-31", "horizon_start_year": 2021, "forecast": {"geography": "state", "measure": "baseline"}}
        return R.run_command(case, tmp_path, R.ROOT / "outputs/x", R.CASE_OUT / "x")
    assert "--fresh-without-adu" in cmd("fresh", "truncated_current")
    assert "--fresh-without-adu" not in cmd("fresh", "real_time")
    assert "--fresh-without-adu" not in cmd("tuning", "truncated_current")


def test_the_no_adu_option_changes_no_scored_2_4_unit_total():
    """On a tuning case whose outcomes are open (Minneapolis, place 2-4 unit structure): the same as-of run with and
    without the ADU component gives byte-identical scored blocks (place.structure_2_4) and every other scenario;
    only the ADU outputs move (to zero), and the run is stamped. Fresh cases are never run here."""
    import subprocess
    case_id = "mpls_2040_2019"
    data = R.ROOT / "data/asof" / case_id
    if not (data / "asof_manifest.json").exists():
        pytest.skip("Minneapolis as-of folder not built (make data)")
    out = R.ROOT / "outputs/tests/no_adu"
    base = ["node", "cli/run.ts", "--state", "27", "--as-of", "2019-11-07", "--data-dir", str(data.relative_to(R.ROOT)),
            "--refit", f"validation/retrocasts/{case_id}", "--sensitivity", "skip", "--set", "horizon_start_year=2020",
            "--place", "2743000", "--place-county", "27053", "--place-structure", "2-4", "--set", "middle_max_units=3",
            "--draws", "200", "--override-settings", "no-ADU equivalence test (D-275)"]
    runs = {}
    for name, extra, env in (("with", [], {}), ("without", ["--fresh-without-adu"], {"GLASSBOX_NO_ADU_EQUIVALENCE_TEST": case_id})):
        p = subprocess.run([*base, *extra, "--out-dir", str((out / name).relative_to(R.ROOT))], cwd=R.ROOT, capture_output=True, text=True,
                           env={**os.environ, **env})
        assert p.returncode == 0, p.stderr[-500:]
        runs[name] = json.loads((out / name / "run_27.json").read_text())
    a, b = runs["with"], runs["without"]
    assert a["place"]["structure_2_4"] == b["place"]["structure_2_4"]  # the scored with-reform 2-4 unit total and its parts
    assert {k: v for k, v in a["place"]["scenarios"].items() if k != "adu_benchmark"} == {k: v for k, v in b["place"]["scenarios"].items() if k != "adu_benchmark"}
    sa, sb = ({s["scenario"]: s for s in r["scenarios"]} for r in (a, b))
    assert {k: v for k, v in sa.items() if not k.startswith("adu")} == {k: v for k, v in sb.items() if not k.startswith("adu")}
    assert sb["adu_benchmark"]["increment_vs_baseline"]["five_year_total"]["p90"] == 0
    assert b["as_of"]["adu_component"]["status"] == "omitted" and "equivalence_test" in b["as_of"]["adu_component"]
    assert "adu_component" not in a["as_of"] and "--fresh-without-adu" in b["reproduce"]["command"] and a["run_id"] != b["run_id"]
    assert sb["adu_benchmark"]["omitted"].startswith("omitted") and "omitted" not in sa["adu_benchmark"]
    assert b["place"]["scenarios"]["adu_benchmark"]["omitted"] and "not read" in b["as_of"]["tables_not_real_time"]["ca_adu_county_year"]


def test_the_no_adu_option_refuses_outside_its_one_use():
    import subprocess
    p = subprocess.run(["node", "cli/run.ts", "--state", "42", "--fresh-without-adu", "--sensitivity", "skip"], cwd=R.ROOT, capture_output=True, text=True)
    assert p.returncode != 0 and "only for an as-of retrocast run" in p.stderr
