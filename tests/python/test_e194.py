"""E-194 (D-397): the reader's parsing, the measure and the registered test on small synthetic cases; no evidence-county
value is read here, and nothing leaves the process."""

from __future__ import annotations

import importlib.util
import io
import json
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("e194", ROOT / "tools/e194_market_balance.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def test_ranks_and_mann_whitney():
    assert m.ranks([3, 1, 2, 2]) == [4.0, 1.0, 2.5, 2.5]
    r = m.mann_whitney_greater([5, 6, 7, 8, 9], [1, 2, 3, 4, 5])
    assert r["u"] == 24.5 and r["rank_biserial"] == 0.96 and r["p_one_sided"] < 0.01
    assert m.mann_whitney_greater([1, 2, 3], [7, 8, 9])["p_one_sided"] > 0.9
    assert m.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0
    assert m.quantile([1, 2, 3, 4, 5], 0.1) == 1.4


def _row(i, short, growth, state="53"):
    return {"geoid": f"{state}{i:03d}", "shortage": short, "surplus": not short, "p50": 1 if short else -1, "units": 1000, "rent_growth": growth,
            "sensitivity_shortage": {"0.04": short, "0.06": short}, "household_growth_only_shortage": short}


def test_van_elteren_and_rule():
    rows = [_row(i, i < 12, (0.2 if i < 12 else 0.0) + i / 1000) for i in range(24)]
    ev = m.evaluate(rows)
    assert ev["result"] == "PASS" and ev["van_elteren"]["strata_used"] == ["53"]
    # one stratum: van Elteren equals the rank-sum test without the continuity correction
    mw = m.mann_whitney_greater([r["rent_growth"] for r in rows if r["shortage"]], [r["rent_growth"] for r in rows if not r["shortage"]])
    assert abs(ev["van_elteren"]["z"] - (mw["u"] - 72) / ((144 / 12 * 25) ** 0.5)) < 1e-3
    assert m.evaluate([dict(r, rent_growth=-r["rent_growth"]) for r in rows])["result"] == "FAIL"
    assert m.evaluate(rows[:15])["result"] == "INSUFFICIENT EVIDENCE"  # only 3 other counties
    # a stratum with one group adds nothing; the pooled minimum still counts every county
    two = rows + [_row(i, True, 0.5, "37") for i in range(5)]
    assert m.evaluate(two)["van_elteren"]["strata_used"] == ["53"]
    rep = ev["reported_not_gating"]
    assert set(rep) >= {"pooled_mann_whitney", "per_state_rank_biserial", "surplus_test", "vacancy_sensitivity", "household_growth_only_classifier",
                        "classifier_agreement", "disagreement_test"}
    assert rep["classifier_agreement"]["share"] == 1.0 and rep["disagreement_test"]["n_balance_only"] == 0
    # the minimum counts the strata the test used: 12 + 12 in WA pass; 5 more short counties in a one-group state do not count
    assert m.evaluate(two)["in_strata_used"] == {"n_shortage": 12, "n_other": 12}
    small = rows[:3] + rows[12:24] + [_row(100 + i, True, 0.5, "37") for i in range(20)]
    assert m.evaluate(small)["result"] == "INSUFFICIENT EVIDENCE"  # 23 short pooled, but the one stratum used (WA) holds 3
    # the app sentence is a fixed rule on the household-growth-only p
    assert ev["app_sentence"] == m.APP_SENTENCE_IF_HOUSEHOLDS_ALSO
    mixed = [dict(r, household_growth_only_shortage=(i % 2 == 0)) for i, r in enumerate(rows)]
    assert m.evaluate(mixed)["app_sentence"] == m.APP_SENTENCE


def test_retry_backs_off_then_raises():
    import urllib.error
    calls, sleeps = [], []
    m.SLEEP = sleeps.append
    def get(url):
        calls.append(url)
        if len(calls) < 3:
            raise urllib.error.HTTPError(url, 503, "busy", None, None)
        return b"ok"
    assert m.fetch_with_retry(get, "https://x.test/a") == b"ok" and sleeps == [2, 4]
    def bad(url):
        raise urllib.error.HTTPError(url, 404, "no", None, None)
    try:
        m.fetch_with_retry(bad, "https://x.test/b")
        raise AssertionError("a 404 is not retried")
    except urllib.error.HTTPError as e:
        assert e.code == 404


def test_marker_in_history(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    for k, v in (("user.email", "tester"), ("user.name", "t"), ("commit.gpgsign", "false"), ("core.hooksPath", "/dev/null")):
        subprocess.run(["git", "-C", str(tmp_path), "config", k, v], check=True)
    (tmp_path / "a").write_text("x")
    subprocess.run(["git", "-C", str(tmp_path), "add", "a"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-q", "-m", "a"], check=True)
    assert not m.marker_in_history(tmp_path)
    (tmp_path / m.STARTED).parent.mkdir(parents=True)
    (tmp_path / m.STARTED).write_text("{}")
    subprocess.run(["git", "-C", str(tmp_path), "add", m.STARTED], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-q", "-m", "marker"], check=True)
    assert m.marker_in_history(tmp_path)


def test_sequence_file_reading():
    look = "File ID,Table ID,Sequence Number,Line Number,Start Position,Total Cells in Table,Total Cells in Sequence,Table Title,Subject Area\n" \
           "ACSSF,B25003,0002,,7,3 CELLS,,TENURE,Housing\nACSSF,B25003,0002,1,,,,Total:,\nACSSF,B25003,0002,2,,,,Owner occupied,\nACSSF,B25003,0002,3,,,,Renter occupied,\n"
    pos = m.lookup_positions(look, ["B25003"])
    assert pos["B25003"]["seq"] == 2 and pos["B25003"]["start"] == 7 and pos["B25003"]["lines"][3] == "Renter occupied"
    geo = "ACSSF,WA,050,00,0000012,,,,,53,001,x\nACSSF,WA,040,00,0000001,,,,,53,,x\n"
    logrec = m.county_logrecnos(geo, "53")
    assert logrec == {"0000012": "53001"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("e20195wa0002000.txt", "ACSSF,2019e5,wa,000,0002,0000012,100,60,40\n")
        z.writestr("m20195wa0002000.txt", "ACSSF,2019m5,wa,000,0002,0000012,5,4,-555555555\n")
    cells = m.seq_cells(buf.getvalue(), logrec)
    e, mo = cells["53001"]
    i = pos["B25003"]["start"] + 3 - 2
    assert e[i] == "40" and m.num(mo[i]) == -555555555


def test_measure_is_seeded_and_signed():
    c19 = {f"B01001_{l:03d}": (100.0, 0.0) for l in range(1, 50)} | {f"B25007_{l:03d}": (10.0, 0.0) for l in range(1, 22)}
    c19 |= {"B25003_001": (1000.0, 0.0), "B25003_003": (400.0, 0.0), "B25004_002": (5.0, 0.0), "B25004_003": (5.0, 0.0)}
    rates = {"acs_2015_2019": {b: 0.5 for b in m.BANDS}, "census_2000": json.loads((ROOT / m.STOCK).read_text())["national_rates"]["census_2000"]}
    a = m.measure("53001", c19, {"B25003_001": (900.0, 0.0)}, 50.0, rates)
    b = m.measure("53001", c19, {"B25003_001": (900.0, 0.0)}, 50.0, rates)
    assert a == b and a["shortage"] and a["parts_p50"]["flow"] == 50.0 and set(a["sensitivity_shortage"]) == {"0.04", "0.06"}
    assert a["parts_p50"]["vacancy"] == round(0.05 * 410 - 5, 1)
    assert not m.measure("53001", c19, {"B25003_001": (900.0, 0.0)}, 1e7, rates)["shortage"]
    gap = dict(c19)
    del gap["B25007_005"]
    assert m.measure("53001", gap, {"B25003_001": (900.0, 0.0)}, 50.0, rates)["missing"] == "input cell B25007_005"
    assert m.measure("53001", c19 | {"B25004_002": (None, 0.0)}, {"B25003_001": (900.0, 0.0)}, 50.0, rates)["missing"] == "input cell B25004_002"


def test_national_rates_from_the_nation_row():
    look = "File ID,Table ID,Sequence Number,Line Number,Start Position,Total Cells in Table,Total Cells in Sequence,Table Title,Subject Area\n" \
           "ACSSF,B01001,0001,,7,49 CELLS,,SEX BY AGE,Age\n" + "".join(f"ACSSF,B01001,0001,{l},,,,x,\n" for l in range(1, 50)) + \
           "ACSSF,B25007,0002,,7,21 CELLS,,TENURE BY AGE,Housing\n" + "".join(f"ACSSF,B25007,0002,{l},,,,x,\n" for l in range(1, 22))
    geo = "ACSSF,US,010,00,0000001,,,,,,,x\nACSSF,US,040,00,0000002,,,,,01,,x\n"
    def z(name, cells):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as f:
            f.writestr(f"e{name}", "ACSSF,2019e5,us,000,0001,0000001," + ",".join(cells) + "\n")
            f.writestr(f"m{name}", "ACSSF,2019m5,us,000,0001,0000001," + ",".join("0" for _ in cells) + "\n")
        return buf.getvalue()
    files = {"Lookup.txt": look.encode(), "g20195us.csv": geo.encode(), "20195us0001000.zip": z("20195us0001000.txt", ["100"] * 49), "20195us0002000.zip": z("20195us0002000.txt", ["10"] * 21)}
    rates = m.national_rates_2019(lambda url: next(v for k, v in files.items() if url.endswith(k)))
    assert rates["25_34"] == 20 / 400 and rates["85_plus"] == 20 / 200  # owner + renter over male + female lines


def test_no_lookahead_rates():
    src = (ROOT / "tools/e194_market_balance.py").read_text()
    assert "current_acs_2020_2024" not in src and "acs_2015_2019" in src
    reg = json.loads((ROOT / m.REGISTRATION).read_text())
    assert "ACS 5-year 2015-2019" in reg["measure"]["vintages"]["national_rates"] and "2020-2024" not in reg["measure"]["headship_gap"]


def _needs_live_tables(*rels: str) -> None:
    """D-438: skip, with the reason printed, where data/processed holds no live copy of these tables (a clean checkout
    builds only fixture tables); on live or mixed data every assertion runs."""
    missing = [r for r in rels if not (ROOT / r).is_file()]
    if missing:
        pytest.skip(f"needs live data: {', '.join(missing)} not built on this checkout (make data-live); fixture mode does not build it")
    prov = ROOT / "data/processed/provenance.json"
    if prov.is_file() and json.loads(prov.read_text()).get("mode") == "fixtures":
        pytest.skip(f"needs live data: data/processed holds fixture tables (make data FIXTURES=1), so {', '.join(rels)} cannot match the SHA-256 pinned from the live tables")


def test_registration_and_pool_agree():
    reg = json.loads((ROOT / m.REGISTRATION).read_text())
    pool = json.loads((ROOT / m.POOL).read_text())
    import hashlib
    assert hashlib.sha256(",".join(pool["counties"]).encode()).hexdigest() == reg["test_set"]["counties_sha256"] == pool["counties_sha256"]
    assert reg["measure"]["vintages"]["permits"].startswith("data/processed/permits_county_annual.parquet")
    assert reg["test"]["alpha"] == m.ALPHA and reg["seed"] == m.SEED
    assert m.DRAWS == 5000 and "5,000 draws" in reg["measure"]["range"]
    assert m.MIN_GROUP == 10 and "at least 10 counties" in reg["test"]["adequacy"]
    assert m.NATURAL_RENTAL_VACANCY == 0.05 and "0.05 x renter_units" in reg["measure"]["rental_vacancy_gap"]
    assert list(m.PERMIT_YEARS) == [2013, 2014, 2015, 2016, 2017] and "2013 to 2017" in reg["measure"]["flow"]
    assert "van Elteren" in reg["test"]["rule"] and "never red" in reg["pass_effect"]
    assert "appended AI-USE-LOG rows" in reg["scoring"]["requires"]
    assert reg["app_sentence"] == m.APP_SENTENCE and reg["app_sentence_if_household_growth_also"] == m.APP_SENTENCE_IF_HOUSEHOLDS_ALSO
    assert reg["green_label"] == "demand ahead of homes added, across the range"
    _needs_live_tables(m.RENT, m.PERMITS_TABLE)
    assert reg["outcome"]["rent_parquet_sha256"] == m.sha(ROOT / m.RENT)
    assert reg["measure"]["permits_table_sha256"] == m.sha(ROOT / m.PERMITS_TABLE)
