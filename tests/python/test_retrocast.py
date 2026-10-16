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
    assert rows == [{"year": 2021, "units_2": 4, "units_34": 9}]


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
    full = base | {"pass_fail_rule": {}, "freeze_tag": "model-freeze-x", "exposure": [], "external_timestamp": {"reference": None},
                   "benchmarks": {"no_reform_baseline_median": {"value": 2}, "last5_average_x_years": {"value": 3.5}}}
    p.write_text(json.dumps(full))
    git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qam", "b")
    assert not R.may_load_outcomes("c")  # rule without its keys: refused before any outcome is loaded
    rule = {"abs_log_error_max": 0.69, "pit_range": [0.1, 0.9], "interval_score_80_better_than": ["no_reform_baseline_median", "last5_average_x_years"]}
    p.write_text(json.dumps(full | {"pass_fail_rule": rule}))
    git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qam", "c")
    assert R.may_load_outcomes("c")
    p.write_text(json.dumps(full | {"pass_fail_rule": rule, "benchmarks": {"no_reform_baseline_median": {"value": 2}}}))
    git("-c", "user.name=t", "-c", "user.email=test", "commit", "-qam", "d")
    assert not R.may_load_outcomes("c")  # a benchmark the rule names is missing


def test_proper_scores_and_the_fresh_rule():
    q = {"p10": 100, "p50": 200, "p90": 400}
    assert R.interval_score(q, 250) == 300
    assert R.interval_score(q, 500) == 300 + 10 * 100
    assert R.pinball(q, 200) == {"p10": 10.0, "p50": 0.0, "p90": 20.0, "mean": 10.0}
    assert R.pit(q, 200) == pytest.approx(0.5) and R.pit(q, 100) == pytest.approx(0.1, abs=1e-9) and R.pit(q, 400) == pytest.approx(0.9, abs=1e-9)
    assert R.pit(q, 50) < 0.1 < R.pit(q, 150) < 0.5 < R.pit(q, 300) < 0.9 < R.pit(q, 800)
    fc = json.loads(R.FRESH.read_text())
    rule = fc["pass_fail_rule"]
    bench = {"no_reform_baseline_median": {"value": 120}, "last5_average_x_years": {"value": 150}}
    assert R.apply_fresh_rule(rule, q, bench, 230)["verdict"] == "pass"
    assert R.apply_fresh_rule(rule, q, bench, 600)["verdict"] == "fail"  # outside the range, log error > ln 2
    near = {"no_reform_baseline_median": {"value": 245}, "last5_average_x_years": {"value": 150}}
    r = R.apply_fresh_rule(rule, q, near, 250)  # a point benchmark this close beats the range
    assert r["verdict"] == "fail" and not r["checks"]["interval_score_beats_both_benchmarks"]
