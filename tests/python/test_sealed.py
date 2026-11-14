"""Sealed county-years never reach a fit (D-087): the list, the loaders, every reader of the county permit table, and
the baseline back-test on a synthetic table whose sealed rows carry poison values."""

import json
import re
import subprocess
from pathlib import Path

import polars as pl
import pytest

from pipeline import sealed as S

ROOT = Path(__file__).resolve().parents[2]
FRESH = json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text())

# Readers of the county permit table that are not back-tests or fits, with the reason. Every other reader must load
# through the seal helpers (pipeline/sealed.py, cli/sealed.ts) or be the baseline back-test (sealed by default).
NOT_A_FIT = {
    "pipeline/eval_forecasts.py": "P0: passes the early-permit file path to cli/baseline-backtest.ts, which drops sealed county-years at load; reads the back-test's forecasts only",
    "cli/run.ts": "the production forecast for one state; sealing it moves WA, NC and MI and stops MT (D-151 trial), so it is held for a pre-registered decision (D-087 open question)",
    "cli/adu-transfer.ts": "California fit; Oregon and New Hampshire comparison (loads every state, uses those three)",
    "pipeline/retrocast.py": "as-of builds copy the table; refits call the back-test, which drops sealed rows",
    "pipeline/prereg_fresh.py": "seal check of an as-of folder: counts sealed county-years (geoid and year only) and refuses if any is the case's own or lies in a state the as-of run reads; reads no value",
    "cli/golden.ts": "golden outputs (production runs)",
    "pipeline/e188_unlock.py": "D-327: names the file in the scoring unlock's data manifest and hashes its bytes (SHA-256); reads no row",
    "cli/e188-unlock.ts": "D-327: names the file in the scoring unlock's data manifest and hashes its bytes (SHA-256); reads no row",
    "pipeline/e123_rental_vacancy.py": "passes the early-permit file path to cli/baseline-backtest.ts, which drops sealed county-years at load; reads only the back-test rows (sealed county-years already dropped)",
    "pipeline/e122_migration.py": "passes the early-permit file path to cli/baseline-backtest.ts, which drops sealed county-years at load; reads no permit value itself",
    "pipeline/e117_diagnosis.py": "hashes the city pool file (a refit's back-test input, sealed places already out); its values reach only the back-test, which drops sealed rows",
    "pipeline/scoring_v4.py": "D-324: passes the early-permit file path to cli/baseline-backtest.ts, which drops sealed county-years at load (its outputs record sealed_excluded); reads the back-test's outputs only",
    "pipeline/e188_score.py": "D-326: passes the early-permit file path to cli/baseline-backtest.ts, which drops sealed county-years at load; the E-188 pools read the table through sealed.read_county_permits (pipeline/e188_pools.py)",
    "pipeline/cycle_bias.py": "passes the table's path to the back-test, which drops sealed rows at load (D-087; its rows record sealed_excluded); reads the back-test's rows only",
    "pipeline/g3d_score.py": "E-164: the path appears only in the back-test command text (the back-test drops sealed rows at load); reads the back-test's rows only",
    "pipeline/g3e_score.py": "E-165: the path appears only in the back-test command text (the back-test drops sealed rows at load); reads the back-test's rows only",
    "pipeline/g3_score.py": "E-159: the path appears only in the back-test command text (the back-test drops sealed rows at load); reads the back-test's rows only",
    "pipeline/g3_diagnosis.py": "D-212: the path appears in the back-test command text (the back-test drops sealed rows at load); the module itself reads the table only through read_county_permits",
    "pipeline/eval_breakdowns.py": "D-207: passes the table's path to the back-test, which drops sealed rows at load (D-087; build() refuses rows without sealed_excluded); reads the back-test's rows only",
    "pipeline/e120_metro.py": "passes the table's path to the back-test, which drops sealed rows at load (D-087; the script refuses rows without sealed_excluded); reads the back-test's rows only",
    "pipeline/e121_price_cost.py": "load_permits drops sealed county-years at load (drop_sealed) and every market or state sum passes assert_unsealed_years; case_origin reads only the as-of tables' last year; back-test runs drop sealed rows at load; its cli/run.ts runs are the six unsealed tuning cases (SEALED_NEVER guard) and PA/NH production",
    "pipeline/e139_h1b.py": "passes the early-permit file path to cli/baseline-backtest.ts, which drops sealed county-years at load; reads only the back-test rows; its cli/run.ts runs are the six unsealed tuning cases (E-139)",
    "pipeline/e105_anchor.py": "passes the table's path to the back-test, which drops sealed rows; fits read its rows only; its cli/run.ts runs are the six unsealed tuning cases (SEALED_NEVER guard) and PA/NH production",
}
SEAL_CALLS = re.compile(r"read_county_permits|drop_sealed|assert_no_sealed|dropSealed")


