"""Manufactured homes placed (pipeline/mh_placements.py, model/src/placements.ts; E-088, D-124): parsers on in-memory
tables, the check's pass rule, and the guard that permit fields are byte-identical with and without the placements line."""

import json
import math
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest

from pipeline import mh_placements as m
from pipeline import mh_shipments

ROOT = Path(__file__).resolve().parents[2]


def _book(rows: list[list], title: str | None = None) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    if title:
        ws.title = title
    for r in rows:
        ws.append(r)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _place_hist(state_vals: dict[str, list], region_vals: dict[str, list]) -> bytes:
    years = [2013, 2012, 2011, 2010, 2009]
    head = [None, None]
    sub = ["Region, Division, State", None]
    for y in years:
        head += [y, None, None]
        sub += ["Total1", "Single ", "Double"]
    rows = [["New Manufactured Homes Placed by Size of Home by State (thousands of units)"], head, sub, [None]]
    for reg, vals in region_vals.items():
        rows.append([f"      {reg}", None] + [x for v in vals for x in (v, None, None)])
        rows.append(["     ", " Some Division", 9, 9, 9])
    for name, vals in state_vals.items():
        rows.append([None, f"   {name}"] + [x for v in vals for x in (v, None, None)])
    return _book(rows)


def test_parse_state_placements_reads_thousands_and_suppression():
    states = {n: [0.1] * 5 for n in mh_shipments.FIPS}
    states["Pennsylvania"] = [1.3, 1.2, 1.1, 1.0, 0.9]  # 2013 … 2009
    states["Rhode Island"] = ["S"] * 5
    regions = {r: [5.0] * 5 for r in m.REGIONS}
    st, rg = m.parse_state_placements(_place_hist(states, regions))
    assert st["42"] == {"2009": 900.0, "2010": 1000.0, "2011": 1100.0, "2012": 1200.0, "2013": 1300.0}
    assert st["44"]["2011"] is None
    assert rg["South"]["2010"] == 5000.0 and set(rg) == set(m.REGIONS)


def test_parse_state_placements_refuses_missing_state():
    states = {n: [0.1] * 5 for n in mh_shipments.FIPS if n != "Ohio"}
    with pytest.raises(SystemExit):
        m.parse_state_placements(_place_hist(states, {r: [1] * 5 for r in m.REGIONS}))


def test_parse_region_placements_reads_total_column_under_footnoted_year():
    years = [2025, 2024, 2023, 2022, 2021]
    head = [" ", None, None] + [x for y in years for x in (f"{y} 1", None, None)]
    sub = [None, None, None] + ["Total", "Single", "Multi-section"] * 5
    rows = [["Selected Characteristics"], ["(Thousands)"], [None], head, sub,
            ["United States", None, None] + [x for v in [70.6] * 5 for x in (v, 1, 1)]]
    for reg, v in zip(m.REGIONS, [4.4, 11.3, 45.5, 9.4]):
        rows += [[" Location:", None, None], [None, "Inside communities", None, 1, 1, 1], [reg, None, None] + [v, 1, 1] * 5]
    out = m.parse_region_placements(_book(rows, "Characteristics"))
    assert out["Northeast"]["2025"] == pytest.approx(4400.0) and out["United States"]["2021"] == pytest.approx(70600.0)
    assert out["West"]["2022"] == pytest.approx(9400.0)
    rows[5] = ["United States", None, None] + [x for v in [90.0] * 5 for x in (v, 1, 1)]  # regions no longer add up
    with pytest.raises(SystemExit):
        m.parse_region_placements(_book(rows, "Characteristics"))


def test_spearman_handles_ties_and_order():
    assert m.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert m.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert -1 <= m.spearman([1, 1, 2, 3], [2, 1, 1, 3]) <= 1


def _ship(vals: dict[str, int], years: list[int]) -> dict[str, dict]:
    return {f: {"name": f, "shipments": {str(y): v for y in years}} for f, v in vals.items()}


