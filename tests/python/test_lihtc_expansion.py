"""Federal LIHTC expansion line (pipeline/lihtc_expansion.py, model/src/lihtc.ts; E-116, D-149): record cleaning, the
ceiling formula, the check's pass rule on synthetic data, the line's inputs, and the guard that every other field is
byte-identical with and without the line."""

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline import lihtc_expansion as m

ROOT = Path(__file__).resolve().parents[2]
ABBR = {v: k for k, v in m.POSTAL.items()}


def _pops() -> dict[str, dict[int, int]]:
    return {s: {y: 500_000 + 200_000 * i + 1_000 * (y - 2011) for y in range(2010, 2019)} for i, s in enumerate(m.STATES)}


def _rec(st: str, alloc: int, homes: int, lag: int = 2, credit: int = 2, bond: int = 2, typ: int = 1, county: int = 1) -> dict:
    return {"HUD_ID": f"{st}{alloc}{homes}{lag}", "PROJ_ST": ABBR[st], "STATE2KX": st, "CNTY2KX": county, "ALLOCAMT": 1000.0 * homes,
            "N_UNITS": homes, "LI_UNITS": homes, "YR_PIS": alloc + lag, "YR_ALLOC": alloc, "BOND": bond, "CREDIT": credit, "TYPE": typ}


def _records(pops, respond: bool, per: int = 50, c0: float = 60_000.0, lag: int = 2) -> list[dict]:
    """National new-construction 9% homes = ceiling(y) / c(y), c growing 3% a year with a small alternating wobble;
    without `respond`, 2018-2019 homes stay at the level the ceiling would give without the 1.125."""
    recs = []
    for y in range(2011, 2020):
        ceil = sum(m.ceiling(y, pops[s][y - 1]) for s in m.STATES) / (1.125 if (y >= 2018 and not respond) else 1.0)
        homes = ceil / (c0 * math.exp(0.03 * (y - 2015) + (0.02 if y % 2 else -0.02)))
        n = round(homes / per)
        for k in range(n):
            recs.append(_rec(m.STATES[k % len(m.STATES)], y, per, lag=lag))
    return [r for r in (m.clean(x) for x in recs) if r]


def test_clean_reads_codes_and_drops_bad_years_and_places():
    r = m.clean(_rec("42", 2015, 80, credit=2, bond=2, typ=1, county=3))
    assert r["state"] == "42" and r["county"] == "42003" and r["nine"] and r["new"] and not r["bond"] and r["homes"] == 80
    assert m.clean({**_rec("42", 2015, 80), "PROJ_ST": "PR"}) is None
    x = m.clean({**_rec("42", 2015, 80), "YR_ALLOC": 8888, "N_UNITS": None, "BOND": 1, "CREDIT": 1})
    assert x["alloc"] is None and x["homes"] == 80 and x["bond"] and not x["nine"]
    assert not m.clean({**_rec("42", 2015, 80), "BOND": 1})["nine"]  # a bond-financed project is not a 9% project


def test_ceiling_formula_and_amounts():
    assert m.ceiling(2015, 1_000_000) == 2_680_000  # small-state minimum binds
    assert m.ceiling(2015, 10_000_000) == pytest.approx(23_000_000)
    assert m.AMOUNTS[2018][0] == pytest.approx(2.70) and m.AMOUNTS[2019][0] == pytest.approx(2.45 * 1.125)
    assert m.AMOUNT_2026[0] == pytest.approx(3.05 * 1.12) and m.AMOUNT_2026[1] == pytest.approx(3_530_000 * 1.12)
    assert m.ADDED_SHARE * m.AMOUNT_2026[0] == pytest.approx(0.12 * 3.05)


def test_parse_nst_reads_states_and_refuses_missing():
    head = "SUMLEV,REGION,DIVISION,STATE,NAME,POPESTIMATE2024,POPESTIMATE2025\n"
    rows = "".join(f"040,1,1,{s},X,{100 + i},{200 + i}\n" for i, s in enumerate(m.STATES))
    d = m.parse_nst((head + "010,0,0,00,US,1,1\n" + rows).encode(), [2025])
    assert len(d) == 51 and d["01"][2025] == 200
    with pytest.raises(ValueError):
        m.parse_nst((head + rows.split("\n", 1)[1]).encode(), [2025])


