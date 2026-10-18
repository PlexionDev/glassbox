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
    "cli/run.ts": "the production forecast for one state (not a fit across counties; open question in D-087)",
    "cli/calibrate-sigma.ts": "California counties only",
    "cli/adu-transfer.ts": "California fit; Oregon and New Hampshire comparison (loads every state, uses those three)",
    "pipeline/diagnostics.py": "California counties only (plots)",
    "pipeline/cost_floor_check.py": "named Pennsylvania counties only (a check, not a fit)",
    "pipeline/value_gap_check.py": "descriptive check for the run states given on the command line (PA, NH in use); not a fit",
    "pipeline/retrocast.py": "as-of builds copy the table; refits call the back-test, which drops sealed rows",
    "cli/golden.ts": "golden outputs (production runs)",
    "pipeline/cycle_bias.py": "passes the table's path to the back-test, which drops sealed rows at load (D-087; its rows record sealed_excluded); reads the back-test's rows only",
    "pipeline/e121_price_cost.py": "load_permits drops sealed county-years at load (drop_sealed) and every market or state sum passes assert_unsealed_years; case_origin reads only the as-of tables' last year; back-test runs drop sealed rows at load; its cli/run.ts runs are the six unsealed tuning cases (SEALED_NEVER guard) and PA/NH production",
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