def test_rules_cover_every_sealed_place_and_exposed_county():
    rules = {r["prefix"]: r["from"] for r in S.sealed_rules()}
    for case in FRESH["cases"]:
        for c in (case.get("exposure") or {}).get("counties", []):
            fips = c.split()[0]
            first = int(re.search(r"(\d{4}) on", case["exposure"]["post_reform_years"]).group(1))
            assert fips in rules and rules[fips] <= first, f"{case['id']}: county {fips} must be sealed from {first} or earlier"
    places = {p["case_id"]: p for p in FRESH["sealed_places"]}
    assert rules["26081"] == places["grand_rapids_housing_now_2018"]["first_sealed_year"] == 2018
    assert rules["37183"] == rules["37063"] == places["raleigh_missing_middle_2021"]["first_sealed_year"] == 2021
    assert rules["53063"] == places["spokane_boca_2022"]["first_sealed_year"] == 2022
    for p in FRESH["sealed_places"]:
        if p.get("state"):
            assert rules[p["state"]] == p["first_sealed_year"]


def test_drop_sealed_drops_from_the_first_sealed_year_on():
    df = pl.DataFrame({"geoid": ["26081", "26081", "37183", "37183", "37063", "53063", "53063", "30031", "30031", "26001"],
                       "year": [2017, 2018, 2020, 2021, 2024, 2021, 2022, 2023, 2024, 2024], "units_total": list(range(10))})
    kept = S.drop_sealed(df)
    assert kept.select("geoid", "year").rows() == [("26081", 2017), ("37183", 2020), ("53063", 2021), ("30031", 2023), ("26001", 2024)]
    S.assert_no_sealed(kept, "test")
    with pytest.raises(SystemExit, match="sealed county-years reached the fit"):
        S.assert_no_sealed(df, "test")
    assert S.is_sealed("26081", 2018) and not S.is_sealed("26081", 2017)


def test_read_county_permits_drops_at_load(tmp_path):
    f = tmp_path / "permits_county_annual.parquet"
    pl.DataFrame({"geoid": ["26081", "26081", "42003"], "year": [2017, 2019, 2019], "units_total": [1, 10**9, 3]}).write_parquet(f)
    got = S.read_county_permits(f, columns=["units_total"])
    assert got["units_total"].to_list() == [1, 3]


def _code(text: str, py: bool) -> list[str]:
    """Source lines with docstrings / block comments and line comments blanked (line numbers kept)."""
    blank = lambda m: "\n" * m.group(0).count("\n")  # noqa: E731
    text = re.sub(r'"""[\s\S]*?"""', blank, text) if py else re.sub(r"/\*[\s\S]*?\*/", blank, text)
    return [re.sub(r"\s#\s.*$|^\s*#.*$", "", l) if py else re.sub(r"\s//\s.*$|^\s*//.*$", "", l) for l in text.splitlines()]


# D-409: a line that only defines the county permit table's path, in a file whose every use of that name hashes the file
# or reads its schema (no row is read), and whose rows are read through the seal helper. Each entry names the file and
# the exact line; the rule stays strict for every other line.
PATH_ONLY = {
    # E-194's scorer (scored once, bytes final): the path constant feeds sha() and read_parquet_schema() in the preflight;
    # its evidence rows come from sealed.read_county_permits
    ("tools/e194_market_balance.py", 'PERMITS_TABLE = "data/processed/permits_county_annual.parquet"'),
}
PATH_USES = ("sha(root / PERMITS_TABLE)", "pl.read_parquet_schema(root / PERMITS_TABLE)", "{PERMITS_TABLE}")


def _assert_path_only(rel: str, lines: list[str], define: str) -> None:
    name = define.split("=")[0].strip()
    uses = [ln.strip() for ln in lines if name in ln and ln.strip() != define]
    bad = [u for u in uses if not any(p in u for p in PATH_USES)]
    assert not bad, f"{rel}: {name} is used other than to hash the file or read its schema: {bad[:3]}"
    assert any("read_county_permits" in ln for ln in lines), f"{rel}: no read through sealed.read_county_permits"


