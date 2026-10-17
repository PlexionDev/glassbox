"""D-102: two TUNING cases read BPS region place files that also hold sealed places, without reading those rows.

Every fake region file below carries the sealed places' rows in their sealed years with poison in every measure: a
non-numeric string (parsing it would raise) or a numeric value that differs between runs. No output may change with
the poison, sealed rows are only counted, sealed-year files never reach disk, and a case outside the list refuses.
"""

import json

import polars as pl
import pytest

from adapters.national import census_bps_place as bp
from pipeline import effect_estimation as E
from pipeline import retrocast as R
from pipeline import retrocast_outcomes as O

SEALS = [
    {"case_id": "spokane_x", "geoid": "5367000", "first_sealed_year": 2022},
    {"case_id": "montana_a", "state": "30", "first_sealed_year": 2024},
    {"case_id": "montana_b", "state": "30", "first_sealed_year": 2024},
    {"case_id": "raleigh_x", "geoid": "3755000", "first_sealed_year": 2021},
]
HEAD = ("Survey,State,6-Digit,County,Census Place,FIPS Place,FIPS MCD,Pop,CSA,CBSA,Footnote,Central,Zip,Region,Division,"
        "Number of,Place,,1-unit\nDate,Code\n\n")
HEAD_1990S = "Survey,State,6-Digit,County,Census Place,FIPS MCD,Pop,CSA,CBSA,Footnote,Central,Zip,Region,Division,Number of,Place,,1-unit\nDate,Code\n\n"


def _row(y, st, bid, fips, name, u2, u34, poison=None):
    vals = [1, 1, 1, 1, u2, 1, 1, u34, 1, 0, 0, 0] * 2
    m = ",".join([poison] * 24 if poison is not None else [str(x) for x in vals])
    pre = f"{y},{st},{bid},053,0070,{fips} ,00000 ,1 ,1,1, , ,1,2,4,12" if fips is not None else f"{y},{st},{bid},053,0070,00000 ,1 ,1,1, , ,1,2,4,12"
    return f"{pre},{'POISONNAME' if poison is not None else name},{m}"  # the name column is poisoned too


def _file(y, places, poison):
    """One region file: `places` = [(state, bps_id, fips, name, sealed_from or None)]; sealed rows carry `poison`."""
    fips_col = y >= 2007
    rows = []
    for st, bid, fips, name, sealed_from in places:
        p = poison if sealed_from is not None and y >= sealed_from else None
        rows.append(_row(y, st, bid, fips if fips_col else None, name, 10 + y % 7 + len(name), 12 + y % 5, p))
    return ((HEAD if fips_col else HEAD_1990S) + "\n".join(rows) + "\n").encode("latin-1")


SOUTH = [("48", "000100", "05000", "Austin", None), ("37", "000200", "55000", "Raleigh", 2021),
         ("48", "000300", "19000", "Dallas", None), ("48", "000400", "35000", "Houston", None),
         ("37", "000200", "", "Raleigh part", 2021)]  # a Raleigh row without its FIPS code: caught by its BPS ID
WEST = [("41", "000100", "59000", "Portland", None), ("53", "000200", "67000", "Spokane", 2022),
        ("30", "000300", "06550", "Billings", 2024), ("41", "000400", "64900", "Salem", None)]


