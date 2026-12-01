"""D-444 (Paul, 2026-11-30): California ADU permits read once per release under the narrow rule, summed in memory.

The frozen table holds county x year sums only, its SHA-256 is in the frozen manifest and the ledger, the source points
at it, and the comparison with the earlier table is recorded as a finding (12 county-years differ), not adjusted."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "data/frozen/hcd_apr_adu/ca_adu_county_year.parquet"


def test_frozen_sums_match_the_ledger_and_manifest_and_hold_no_record_level_column():
    sha = hashlib.sha256(FROZEN.read_bytes()).hexdigest()
    m = next(e for e in json.loads((ROOT / "data/frozen/manifest.json").read_text())["files"] if e["source_id"] == "hcd_apr_adu_county")
    assert m["sha256"] == sha and m["pipeline_frozen"] is True
    led = [f for f in json.loads((ROOT / "validation/d444/narrow_fetches.json").read_text())["fetches"] if f["rule"] == "hcd_apr_table_a2"]
    assert len(led) == 1 and sha in led[0]["kept"]
    assert len({f["release"] for f in led}) == len(led)  # one fetch per release
    t = pl.read_parquet(FROZEN)
    assert t.columns == ["county_name", "year", "adu_permits"]


def test_the_comparison_is_recorded_as_a_finding():
    r = json.loads((ROOT / "validation/d444/ca_adu_reproduction.json").read_text())
    assert r["streamed"]["sha256"] == hashlib.sha256(FROZEN.read_bytes()).hexdigest()
    t = pl.read_parquet(FROZEN)
    for d in r["differences"]:
        assert t.filter((pl.col("county_name") == d["county"]) & (pl.col("year") == d["year"]))["adu_permits"].item() == d["streamed"]
    assert len(r["differences"]) == 12 and r["result"].startswith("not identical")


def test_sums_count_only_adu_permits_issued_in_the_report_year():
    from adapters.national import hcd_apr_adu as h
    lines = io.StringIO("CNTY_NAME,YEAR,UNIT_CAT,BP_ISSUE_DT1,NO_BUILDING_PERMITS,APN\n"
                        "Alameda,2022,ADU,2022-03-01,2,123\nAlameda,2022,ADU,2021-12-01,5,124\n"
                        "Alameda,2022,SFD,2022-01-01,1,125\nAlameda,2023,ADU,03/02/2023,1,126\n,2022,ADU,2022-01-01,9,127\n")
    assert h.sum_rows(lines) == {("Alameda", 2022): 2, ("Alameda", 2023): 1}
