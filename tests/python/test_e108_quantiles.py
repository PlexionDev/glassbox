"""E-108 (D-146): full quantiles for city and retrocast outputs (output-only)."""

import json
import random
from pathlib import Path

from pipeline import e056_city_range_bins as e056
from pipeline import retrocast, retrocast_quantiles

ROOT = Path(__file__).resolve().parents[2]


def test_split_quantiles_keeps_the_registered_range_form():
    q = {"p10": 1, "p50": 2, "p90": 3, "quantiles": {"p05": 0, "p10": 1, "p50": 2, "p90": 3, "p95": 4}}
    assert retrocast.split_quantiles(q) == {"forecast_80pct": {"p10": 1, "p50": 2, "p90": 3}, "forecast_quantiles": q["quantiles"]}
    assert retrocast.split_quantiles({"p10": 1, "p50": 2, "p90": 3}) == {"forecast_80pct": {"p10": 1, "p50": 2, "p90": 3}}


def test_city_quantile_rows_reproduce_the_pooled_80_range():
    rng = random.Random(108)
    rows = [{"g": f"c{i % 9}", "s": f"{i % 3:02d}", "o": 2008 + i % 4, "a": rng.randint(0, 400), "m": rng.randint(10, 300),
             "p10": 1.0, "p90": 2.0, "avg5": rng.uniform(5, 80)} for i in range(60)]
    qr = e056.quantile_rows([dict(r) for r in rows])
    ev = e056.evaluate([dict(r) for r in rows])
    assert [r["inside_80"] for r in qr] == [r["pooled"]["cover"] for r in ev["rows"]]
    for r in qr:
        v = list(r["hide_one_city"].values())
        assert len(v) == 19 and v == sorted(v) and 0 <= r["pit"] <= 1


def test_committed_city_quantiles_match_the_committed_e056_file():
    q = json.loads((ROOT / "validation/e056_city_quantiles.json").read_text())
    agg = json.loads((ROOT / "validation/e056_city_range_bins.json").read_text())["all"]
    assert q["coverage"]["80"] == agg["pooled"]["coverage_80"] and q["rows_n"] == agg["binned_vs_pooled"]["rows"]
    assert all(r["draws"]["p10"] == r["backtest_p10"] and r["draws"]["p90"] == r["backtest_p90"] for r in q["rows"])


def test_regeneration_refuses_sealed_and_fresh_cases():
    for case in ("grand_rapids_housing_now_2018", "raleigh_missing_middle_2021", "spokane_x", "montana_x", "smoke_pittsburgh_2016"):
        try:
            retrocast_quantiles.regenerate(case)
        except SystemExit:
            continue
        raise AssertionError(f"{case} was not refused")


def _quantile_objects(x, path=""):
    if isinstance(x, dict):
        if isinstance(x.get("quantiles"), dict):
            yield path, x
        for k, v in x.items():
            yield from _quantile_objects(v, f"{path}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _quantile_objects(v, f"{path}[{i}]")


def test_run_quantiles_agree_with_their_ranges(tmp_path):
    """E-108: a fixture run with scoring years; every nested quantiles object has 19 sorted levels whose p10/p50/p90
    equal its range, and the state five-year totals and scoring-year figures carry them."""
    import subprocess
    import sys
    data = tmp_path / "fx"
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(data)], cwd=ROOT, check=True, capture_output=True)
    od = tmp_path / "out"
    subprocess.run(["node", "cli/run.ts", "--state", "33", "--draws", "60", "--sensitivity", "skip", "--out-dir", str(od),
                    "--data-dir", str(data / "processed"), "--score-years", "2027-2028"], cwd=ROOT, check=True, capture_output=True, text=True)
    run = json.loads((od / "run_33.json").read_text())
    objs = list(_quantile_objects(run))
    assert objs
    for path, r in objs:
        q = r["quantiles"]
        assert list(q) == [f"p{5 * k:02d}" for k in range(1, 20)], path
        assert list(q.values()) == sorted(q.values()), path
        assert all(q[k] == r[k] for k in ("p10", "p50", "p90")), path
        assert list(r)[:3] == ["p10", "p50", "p90"], path  # existing keys first, in their old order
    assert "quantiles" in run["baseline"]["five_year_total"]
    assert "quantiles" in run["score_years"]["baseline"]
    assert "quantiles" in run["score_years"]["scenarios"]["adu_benchmark"]["adu_permits_gross"]