def test_check_exact_when_states_place_their_region_share():
    # Every state places the same share of its shipments as its region: the implied value is exact (error 0).
    fips = [f for f in m.REGION_OF if f != "11"]
    ship = _ship({f: 1000 + 37 * i for i, f in enumerate(fips)}, m.CHECK_YEARS)
    states = {f: {str(y): 0.7 * ship[f]["shipments"][str(y)] for y in m.CHECK_YEARS} for f in fips}
    regions = {r: {str(y): sum(states[f][str(y)] for f in fs if f in states) for y in m.CHECK_YEARS} for r, fs in m.REGIONS.items()}
    chk = m.check(ship, states, regions)
    e = chk["evaluation"]
    assert e["passed"] and e["median_abs_log_error"] == pytest.approx(0, abs=1e-4) and e["spearman"] == pytest.approx(1.0)
    assert e["shipments_as_placements"]["median_log_error"] == pytest.approx(math.log(1 / 0.7), abs=1e-4)


def test_check_fails_when_errors_exceed_the_band_and_floor_falls_back():
    fips = [f for f in m.REGION_OF if f != "11"]
    ship = _ship({f: 600 for f in fips}, m.CHECK_YEARS)
    # One state in five places 1,200 a year, the rest 330: fewer than 15 reach the 500 floor, so the 300 fallback applies.
    states = {f: {str(y): 600.0 * (2.0 if i % 5 == 0 else 0.55) for y in m.CHECK_YEARS} for i, f in enumerate(fips)}
    regions = {r: {str(y): sum(states[f][str(y)] for f in fs if f in states) for y in m.CHECK_YEARS} for r, fs in m.REGIONS.items()}
    e = m.check(ship, states, regions)["evaluation"]
    assert e["floor_placements_per_year"] == m.MIN_PER_YEAR_FALLBACK
    assert not e["passed"] and e["median_abs_log_error"] > math.log(1.25)


def test_committed_files_shape():
    p, c = ROOT / "validation/manufactured_placements.json", ROOT / "validation/manufactured_placements_check.json"
    if not p.exists():
        pytest.skip("validation/manufactured_placements.json not built yet (E-088 pre-registration)")
    d, k = json.loads(p.read_text()), json.loads(c.read_text())
    assert d["state_split_log_sd"] > 0 and "42" in d["states"] and "33" in d["states"]
    for row in d["states"].values():
        r = row["ratio"]
        assert 0 <= r["min"] <= r["mode"] <= r["max"] <= 1.5
        assert row["placements_per_year_central"] >= 0
    assert k["evaluation"]["pass_rule"].startswith("median |ln(implied / published)| <= ln 1.25")
    assert d["state_split_log_sd"] == k["evaluation"]["log_error_sd"]
    if "state_split_log_sd_small" in d:  # E-090 build
        assert d["state_split_log_sd_small"] >= d["state_split_log_sd"] and d["ratio_upper"] == 1.0
        floor = k["evaluation"]["floor_placements_per_year"]
        for row in d["states"].values():
            assert row["ratio"]["max"] >= 1.0
            small = row["placements_per_year_central"] < floor
            assert row["size_class"] == ("small" if small else "large")
            assert row["split_log_sd"] == (d["state_split_log_sd_small"] if small else d["state_split_log_sd"])


PERMIT_KEYS = ["definition", "total", "new_permitted", "vacant_returned_net"]
NEW_KEYS = {"manufactured_homes_placed_not_in_permit_counts", "total_with_manufactured_homes_placed", "manufactured_lever_increment"}
COUNTY_KEY = "manufactured_homes_placed_five_year_not_in_permit_counts"


def _strip(run: dict) -> dict:
    run = json.loads(json.dumps(run))
    for k in ("run_id", "reproduce"):
        run.pop(k, None)
    nh = run["value_gap"]["net_homes_five_year"]
    for k in NEW_KEYS:
        nh.pop(k, None)
    for c in run["value_gap"]["counties"]:
        c.pop(COUNTY_KEY, None)
    return run