def _region_of(url):
    return "so" if "South" in url else "we"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Fake fresh_cases.json, fake downloads (in memory and to the per-case cache), outputs in tmp."""
    fresh = tmp_path / "fresh_cases.json"
    fresh.write_text(json.dumps({"sealed_places": SEALS}))
    monkeypatch.setattr(R, "FRESH", fresh)
    monkeypatch.setattr(R, "CASE_OUT", tmp_path / "validation")
    monkeypatch.setattr(R, "RAW_ROOT", tmp_path / "raw")
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: False)  # every seal active
    state = {"poison": "POISON", "memory": [], "disk": []}

    def content(url):
        name = url.rsplit("/", 1)[1]
        y = int(name[2:6])
        return _file(y, SOUTH if _region_of(url) == "so" else WEST, state["poison"])

    def fetch_bytes(url):
        state["memory"].append(url)
        return content(url)

    def download(url, dest):
        state["disk"].append(url)
        dest.write_bytes(content(url))
        return {"url": url, "bytes": dest.stat().st_size, "sha256": "x"}

    monkeypatch.setattr(R, "_fetch_bytes", fetch_bytes)
    monkeypatch.setattr(O, "_fetch_bytes", fetch_bytes)
    monkeypatch.setattr(R, "download", download)
    return state


def _wipe_cache(tmp_path):
    import shutil
    shutil.rmtree(tmp_path / "raw", ignore_errors=True)


def _poison_runs(tmp_path, world, fn):
    out = []
    for p in ("POISON", "987654", "123"):
        _wipe_cache(tmp_path)
        world["poison"] = p
        out.append(fn())
    return out


def test_parse_drops_sealed_rows_from_their_identifiers_only():
    data = _file(2022, SOUTH, "POISON").decode("latin-1").splitlines(keepends=True)
    dropped: dict = {}
    drop = R._seal_drop([{"case_id": "raleigh_x", "state": "37", "fips_place": "55000", "from": 2021}])
    rows = bp.parse_rows(data, drop, dropped)  # int("POISON") would raise if a sealed row were parsed
    assert {r["place_name"] for r in rows} == {"Austin", "Dallas", "Houston"}  # no POISONNAME
    assert dropped == {"raleigh_x": 2}  # Raleigh's row and its FIPS-less row (same BPS ID in the same file)
    with pytest.raises(ValueError):  # a sealed row without its own identifiers is never guessed at
        bp.parse_rows(_file(1995, SOUTH, None).decode("latin-1").splitlines(keepends=True), drop, {})


def test_a_case_outside_the_list_refuses(world, tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="not allowed"):
        R.region_place_rows("houston_lot_size_2013", ("South", "so"), [2022], cache_key="k", purpose="t")
    case = {"id": "other_case", "place": {"geoid": "4805000"}, "outcome": {"years": [2024, 2025]}}
    with pytest.raises(SystemExit, match="pre-register that case first"):
        R._place_table(case, ("South", "so"), 2022, {"fetch": {"places": ["4805000"], "years": [2000, 2022]}})
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: True)
    with pytest.raises(SystemExit, match="sealed outcome years"):
        O.place_units_2_4(case)
    assert world["memory"] == [] and world["disk"] == []  # nothing fetched before refusing


def test_austin_build_poison_never_changes_the_place_table(world, tmp_path):
    case = {"id": "austin_home_2023", "place": {"geoid": "4805000"}}
    src = {"fetch": {"places": ["4805000"], "years": [2000, 2022]}}
    runs = _poison_runs(tmp_path, world, lambda: R._place_table(case, ("South", "so"), 2022, src))
    dfs = [r[0] for r in runs]
    assert all(d.equals(dfs[0]) for d in dfs) and set(dfs[0]["geoid"]) == {"4805000"} and dfs[0].height == 23
    files = runs[0][1]
    mem = [f for f in files if f["storage"].startswith("memory")]
    assert [f["year"] for f in mem] == [2021, 2022] and all(f["sealed_rows_dropped"] == {"raleigh_x": 2} for f in mem)
    assert "D-102" in runs[0][2]
    # Sealed-year files never reach disk; earlier years go through the per-case cache as before.
    on_disk = sorted(p.name for p in (tmp_path / "raw/bps_place_austin_home_2023").iterdir())
    assert "so2021a.txt" not in on_disk and "so2022a.txt" not in on_disk and len(on_disk) == 21
    log = [json.loads(x) for x in (tmp_path / "validation/austin_home_2023" / R.SEALED_ROW_LOG).read_text().splitlines()]
    assert len(log) == 3 and all(e["decision"] == "D-102" and e["purpose"].startswith("as-of build") for e in log)
    assert "POISON" not in json.dumps(log) and "987654" not in json.dumps(log)
    assert "POISON" not in str(dfs[0].to_dicts())


def test_austin_refit_pool_poison_never_changes_and_leaves_out_sealed_and_own_city(world, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "PLACE_MIN_MEAN", 10)
    case = {"id": "austin_home_2023", "place": {"geoid": "4805000"}}
    runs = _poison_runs(tmp_path, world, lambda: R.place_2_4_pool(case, 2022))
    pools = [r[1].sort("geoid", "year") for r in runs]
    assert all(p.equals(pools[0]) for p in pools)
    assert set(pools[0]["geoid"]) == {"48000300", "48000400"}  # Dallas and Houston only: not Austin, not Raleigh
    assert pools[0].filter(pl.col("year") >= 2021).height == 4
    assert "POISON" not in str(pools[0].to_dicts())


def test_scoring_reads_only_the_case_place_and_poison_never_changes_it(world, tmp_path, monkeypatch):
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: True)
    for cid, geoid, years in (("austin_home_2023", "4805000", [2024, 2025]), ("portland_rip_2020", "4159000", [2021, 2025])):
        case = {"id": cid, "outcome": {"years": years}, "place": {"geoid": geoid}}
        runs = _poison_runs(tmp_path, world, lambda: O.place_units_2_4(case))
        assert all(r["value"] == runs[0]["value"] and r["by_year"] == runs[0]["by_year"] for r in runs)
        assert runs[0]["sealing_exception"].startswith("D-102")
    log = (tmp_path / "validation/portland_rip_2020" / R.SEALED_ROW_LOG).read_text().splitlines()
    assert len(log) == 3 and json.loads(log[0])["purpose"].startswith("score")


def test_portland_donors_keep_every_row_but_sealed_place_years(world, tmp_path):
    runs = _poison_runs(tmp_path, world, lambda: E.region_donor_series("portland_rip_2020", ("West", "we"), range(2018, 2026), cache_key="bps_place_effect_we"))
    series = [r[0] for r in runs]
    assert all(s == series[0] for s in series)
    s = series[0]
    assert sorted(s["53000200"]) == [2018, 2019, 2020, 2021]  # Spokane before its seal only
    assert sorted(s["30000300"]) == list(range(2018, 2024))  # Montana before 2024 only
    assert sorted(s["41000100"]) == sorted(s["41000400"]) == list(range(2018, 2026))
    files = {f["year"]: f for f in runs[0][1]["files"]}
    assert files[2021]["sealed_rows_dropped"] == {} and files[2021]["storage"].startswith("cache")
    assert files[2023]["sealed_rows_dropped"] == {"spokane_x": 1} and files[2023]["storage"].startswith("memory")
    assert files[2025]["sealed_rows_dropped"] == {"spokane_x": 1, "montana_a+montana_b": 1}
    assert not any((tmp_path / "raw/bps_place_effect_we").glob("we202[2-5]a.txt"))
    assert "POISON" not in json.dumps(runs[0])


def test_a_seal_that_matches_no_row_refuses_the_file(world, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "_fetch_bytes", lambda url: _file(2022, [p for p in SOUTH if not p[3].startswith("Raleigh")], None))
    with pytest.raises(SystemExit, match="no row matched"):
        R.region_place_rows("austin_home_2023", ("South", "so"), [2022], cache_key="k", purpose="t")


def test_raleigh_comes_from_fresh_cases_not_from_code(world, tmp_path):
    (tmp_path / "fresh_cases.json").write_text(json.dumps({"sealed_places": [{"case_id": "raleigh_x", "geoid": "3700000", "first_sealed_year": 2021}]}))
    with pytest.raises(SystemExit, match="no row matched"):  # the seal follows the file, so a wrong geoid matches nothing
        R.region_place_rows("austin_home_2023", ("South", "so"), [2022], cache_key="k", purpose="t")


# --- primary county and directional sub-window -------------------------------------------------------------------

def _city_case(tmp_path, monkeypatch, place, **over):
    monkeypatch.setattr(R, "CASES", tmp_path)
    c = {"id": "c", "label": "tuning", "reform": "r", "reform_date": "2023-12-07", "as_of_date": "2023-12-06", "state": "48",
         "horizon_start_year": 2024, "forecast": {"geography": "place", "measure": "with_reform_2_4", "years": [2024, 2025]},
         "scoring_rule": "s", "place": place} | over
    (tmp_path / "c.json").write_text(json.dumps(c))
    return R.load_case("c")


def test_primary_county_form_checks(tmp_path, monkeypatch):
    ok = {"geoid": "4805000", "primary_county": "48453", "other_counties": ["48491", "48209"], "primary_county_home_share": 0.93,
          "primary_county_share_source": "2020 Census", "structure": "2-4"}
    assert R.place_county(_city_case(tmp_path, monkeypatch, ok)["place"]) == "48453"
    for bad in ({"primary_county_home_share": 1}, {"primary_county_home_share": None}, {"other_counties": ["48453"]},
                {"other_counties": ["06037"]}, {"primary_county_share_source": ""}, {"single_county": True}, {"county": "48491"},
                {"other_counties": [], "primary_county_home_share": 0.9}):
        with pytest.raises(SystemExit):
            _city_case(tmp_path, monkeypatch, ok | bad)


def test_primary_county_without_other_counties_is_the_single_county_run(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "ROOT", tmp_path)
    single = _city_case(tmp_path, monkeypatch, {"geoid": "4805000", "county": "48453", "single_county": True, "structure": "2-4"})
    primary = _city_case(tmp_path, monkeypatch, {"geoid": "4805000", "primary_county": "48453", "other_counties": [], "primary_county_home_share": 1,
                                                 "primary_county_share_source": "s", "structure": "2-4"})
    args = (tmp_path / "data", tmp_path / "out", tmp_path / "refit")
    assert R.run_command(single, *args) == R.run_command(primary, *args)
    multi = _city_case(tmp_path, monkeypatch, primary["place"] | {"other_counties": ["48491"], "primary_county_home_share": 0.93})
    cmd = R.run_command(multi, *args)
    assert cmd[cmd.index("--place-county") + 1] == "48453" and cmd[cmd.index("--place-other-counties") + 1] == "48491"
    assert cmd[cmd.index("--score-years") + 1] == "2024-2025"


def test_two_year_directional_place_extract():
    sy = {"years": [2024, 2025], "label": "directional", "with_reform_total": {"p10": 1, "p50": 2, "p90": 3}, "baseline": {"p10": 0, "p50": 1, "p90": 2}}
    run = {"place": {"structure_2_4": {"score_years": sy, "with_reform_five_year_total": {"p50": 9}}}}
    f = {"geography": "place", "measure": "with_reform_2_4", "years": [2024, 2025]}
    assert R.extract(run, f)["p50"] == 2 and R.extract(run, f | {"measure": "baseline_2_4"})["p50"] == 1
    assert R.extract(run, {"geography": "place", "measure": "with_reform_2_4"})["p50"] == 9  # five-year form unchanged
    for bad_run, bad_f in ((run, f | {"years": [2024, 2026]}), ({"place": {"structure_2_4": {"score_years": sy | {"label": "x"}}}}, f),
                           ({"place": {"structure_2_4": {}}}, f), (run, f | {"measure": "increment"})):
        with pytest.raises(SystemExit):
            R.extract(bad_run, bad_f)
    assert R.directional_label(f)["score_label"].startswith("directional: a city scored on 2024–2025")
    assert R.directional_label({"geography": "place", "measure": "with_reform_2_4"}) == {}
    assert R.directional_label({"geography": "state", "measure": "adu_gross", "years": [2018, 2019]}) == {}


def test_a_seal_stays_in_memory_until_scored_and_must_match_its_rows_on_the_cache_path(world, tmp_path, monkeypatch):
    """Pre-registered but not scored: still memory only, never cached. Scored: the file may be cached, but the seal
    still applies to fits (D-087), so a seal matching no row refuses the file there too."""
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: c == "raleigh_x")  # pre-registered
    _, files = R.region_place_rows("austin_home_2023", ("South", "so"), [2022], cache_key="k", purpose="t")
    assert files[0]["storage"].startswith("memory") and world["disk"] == [] and not (tmp_path / "raw/k/so2022a.txt").exists()
    (tmp_path / "validation/raleigh_x").mkdir(parents=True)
    (tmp_path / "validation/raleigh_x/score.json").write_text("{}")  # scored
    by_year, files = R.region_place_rows("austin_home_2023", ("South", "so"), [2022], cache_key="k", purpose="t")
    assert files[0]["storage"].startswith("cache") and files[0]["sealed_rows_dropped"] == {"raleigh_x": 2}
    assert {r["place_name"] for r in by_year[2022]} == {"Austin", "Dallas", "Houston"}
    _wipe_cache(tmp_path)
    (tmp_path / "fresh_cases.json").write_text(json.dumps({"sealed_places": [{"case_id": "raleigh_x", "geoid": "3700000", "first_sealed_year": 2021}]}))
    with pytest.raises(SystemExit, match="no row matched"):
        R.region_place_rows("austin_home_2023", ("South", "so"), [2022], cache_key="k", purpose="t")


def test_filtered_files_must_hold_one_survey_year_and_seals_must_be_well_formed(world, tmp_path, monkeypatch):
    two = (_file(2022, SOUTH, None).decode("latin-1") + _row(2020, "48", "000900", "11111", "Elsewhere", 20, 20) + "\n").splitlines(keepends=True)
    drop = R._seal_drop([{"case_id": "raleigh_x", "state": "37", "fips_place": "55000", "from": 2021}])
    with pytest.raises(ValueError, match="more than one survey year"):
        bp.parse_rows(two, drop, {})
    (tmp_path / "fresh_cases.json").write_text(json.dumps({"sealed_places": [{"case_id": "m", "geoid": "30", "first_sealed_year": 2024}]}))
    with pytest.raises(SystemExit, match="7-digit"):
        R.place_seals()


def test_build_and_score_keep_a_preregistered_unscored_seal_off_disk(world, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: c == "raleigh_x")  # pre-registered, not scored
    case = {"id": "austin_home_2023", "place": {"geoid": "4805000"}, "outcome": {"years": [2024, 2025]}}
    _, files, note = R._place_table(case, ("South", "so"), 2022, {"fetch": {"places": ["4805000"], "years": [2000, 2022]}})
    assert [f["year"] for f in files if f["storage"].startswith("memory")] == [2021, 2022] and "D-102" in note
    assert not any(u.endswith(("so2021a.txt", "so2022a.txt")) for u in world["disk"])
    monkeypatch.setattr(O, "may_load_outcomes", lambda c: True)
    world["disk"].clear()
    assert O.place_units_2_4(case)["sealing_exception"].startswith("D-102") and world["disk"] == []


def test_merged_montana_seals_stay_in_memory_until_both_cases_are_scored(world, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "may_load_outcomes", lambda c: True)  # every seal pre-registered
    score = lambda c: ((tmp_path / "validation" / c).mkdir(parents=True, exist_ok=True), (tmp_path / "validation" / c / "score.json").write_text("{}"))
    score("spokane_x")
    score("montana_a")
    read = lambda: R.region_place_rows("portland_rip_2020", ("West", "we"), [2024], cache_key="k", purpose="t")[1][0]
    f = read()
    assert f["storage"].startswith("memory") and f["sealed_rows_dropped"] == {"montana_a+montana_b": 1, "spokane_x": 1}
    score("montana_b")
    assert read()["storage"].startswith("cache")