def test_ols_recovers_a_line():
    f = m.ols([0, 1, 2, 3], [1.0, 1.5, 2.0, 2.5])
    assert f["g"] == pytest.approx(0.5) and f["a"] == pytest.approx(1.0) and f["s"] == pytest.approx(0.0, abs=1e-12)


def test_check_passes_when_homes_respond_and_fails_when_they_do_not():
    pops = _pops()
    ok = m.run_check(_records(pops, respond=True), pops, complete_pis=2022)
    assert ok["evaluable"] and ok["result"] == "PASS" and ok["closer_to_with_increase"]
    flat = m.run_check(_records(pops, respond=False), pops, complete_pis=2022)
    assert flat["result"] == "FAIL" and not flat["closer_to_with_increase"]
    assert ok["estimated_with_increase"]["p50"] > ok["estimated_without_increase"]["p50"] * 1.1


def test_check_not_evaluable_with_few_projects():
    pops = _pops()
    few = m.run_check(_records(pops, respond=True, per=5000), pops, complete_pis=2022)
    assert not few["evaluable"] and few["result"] == "not evaluable" and "fewer than" in few["reason"]


def test_check_not_evaluable_when_the_extract_ends_before_lag_3_and_reports_the_diagnostic():
    # E-116 amendment: the reachable extract is complete through placed-in-service 2019 only.
    pops = _pops()
    r = m.run_check(_records(pops, respond=True, lag=1), pops)
    assert r["result"] == "not evaluable" and "complete only through placed-in-service 2019" in r["reason"]
    d = r["diagnostic_lag_0_1_reported_not_gating"]
    assert d["year_check"] == 2018 and d["max_lag"] == 1 and "estimated_with_increase" in d


def test_build_line_inputs():
    pops = _pops()
    recs = _records(pops, respond=True)
    recs += [m.clean(_rec("42", 2012, 120, lag=l, bond=1, credit=1)) for l in (0, 1, 2)]  # placed 2012-2014: lags only
    recs += [m.clean(_rec("42", 2015, 30, lag=2, bond=1, credit=1))]  # placed 2017, inside the 2015-2019 bond window
    recs += [m.clean({**_rec("42", 2016, 30, bond=1, credit=1), "YR_PIS": 2020})]  # placed 2020: outside it
    pop25 = {s: v[2018] for s, v in pops.items()}
    line = m.build_line(recs, pops, pop25, 1.4)
    for st, row in line["states"].items():
        assert abs(sum(row["lag9"]) - 1) < 1e-9 and abs(sum(row["lag4"]) - 1) < 1e-9
        assert row["added_credits_per_year"] == pytest.approx(m.ADDED_SHARE * max(m.AMOUNT_2026[0] * pop25[st], m.AMOUNT_2026[1]), rel=1e-6)
        assert row["ln_credits_per_home_sd"] >= m.SD_COST and 0 <= row["pooling"]["weight"] < 1
        assert row["bond_uptake"] == m.BOND_UPTAKE
    assert line["states"]["42"]["bond_homes_per_year"] == pytest.approx(30 / 5)
    assert line["last_fit_year"] == 2016 and line["complete_placed_in_service_through"] == 2019
    assert line["states"]["42"]["county_share"] == {"42001": 1.0}
    assert 0 < line["f3"] <= 1


def test_committed_files_shape():
    # E-116 not adopted (D-149): the built inputs and the check are kept for audit in validation/experiments/e116/.
    p, c = ROOT / "validation/experiments/e116/line_inputs_not_adopted.json", ROOT / "validation/experiments/e116/check.json"
    d, k = json.loads(p.read_text()), json.loads(c.read_text())
    assert d["label"] == "federal LIHTC expansion (current law from 2026)" and set(m.STATES) <= set(d["states"])
    for row in d["states"].values():
        assert row["added_credits_per_year"] > 0 and row["ln_credits_per_home_sd"] > 0 and row["bond_homes_per_year"] >= 0
        assert abs(sum(row["lag9"]) - 1) < 1e-6 and abs(sum(row["lag4"]) - 1) < 1e-6
    assert k["experiment"] == "E-116" and k["result"] == "not evaluable" and k["complete_placed_in_service_through"] == 2019
    assert k["data_quality"]["by_state"]["PA"]["share_allocation_after_placed_in_service"] > 0.5  # why the line was not adopted
    assert d["sources"]["hud_lihtc"]["sha256"] == k["sources"]["hud_lihtc"]["sha256"]