def test_every_read_of_the_county_permit_table_drops_sealed_rows():
    """Each statement that names the county permit table, outside docstrings and comments, in files that are not
    exempt, must call a seal helper on that line or within the next three (one read, one seal)."""
    files = [p for d in ("pipeline", "cli", "model", "scripts", "tools") for p in [*ROOT.glob(f"{d}/**/*.py"), *ROOT.glob(f"{d}/**/*.ts")]]
    checked = 0
    for f in files:
        rel = str(f.relative_to(ROOT))
        # The back-test drops after merging the 1990s files: checked by the assertions below and the poison-value test.
        if rel in NOT_A_FIT or rel in ("pipeline/sealed.py", "cli/sealed.ts", "tools/rules_check.py", "cli/baseline-backtest.ts"):
            continue
        lines = _code(f.read_text(), f.suffix == ".py")
        for i, line in enumerate(lines):
            if "permits_county_annual" not in line:
                continue
            checked += 1
            if (rel, line.strip()) in PATH_ONLY:
                _assert_path_only(rel, lines, line.strip())
                continue
            assert SEAL_CALLS.search(" ".join(lines[i:i + 4])), f"{rel}:{i + 1} reads the county permit table without dropping sealed county-years (D-087)"
    assert checked >= 5  # three Python fits, cost calibration, effect estimation
    bt = (ROOT / "cli/baseline-backtest.ts").read_text()
    assert 'const EXCLUDE = !values["include-sealed"];' in bt and "dropSealed(permits" in bt


def _write_fixture(d: Path, poison: float) -> None:
    """Michigan-like state: three counties 1995–2024; Kent (26081) values from 2018 on are poison."""
    rows = []
    for g, base in (("26081", 500.0), ("26001", 80.0), ("26003", 30.0)):
        for y in range(1995, 2025):
            u = base * (1 + 0.1 * ((y * 7 + int(g)) % 5 - 2))
            rows.append({"geoid": g, "state_fips": "26", "county_name": g, "year": y, "units_total": poison if (g == "26081" and y >= 2018) else u})
    pl.DataFrame(rows).write_parquet(d / "permits_county_annual.parquet", compression="snappy")
    pl.DataFrame({"geoid": ["26081", "26001", "26003"], "housing_units": [260000.0, 5000.0, 4000.0]}).write_parquet(d / "acs5_housing.parquet", compression="snappy")
    pl.DataFrame({"geoid": ["26081", "26001", "26003"], "land_sqmi": [850.0, 670.0, 900.0]}).write_parquet(d / "county_land_area.parquet", compression="snappy")


def _backtest(d: Path, out: Path, *extra: str) -> dict:
    subprocess.run(["node", "cli/baseline-backtest.ts", "--data-dir", str(d), "--origins", "2012,2016", "--draws", "50", "--bootstrap", "20",
                    "--rows", "yes", "--out", str(out), *extra], cwd=ROOT, check=True, capture_output=True)
    return json.loads(out.read_text())