@pytest.mark.parametrize("lever", [[], ["--manufactured", "road301"]], ids=["default", "road301"])
def test_permit_fields_byte_identical_with_and_without_placements_line(tmp_path, lever):
    if not (ROOT / "validation/manufactured_placements.json").exists():
        pytest.skip("validation/manufactured_placements.json not built yet (E-088 pre-registration)")
    data = tmp_path / "fx"
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(data)], cwd=ROOT, check=True, capture_output=True)
    outs, texts = {}, {}
    for tag, extra in (("with", []), ("without", ["--without-placements-line"])):
        od = tmp_path / tag
        r = subprocess.run(["node", "cli/run.ts", "--state", "33", "--draws", "60", "--sensitivity", "skip", "--out-dir", str(od),
                            "--data-dir", str(data / "processed"), *lever, *extra], cwd=ROOT, check=True, capture_output=True, text=True)
        outs[tag], texts[tag] = json.loads((od / "run_33.json").read_text()), r.stdout
    w, wo = outs["with"], outs["without"]
    nh_w, nh_wo = w["value_gap"]["net_homes_five_year"], wo["value_gap"]["net_homes_five_year"]
    # The line is there with it, absent without it, and the permit fields are byte-identical.
    assert NEW_KEYS - {"manufactured_lever_increment"} <= set(nh_w) and not (NEW_KEYS & set(nh_wo))
    assert json.dumps({k: nh_w[k] for k in PERMIT_KEYS}) == json.dumps({k: nh_wo[k] for k in PERMIT_KEYS})
    assert json.dumps(w["baseline"]) == json.dumps(wo["baseline"])
    # Everything else in the run is byte-identical once the new fields are removed.
    assert json.dumps(_strip(w), sort_keys=True) == json.dumps(_strip(wo), sort_keys=True)
    # Placements never enter permit counts: new_permitted is the baseline's permits, and the new total is a separate key.
    # E-108: the baseline total also carries its quantiles; the range itself must match.
    assert nh_w["new_permitted"] == {k: wo["baseline"]["five_year_total"][k] for k in ("p10", "p50", "p90")}
    assert nh_w["manufactured_homes_placed_not_in_permit_counts"]["five_year"]["p50"] >= 0
    # CLI text: identical except the added placements line(s).
    extra_lines = [l for l in texts["with"].splitlines() if "Manufactured homes placed" in l or "increment (manufactured homes" in l]
    assert len(extra_lines) == (2 if lever else 1) and all("not in permit counts" in l for l in extra_lines)
    if lever:  # the lever's increment is its own sub-line and its own key; its scenario block is identical either way
        inc = nh_w["manufactured_lever_increment"]
        assert inc["variant"] == "road301" and inc["five_year"] == {k: w["manufactured_housing_scenario"]["increment_vs_baseline"]["five_year_total"][k] for k in ("p10", "p50", "p90")}
        assert json.dumps(w["manufactured_housing_scenario"]) == json.dumps(wo["manufactured_housing_scenario"])
        # E-090: the chassis base is the line's draws per year (five-year line ÷ 5, quantile by quantile).
        base, line = w["manufactured_housing_scenario"]["chassis_base_placements_per_year"], nh_w["manufactured_homes_placed_not_in_permit_counts"]["five_year"]
        assert all(abs(base[q] - line[q] / 5) <= 1 for q in ("p10", "p50", "p90"))
    volatile = ("Glassbox run", "Reproduce run", "Full result")  # run ID and output path differ by construction
    keep = lambda t: [l for l in t.splitlines() if l not in extra_lines and not any(v in l for v in volatile)]  # noqa: E731
    assert keep(texts["with"]) == keep(texts["without"])


def test_golden_field_diff_flags_changed_fields_and_unlisted_new_ones():
    sys.path.insert(0, str(ROOT / "tools"))
    import golden_field_diff as g

    before = {"run_id": "a", "baseline": {"five_year_total": {"p50": 100}},
              "value_gap": {"net_homes_five_year": {"total": {"p50": 90}}, "counties": [{"geoid": "1"}]}}
    ok = json.loads(json.dumps(before))
    ok["run_id"] = "b"
    ok["value_gap"]["net_homes_five_year"]["manufactured_homes_placed_not_in_permit_counts"] = {"five_year": {"p50": 5}}
    ok["value_gap"]["counties"][0]["manufactured_homes_placed_five_year_not_in_permit_counts"] = {"p50": 5}
    d = g.diff(before, ok, g.E088_NEW)
    assert not d["changed"] and not d["removed"] and not d["new_disallowed"] and d["new"] == 2
    bad = json.loads(json.dumps(ok))
    bad["value_gap"]["net_homes_five_year"]["total"]["p50"] = 95
    bad["baseline"]["extra"] = 1
    d = g.diff(before, bad, g.E088_NEW)
    assert d["changed"] == ["value_gap.net_homes_five_year.total.p50"] and d["new_disallowed"] == ["baseline.extra"]