NEW_KEYS = {"federal_lihtc_expansion_current_law_from_2026", "total_with_federal_lihtc_expansion"}
COUNTY_KEY = "federal_lihtc_expansion_five_year_not_in_permit_baseline"
PERMIT_KEYS = ["definition", "total", "new_permitted", "vacant_returned_net"]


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


def test_every_other_field_byte_identical_with_and_without_lihtc_line(tmp_path):
    # E-116 not adopted (D-149): the line is opt-in (--lihtc-line); the guard runs on the committed audit copy of its inputs.
    src = "validation/experiments/e116/line_inputs_not_adopted.json"
    data = tmp_path / "fx"
    subprocess.run([sys.executable, "-m", "pipeline.run", "--fixtures", "--data-dir", str(data)], cwd=ROOT, check=True, capture_output=True)
    outs, texts = {}, {}
    for tag, extra in (("with", ["--lihtc-line", "--lihtc-line-file", src]), ("without", [])):
        od = tmp_path / tag
        r = subprocess.run(["node", "cli/run.ts", "--state", "33", "--draws", "60", "--sensitivity", "skip", "--out-dir", str(od),
                            "--data-dir", str(data / "processed"), *extra], cwd=ROOT, check=True, capture_output=True, text=True)
        outs[tag], texts[tag] = json.loads((od / "run_33.json").read_text()), r.stdout
    w, wo = outs["with"], outs["without"]
    nh_w, nh_wo = w["value_gap"]["net_homes_five_year"], wo["value_gap"]["net_homes_five_year"]
    assert NEW_KEYS <= set(nh_w) and not (NEW_KEYS & set(nh_wo))
    assert json.dumps({k: nh_w[k] for k in PERMIT_KEYS}) == json.dumps({k: nh_wo[k] for k in PERMIT_KEYS})
    assert json.dumps(w["baseline"]) == json.dumps(wo["baseline"])
    assert json.dumps(_strip(w), sort_keys=True) == json.dumps(_strip(wo), sort_keys=True)
    line = nh_w["federal_lihtc_expansion_current_law_from_2026"]
    # E-108: run outputs carry full quantiles; every quantile field is compared with and without the line.
    def quantile_fields(x, path=""):
        if isinstance(x, dict):
            return {k2: v2 for k, v in x.items() for k2, v2 in quantile_fields(v, f"{path}.{k}").items()} | ({path: x["quantiles"]} if "quantiles" in x else {})
        if isinstance(x, list):
            return {k2: v2 for i, v in enumerate(x) for k2, v2 in quantile_fields(v, f"{path}[{i}]").items()}
        return {}
    qw, qwo = quantile_fields(_strip(w)), quantile_fields(_strip(wo))
    assert qw and json.dumps(qw, sort_keys=True) == json.dumps(qwo, sort_keys=True)
    bt = wo["baseline"]["five_year_total"]
    assert line["label"] == "federal LIHTC expansion (current law from 2026)"
    assert all(nh_w["new_permitted"][q] == bt[q] for q in ("p10", "p50", "p90"))
    assert line["five_year"]["p10"] >= 0 and line["five_year"]["p10"] <= line["five_year"]["p50"] <= line["five_year"]["p90"]
    assert sorted(line["by_year"]) == [str(y) for y in range(2027, 2032)]
    extra_lines = [l for l in texts["with"].splitlines() if "Federal LIHTC expansion" in l]
    assert len(extra_lines) == 1 and "not in the permit baseline" in extra_lines[0]
    volatile = ("Glassbox run", "Reproduce run", "Full result")
    keep = lambda t: [l for l in t.splitlines() if l not in extra_lines and not any(v in l for v in volatile)]  # noqa: E731
    assert keep(texts["with"]) == keep(texts["without"])