def test_baseline_backtest_never_uses_a_sealed_county_year(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    _write_fixture(a, 10.0**9)
    _write_fixture(b, 1.0)
    ja, jb = _backtest(a, tmp_path / "a.json"), _backtest(b, tmp_path / "b.json")
    assert ja["settings"]["sealed_excluded"]["county_years_dropped"] == 7  # Kent 2018–2024, counted, never read
    # Kent is scored only where its outcome window ends before 2018 (origin 2012: 2013–2017).
    assert sorted({r["o"] for r in ja["rows"] if r["g"] == "26081"}) == [2012]
    # Changing the sealed rows' values changes nothing.
    assert ja["rows"] == jb["rows"] and ja["all"] == jb["all"]
    # Opting out is refused for anything written under validation/.
    r = subprocess.run(["node", "cli/baseline-backtest.ts", "--data-dir", str(a), "--include-sealed", "--out", "validation/__never__/x.json"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0 and "--include-sealed" in r.stderr


def test_e105_state_sums_never_include_a_sealed_county_year():
    """E-105 slip (a39ed92): a state sum built from an unfiltered table took in Kent's 2018-2020 permits. The sums now
    refuse any sealed county-year, and with the table loaded through the seal helpers Kent drops out of windows that
    reach 2018."""
    from pipeline.e105_diagnosis import state_sums
    H = {(g, y): 10.0 for g in ("26081", "26001") for y in range(1995, 2021)}
    with pytest.raises(SystemExit, match="sealed county-years would enter an aggregate"):
        state_sums(H, [2019])
    filtered = {k: v for k, v in H.items() if not S.is_sealed(*k)}
    sums = state_sums(filtered, [2016, 2019])
    assert sums[(2016, "26")] == [20.0, 20.0]  # both counties: windows 2002-2016 hold no sealed year
    assert sums[(2019, "26")] == [10.0, 10.0]  # Kent's window reaches 2018: out, never summed


def test_backtest_anchor_state_sums_never_use_a_sealed_county_year(tmp_path):
    """The back-test's E-105 state sums (--anchor-rows rs, lrs) and the anchored candidate do not move when Kent's
    sealed values change, at an origin whose window reaches the sealed years."""
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    _write_fixture(a, 10.0**9)
    _write_fixture(b, 1.0)
    anchor = tmp_path / "anchor.json"
    anchor.write_text(json.dumps({"all": {"weight": 1.0, "pooling_k": 200}}))
    run = lambda d, o: subprocess.run(["node", "cli/baseline-backtest.ts", "--data-dir", str(d), "--origins", "2019", "--draws", "50", "--bootstrap", "20",
                                        "--rows", "yes", "--anchor-rows", "--anchor", str(anchor), "--out", str(o)], cwd=ROOT, check=True, capture_output=True)
    run(a, tmp_path / "a.json"), run(b, tmp_path / "b.json")
    ja, jb = json.loads((tmp_path / "a.json").read_text()), json.loads((tmp_path / "b.json").read_text())
    assert ja["rows"] and ja["rows"] == jb["rows"] and ja["all"] == jb["all"]
    assert all(r["g"] != "26081" for r in ja["rows"])


def test_e105_diagnosis_builds_state_sums_only_through_the_guard():
    """Structural check on the E-105 slip: the diagnosis loads the table through the seal helpers and forms its state
    sums only in state_sums (which refuses sealed county-years), never in an inline loop."""
    src = (ROOT / "pipeline/e105_diagnosis.py").read_text()
    assert "read_county_permits(" in src and "drop_sealed(" in src and "st_sum = state_sums(H, origins)" in src
    assert src.count("defaultdict(lambda: [0.0, 0.0])") == 1  # only inside state_sums


def _county_years():
    return pl.DataFrame({"geoid": ["26081", "26081", "26001", "37183", "37183", "06001", "30031"],
                         "year": [2017, 2019, 2019, 2020, 2021, 2019, 2024], "units_total": [1.0, 10.0**9, 3.0, 5.0, 10.0**9, 7.0, 10.0**9]})


def test_d151_every_aggregate_level_excludes_sealed_county_years_by_default():
    df = _county_years()
    nat = dict(S.national_totals(df, ["units_total"]).iter_rows())
    assert nat == {2017: 1.0, 2019: 10.0, 2020: 5.0}  # Kent 2019, Wake 2021, Montana 2024 out; no 2021 or 2024 row left
    st = {(r[0], r[1]): r[2] for r in S.state_totals(df, ["units_total"]).iter_rows()}
    assert st == {("06", 2019): 7.0, ("26", 2017): 1.0, ("26", 2019): 3.0, ("37", 2020): 5.0}
    reg = {(r[0], r[1]): r[2] for r in S.regional_totals(df, {"26": "midwest", "37": "south", "06": "west", "30": "west"}, ["units_total"]).iter_rows()}
    assert reg == {("midwest", 2017): 1.0, ("midwest", 2019): 3.0, ("south", 2020): 5.0, ("west", 2019): 7.0}
    assert S.national_totals(df, ["units_total"], by_year=False).item() == 16.0


def test_d151_opting_out_needs_a_reason_and_is_logged(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "OPTOUT_LOG", tmp_path / "optouts.jsonl")
    with pytest.raises(SystemExit, match="explicit reason"):
        S.national_totals(_county_years(), ["units_total"], include_sealed=True)
    tot = S.national_totals(_county_years(), ["units_total"], by_year=False, include_sealed=True, reason="test: reproduce a pre-D-087 file")
    assert tot.item() > 10.0**9
    rec = json.loads((tmp_path / "optouts.jsonl").read_text().splitlines()[-1])
    assert rec["what"] == "national aggregate" and rec["reason"].startswith("test:")
    with pytest.raises(SystemExit, match="explicit reason"):
        S.read_county_permits(tmp_path / "missing.parquet", include_sealed=True)


def test_d151_read_county_permits_opt_out_keeps_sealed_rows_and_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "OPTOUT_LOG", tmp_path / "optouts.jsonl")
    f = tmp_path / "permits_county_annual.parquet"
    pl.DataFrame({"geoid": ["26081", "26081", "42003"], "year": [2017, 2019, 2019], "units_total": [1, 10**9, 3]}).write_parquet(f)
    assert S.read_county_permits(f, columns=["units_total"])["units_total"].to_list() == [1, 3]
    got = S.read_county_permits(f, columns=["units_total"], include_sealed=True, reason="test: audit")
    assert got["units_total"].to_list() == [1, 10**9, 3]
    assert json.loads((tmp_path / "optouts.jsonl").read_text().splitlines()[-1])["reason"] == "test: audit"
