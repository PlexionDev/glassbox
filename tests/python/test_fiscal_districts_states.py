"""District public budgets for every state (D-545, f7 fiscal lane): the parts loader reads any state's dump, refuses a
dump that is not from the published run, and every committed district file is the one its fiscal output names, passes
its identity check and comes from the published run."""
from __future__ import annotations

import array
import hashlib
import json
from pathlib import Path

import pytest

from pipeline import fiscal as F
from pipeline import fiscal_parts as FP

ROOT = Path(__file__).resolve().parents[2]


def _dump(d: Path, fips: str, run_id: str, n: int = 4) -> None:
    d.mkdir(parents=True)
    parts = [{"chamber": "lower", "scenario": "baseline_homes_permitted", "district": "001", "county": f"{fips}001"},
             {"chamber": "upper", "scenario": "baseline_homes_permitted", "district": "01", "county": f"{fips}001"}]
    a = array.array("f", [1.0, 2.0, 3.0, 4.0] * len(parts))
    (d / f"district_parts_{fips}.f32").write_bytes(a.tobytes())
    (d / f"district_parts_{fips}.json").write_text(json.dumps({"run_id": run_id, "draws": n, "data": f"district_parts_{fips}.f32", "parts": parts}))


def _extract(root: Path, usps: str, run_id: str) -> None:
    p = root / F.EXTRACTS / f"{usps}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"run_id": run_id}))


def test_loader_reads_a_non_pennsylvania_dump(tmp_path):
    _extract(tmp_path, "ks", "abc")
    _dump(tmp_path / "parts" / "official_current", "20", "abc")
    got = F.load_parts(tmp_path / "parts", ("official_current",), "20", tmp_path)
    assert got["official_current"]["run_id"] == "abc"
    assert list(got["official_current"]["parts"][("baseline_homes_permitted", "lower", "001", "20001")]) == [1.0, 2.0, 3.0, 4.0]
    # a Pennsylvania-named dump is not read for Kansas
    assert F.load_parts(tmp_path / "parts", ("official_current",), "42", tmp_path) == {}


def test_loader_refuses_a_dump_from_another_run(tmp_path):
    _extract(tmp_path, "ks", "published")
    _dump(tmp_path / "parts" / "official_current", "20", "other")
    with pytest.raises(ValueError, match="not the published run"):
        F.load_parts(tmp_path / "parts", ("official_current",), "20", tmp_path)


def test_parts_maker_refuses_montana():
    with pytest.raises(SystemExit):
        FP.one("30", None)


def test_rerun_command_follows_the_extract():
    assert FP.remake_command("20", {"_extract": {"remake": "node cli/run.ts --state 20 --sensitivity skip (model-freeze-3 medians and ranges; D-345)"}}) == \
        ["node", "cli/run.ts", "--state", "20", "--sensitivity", "skip"]
    assert FP.remake_command("33", {"_extract": {"remake": "make briefs-runs"}}) == ["node", "cli/run.ts", "--state", "33"]
    with pytest.raises(ValueError):
        FP.remake_command("20", {"_extract": {"remake": "node cli/run.ts --state 18 --sensitivity skip"}})


def _with_districts():
    for p in sorted((ROOT / "validation/fiscal").glob("fiscal_*.json")):
        doc = json.loads(p.read_text())
        for key, sc in doc["scenarios"].items():
            if (sc.get("districts") or {}).get("file"):
                yield doc, key, sc


@pytest.mark.parametrize("fips", sorted({d["state_fips"] for d, _, _ in _with_districts()}))
def test_committed_district_files_are_named_checked_and_from_the_published_run(fips):
    usps = F.USPS[fips]
    ext = json.loads((ROOT / F.EXTRACTS / f"{usps}.json").read_text())
    for doc, key, sc in _with_districts():
        if doc["state_fips"] != fips:
            continue
        blk = sc["districts"]
        p = ROOT / blk["file"]
        assert p.is_file(), blk["file"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == blk["sha256"]
        assert blk["identity"]["pass"] is True and blk["label"] == F.DISTRICT_LABEL
        body = json.loads(p.read_text())
        assert body["lower"] or body["upper"], f"{blk['file']}: no district (Nebraska has one chamber)"
        src = body["parts_source"]
        if src["run"] == "official_current" and fips != "42":  # PA: the lever grid's own record (D-402)
            assert src["run_id"] == ext["run_id"], f"{blk['file']}: parts from run {src['run_id']}, published {ext['run_id']}"
        bundle = ROOT / "app/public/bundles" / usps / "fiscal_districts" / f"{key}.json"
        assert bundle.is_file(), f"{bundle} missing: rerun node app/scripts/build-fiscal.ts"
        assert "Legislative district amounts" not in " ".join(doc["not_available"])


def test_dc_has_no_district_budgets():
    """Coordinator: Washington, D.C. has no state legislature, so no district parts and no district figures."""
    p = ROOT / "validation/fiscal/fiscal_11.json"
    if p.is_file():
        assert not any((sc.get("districts") or {}).get("file") for sc in json.loads(p.read_text())["scenarios"].values())
    assert not (ROOT / "app/public/bundles/dc/fiscal_districts").exists()