def test_baseline_ratio_upper_end_and_small_state_spread():
    # E-090: the ratio's upper end is at least 1.0; states below the floor take the small-state spread, never narrower.
    fips = [f for f in m.REGION_OF if f != "11"]
    ship = _ship({f: (200 if i % 2 else 2000) for i, f in enumerate(fips)}, m.BASE_YEARS)
    region = {r: {str(y): 0.7 * sum(ship[f]["shipments"][str(y)] for f in fs if f in ship) for y in m.BASE_YEARS} for r, fs in m.REGIONS.items()}
    region["United States"] = {str(y): sum(region[r][str(y)] for r in m.REGIONS) for y in m.BASE_YEARS}
    b = m.baseline(ship, region, 0.1, 0.3)
    for f, row in b["states"].items():
        assert row["ratio"]["min"] == pytest.approx(0.7) and row["ratio"]["mode"] == pytest.approx(0.7) and row["ratio"]["max"] == 1.0
        assert row["ratio_max_current_survey"] == pytest.approx(0.7)
        assert (row["size_class"], row["split_log_sd"]) == (("small", 0.3) if row["placements_per_year_central"] < 500 else ("large", 0.1))
    assert {r["size_class"] for r in b["states"].values()} == {"small", "large"}
    assert all(r["split_log_sd"] == 0.1 for r in m.baseline(ship, region, 0.1, 0.05)["states"].values())  # never narrower
    assert all(r["split_log_sd"] == 0.1 for r in m.baseline(ship, region, 0.1, None)["states"].values())


def test_check_reports_small_state_errors():
    fips = [f for f in m.REGION_OF if f != "11"]
    ship = _ship({f: (200 if i % 3 == 0 else 1000) for i, f in enumerate(fips)}, m.CHECK_YEARS)
    states = {f: {str(y): ship[f]["shipments"][str(y)] * (1.3 if i % 6 == 0 else 1.0) for y in m.CHECK_YEARS} for i, f in enumerate(fips)}
    regions = {r: {str(y): sum(states[f][str(y)] for f in fs if f in states) for y in m.CHECK_YEARS} for r, fs in m.REGIONS.items()}
    e = m.check(ship, states, regions)["evaluation"]
    sm = e["small_states"]
    assert sm["states"] == sum(1 for i, f in enumerate(fips) if i % 3 == 0 and states[f]["2009"] < e["floor_placements_per_year"])
    assert sm["states"] > 1 and sm["log_error_sd"] > 0 and sm["log_error_sd"] > e["log_error_sd"]


def test_golden_field_diff_allows_only_listed_changes_e090():
    sys.path.insert(0, str(ROOT / "tools"))
    import golden_field_diff as g

    nh = {"total": {"p50": 90}, "new_permitted": {"p50": 80},
          "manufactured_homes_placed_not_in_permit_counts": {"five_year": {"p50": 5}}, "total_with_manufactured_homes_placed": {"p50": 95}}
    before = {"value_gap": {"net_homes_five_year": nh, "counties": [{"geoid": "1", "manufactured_homes_placed_five_year_not_in_permit_counts": {"p50": 5}}]}}
    ok = json.loads(json.dumps(before))
    ok["value_gap"]["net_homes_five_year"]["manufactured_homes_placed_not_in_permit_counts"]["five_year"]["p50"] = 6
    ok["value_gap"]["net_homes_five_year"]["manufactured_homes_placed_not_in_permit_counts"]["size_class"] = "small"
    ok["value_gap"]["net_homes_five_year"]["total_with_manufactured_homes_placed"]["p50"] = 96
    ok["value_gap"]["counties"][0]["manufactured_homes_placed_five_year_not_in_permit_counts"]["p50"] = 6
    d = g.diff(before, ok, g.E090_NEW, g.E090_CHANGED)
    assert not d["changed"] and not d["removed"] and not d["new_disallowed"] and d["changed_allowed"] == 3
    bad = json.loads(json.dumps(ok))
    bad["value_gap"]["net_homes_five_year"]["new_permitted"]["p50"] = 81
    d = g.diff(before, bad, g.E090_NEW, g.E090_CHANGED)
    assert d["changed"] == ["value_gap.net_homes_five_year.new_permitted.p50"]
    assert g.diff(before, ok, g.E088_NEW)["changed"]  # without the E-090 list every move is flagged
    # '[*]' is one index, not a wildcard across path segments.
    assert not g._matches("value_gap.counties[*].x.y[*].manufactured_homes_placed_five_year_not_in_permit_counts.p50", g._pats(g.E090_CHANGED))
    assert g._matches("value_gap.counties[3].manufactured_homes_placed_five_year_not_in_permit_counts.p50", g._pats(g.E090_CHANGED))
