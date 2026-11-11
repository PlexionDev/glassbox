"""E-194 (D-397): the reader's parsing, the measure and the registered test on small synthetic cases; no evidence-county
value is read here, and nothing leaves the process."""

from __future__ import annotations

import importlib.util
import io
import json
import zipfile
from pathlib import Path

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


def test_evaluate_rule_and_adequacy():
    rows = [{"geoid": f"53{i:03d}", "shortage": i < 12, "p50": 1 if i < 12 else -1, "units": 1000, "rent_growth": (0.2 if i < 12 else 0.0) + i / 1000} for i in range(24)]
    assert m.evaluate(rows)["result"] == "PASS"
    assert m.evaluate([dict(r, rent_growth=-r["rent_growth"]) for r in rows])["result"] == "FAIL"
    assert m.evaluate(rows[:15])["result"] == "INSUFFICIENT EVIDENCE"  # only 3 other counties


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
    assert a == b and a["shortage"] and a["parts_p50"]["flow"] == 50.0
    assert a["parts_p50"]["vacancy"] == round(0.05 * 410 - 5, 1)
    assert not m.measure("53001", c19, {"B25003_001": (900.0, 0.0)}, 1e7, rates)["shortage"]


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


def test_registration_and_pool_agree():
    reg = json.loads((ROOT / m.REGISTRATION).read_text())
    pool = json.loads((ROOT / m.POOL).read_text())
    import hashlib
    assert hashlib.sha256(",".join(pool["counties"]).encode()).hexdigest() == reg["test_set"]["counties_sha256"] == pool["counties_sha256"]
    assert reg["measure"]["vintages"]["permits"].startswith("data/processed/permits_county_annual.parquet")
    assert reg["test"]["alpha"] == m.ALPHA and reg["seed"] == m.SEED
