"""OpenFEMA NFIP county aggregates: aggregation, suppression and the committed fixture."""

import json
from pathlib import Path

import polars as pl

from adapters.national import openfema_nfip as m

SAMPLE = Path("data/sample/openfema_nfip_policies")
SOURCE = {
    "id": "openfema_nfip_policies",
    "fetch": {"window_start": "2025-09-01", "window_end": "2026-09-01", "pages": {"PA": 6, "NH": 2}},
}


def _policy(occ, zone, cost, risk, cov, geoid):
    return {"occupancyType": occ, "ratedFloodZone": zone, "policyCost": cost, "fullRiskPremium": risk,
            "totalBuildingInsuranceCoverage": cov, "censusGeoid": geoid}


def test_files_filter_by_state_and_window():
    urls = dict((n, u) for u, n in m.files(SOURCE))
    assert "nfip_PA_005.json" in urls and "nfip_NH_001.json" in urls and m.DATASET_FILE in urls
    u = urls["nfip_PA_001.json"]
    assert u.startswith("https://www.fema.gov/api/open/v3/NfipPolicies?")  # v3; v2 is retired
    assert "propertyState%20eq%20%27PA%27" in u and "%242025-09-01" not in u and "2025-09-01" in u and "%24skip=10000" in u.replace("$", "%24")


def test_aggregation_from_raw_pages(tmp_path):
    rows = (
        [_policy(11, "AE", 1000 + i, 2000, 100_000, "420030001001") for i in range(10)]   # SF, A: n=10 kept
        + [_policy(11, "VE", 5000, 6000, 250_000, "420030001001") for _ in range(9)]       # n=9: suppressed
        + [_policy(13, "X", 3000, 7000, 500_000, "420030001001") for _ in range(10)]       # 5+, X
        + [_policy(11, "B", 800, 1200, 200_000, "420110001001") for _ in range(10)]        # other county, X
        + [_policy(14, "AE", 900, 900, 50_000, "420030001001") for _ in range(20)]         # mobile home: out of scope
        + [_policy(11, "AE", 0, 900, 50_000, "420030001001") for _ in range(20)]          # zero cost: dropped
    )
    (tmp_path / "nfip_PA_000.json").write_text(json.dumps({"NfipPolicies": rows}))
    (tmp_path / m.DATASET_FILE).write_text(json.dumps({"DataSets": [{"lastDataSetRefresh": "2026-09-09T18:03:47.071Z"}]}))
    df = m.clean(tmp_path, {"fetch": {**SOURCE["fetch"], "pages": {"PA": 2}}})
    assert df["data_as_of"].unique().to_list() == ["2026-09-09"]
    c = df.filter(pl.col("geoid") == "42003", pl.col("occupancy") == "sf").row(0, named=True)
    assert (c["zone_group"], c["n_policies"], c["median_policy_cost"]) == ("A", 10, 1004.5)
    assert c["cost_per_1k_coverage"] == round(sum(1000 + i for i in range(10)) / 1_000_000 * 1000, 2)
    assert df.filter(pl.col("zone_group") == "V").is_empty()  # n < 10 suppressed
    assert set(df["occupancy"]) == {"sf", "5plus"}
    assert df.filter(pl.col("geoid") == "42000", pl.col("occupancy") == "sf", pl.col("zone_group") == "X").height == 1
    assert (df["n_policies"] >= 10).all()


def test_fixture_pennsylvania_and_new_hampshire():
    df = m.clean(SAMPLE, SOURCE)
    assert df.columns[:7] == m.COLUMNS
    assert (df["n_policies"] >= m.MIN_CELL).all()  # small cells never published
    assert set(df["occupancy"]) <= {"sf", "2_4", "5plus"} and set(df["zone_group"]) <= {"V", "A", "X"}
    assert df["data_as_of"].unique().to_list() == ["2026-09-09"]
    a = df.filter(pl.col("geoid") == "42003", pl.col("occupancy") == "sf")
    a_a, a_x = (a.filter(pl.col("zone_group") == z).row(0, named=True) for z in ("A", "X"))
    # Allegheny County single-family, policies effective 2025-09-01..2026-08-31 (OpenFEMA v3).
    assert (a_a["n_policies"], a_a["median_policy_cost"]) == (1033, 1628.0)
    assert (a_x["n_policies"], a_x["median_policy_cost"]) == (596, 745.5)
    assert a_a["median_policy_cost"] > 2 * a_x["median_policy_cost"]  # SFHA costs far more than X
    nh = df.filter(pl.col("geoid") == "33015", pl.col("occupancy") == "sf", pl.col("zone_group") == "V").row(0, named=True)
    assert nh["n_policies"] == 113 and nh["median_policy_cost"] == 1491.0
    lee = {r["zone_group"]: r for r in df.filter(pl.col("geoid") == "12071", pl.col("occupancy") == "sf").iter_rows(named=True)}
    # Lee County FL (Cape Coral, Ian), single-family: V costs ~4x X, matching the OpenFEMA v3 query.
    assert (lee["V"]["n_policies"], lee["V"]["median_policy_cost"]) == (589, 4589.0)
    assert (lee["A"]["n_policies"], lee["A"]["cost_per_1k_coverage"]) == (54362, 11.13)
    assert lee["V"]["median_policy_cost"] > 3.5 * lee["X"]["median_policy_cost"]
    assert df.filter(pl.col("geoid") == "12086", pl.col("occupancy") == "sf", pl.col("zone_group") == "A")["n_policies"][0] == 134912
    assert df.filter(pl.col("geoid") == "42000").height > 0  # state fallback rows present
    pa = df.filter(pl.col("geoid").str.starts_with("42") & (pl.col("geoid") != "42000"))["geoid"].n_unique()
    assert pa >= 60 and df.filter(pl.col("geoid").str.starts_with("12"))["geoid"].n_unique() >= 60
