"""Place data knowledge base (pipeline/kb_place_data.py, D-291) and its R14 check (tools/brief_check.py place_problems)."""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

import pytest

from pipeline import kb_place_data as kb

ROOT = Path(__file__).resolve().parents[2]


def _brief_check():
    spec = importlib.util.spec_from_file_location("brief_check", ROOT / "tools/brief_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_sum_margin_counts_only_largest_zero_margin():
    assert kb.rss([(10, 3), (0, 5), (0, 7), (4, 4)]) == pytest.approx(math.sqrt(9 + 16 + 49))


def test_reliability_thresholds():
    assert kb.reliability(100, 0.149 * 100 * kb.Z90, "ok")[1] == "reliable"
    assert kb.reliability(100, 0.20 * 100 * kb.Z90, "ok")[1] == "caution"
    assert kb.reliability(100, 0.31 * 100 * kb.Z90, "ok")[1] == "low"
    assert kb.reliability(0, 5, "ok")[1] == "not_rated"
    assert kb.reliability(50, 0, "controlled") == (0.0, "reliable")


def test_compare_uses_combined_standard_error():
    a = {"kind": "share", "status": "ok", "v": 0.40, "moe": 0.02}
    s = {"kind": "share", "status": "ok", "v": 0.30, "moe": 0.001}
    assert kb.compare(a, s) == "higher"
    assert kb.compare({**a, "v": 0.31, "moe": 0.05}, s) == "not_different"
    assert kb.compare({**a, "kind": "count"}, s) == "not_compared"
    assert kb.compare({**a, "status": "not_available", "v": None}, s) == "not_available"


def test_annotation_codes_never_become_numbers():
    row = {"B25064_E001": "-666666666", "B25064_M001": "-222222222"}
    assert kb.cell(row, "b25064", 1)[:3] == (None, None, "not_available")
    row = {"B25077_E001": "2000001", "B25077_M001": "-333333333"}
    e, m, status, reason = kb.cell(row, "b25077", 1)
    assert (e, m, status) == (2000001.0, None, "open_interval") and reason
    row = {"B01003_E001": "13018639", "B01003_M001": "-555555555"}
    assert kb.cell(row, "b01003", 1)[:3] == (13018639.0, 0.0, "controlled")


def test_share_margin_uses_proportion_then_ratio_formula():
    spec = ("x_share", "tenure", "share", "b25003", "share", [3], [1], None)
    rows = {"b25003": {"G": {"B25003_E001": "100", "B25003_M001": "10", "B25003_E003": "40", "B25003_M003": "8"}}}
    f = kb.acs_fact(spec, rows, "G")
    p = 0.4
    assert f["v"] == p and f["moe"] == round(math.sqrt(64 - p * p * 100) / 100, 4) and f["basis"] == "derived"
    rows["b25003"]["G"]["B25003_M003"] = "1"  # radicand negative: the ratio formula
    f = kb.acs_fact(spec, rows, "G")
    assert f["moe"] == round(math.sqrt(1 + p * p * 100) / 100, 4)


def test_every_fact_is_described_and_compact_round_trips():
    specs = kb.fact_specs()
    doc = {"geo": {"id": "G", "kind": "county", "name": "n", "code": "42001"}, "history": {},
           "sections": {"tenure": [{"key": "renter_share", "kind": "share", "src": "acs:b25003", "f": "share",
                                    "num": [3], "den": [1], "basis": "derived", "v": 0.3, "moe": 0.01, "cv": 0.02,
                                    "rel": "reliable", "status": "ok", "st": 0.3, "st_moe": 0.0, "vs": "not_different"}]}}
    out = kb.compact(doc, specs)["sections"]["tenure"][0]
    assert out == {"fact": "renter_share", "v": 0.3, "moe": 0.01, "cv": 0.02, "rel": "reliable", "vs": "not_different"}
    assert {s[0] for s in kb.F} <= set(specs)


def _tree(tmp_path: Path, facts: list[dict], state_facts: list[dict]) -> Path:
    base = tmp_path / "app/public/bundles/pa/places"
    (base / "state").mkdir(parents=True)
    (base / "county").mkdir()
    specs = kb.fact_specs()
    (base / "index.json").write_text(json.dumps({"state": "42", "years": [], "facts": specs, "files": ["state/42", "county/42001"],
                                                 "sources": {"acs:b25003": {"file": "missing.dat", "sha256": "0"}}}))
    (base / "state/42.json").write_text(json.dumps({"geo": {"id": "S", "kind": "state", "code": "42"},
                                                    "sections": {"tenure": state_facts}, "history": {}}))
    (base / "county/42001.json").write_text(json.dumps({"geo": {"id": "C", "kind": "county", "code": "42001"},
                                                        "sections": {"tenure": facts}, "history": {}}))
    return tmp_path


def test_r14_place_check_structure(tmp_path):
    bc = _brief_check()
    st = [{"fact": "renter_share", "v": 0.30, "moe": 0.001, "vs": "is_state"}]
    ok = [{"fact": "renter_share", "v": 0.40, "moe": 0.02, "vs": "higher"}]
    assert bc.place_problems(_tree(tmp_path / "a", ok, st), )[0] == []
    wrong_vs = [{"fact": "renter_share", "v": 0.40, "moe": 0.02, "vs": "not_different"}]
    assert any("does not follow" in p for p in bc.place_problems(_tree(tmp_path / "b", wrong_vs, st))[0])
    no_reason = [{"fact": "renter_share", "v": None, "status": "not_available"}]
    assert any("needs a reason" in p for p in bc.place_problems(_tree(tmp_path / "c", no_reason, st))[0])
    unknown = [{"fact": "made_up", "v": 1}]
    assert any("not described" in p for p in bc.place_problems(_tree(tmp_path / "d", unknown, st))[0])


INPUTS = [kb.RAW / "census_acs5_kb" / "ACS20245YR_Table_Shells.txt", kb.RAW / "census_pl_occupancy/pa2020.pl.zip",
          kb.RAW / "census_popest_subcounty/sub-est2025_42.csv", kb.RAW / "census_tiger_sld_2024/tl_2024_42_sldl.zip"]


@pytest.mark.skipif(not all(p.is_file() for p in INPUTS), reason="knowledge base inputs not acquired")
def test_committed_place_files_match_a_rebuild():
    index, files = kb.build()
    assert kb.check_files(index, files) == []
    assert index["geographies"] == {"state": 1, "county": 67, "municipality": 2573, "senate": 50, "house": 203}
    assert index["boundary_check"]["house"]["codes_equal"] and index["boundary_check"]["senate"]["codes_equal"]
