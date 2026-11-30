"""D-218: LAUS and PPI are frozen at their current vintages; make data reproduces them byte-exactly offline."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from pipeline import run as R

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((ROOT / "data/frozen/manifest.json").read_text())
IDS = {"bls_laus_county", "bls_ppi_residential_inputs", "hcd_apr_adu_county"}  # D-444: the narrow-rule fetch's California ADU sums


def _no_network(*a, **k):
    raise AssertionError("network used")


def test_make_data_reproduces_the_frozen_tables_offline(tmp_path, monkeypatch):
    from pipeline import http
    monkeypatch.setattr(http, "open_url", _no_network)  # every fetch goes through open_url (test_outbound_guard)
    monkeypatch.setattr(R, "download", _no_network)
    prov = R.run(tmp_path, fixtures=False, only=IDS)
    for e in [x for x in MANIFEST["files"] if x.get("pipeline_frozen", True)]:
        out = tmp_path / "processed" / f"{e['table']}.parquet"
        assert hashlib.sha256(out.read_bytes()).hexdigest() == e["sha256"] == hashlib.sha256((ROOT / e["file"]).read_bytes()).hexdigest()
        rec = next(x for x in prov["sources"] if x["id"] == e["source_id"])
        assert rec["status"] == "frozen (D-218)" and rec["output_sha256"] == e["sha256"]
    assert {e["source_id"] for e in MANIFEST["files"] if e.get("pipeline_frozen", True)} == IDS


def test_the_turbo_fhfa_vintage_is_not_a_pipeline_frozen_source():
    """D-240: the FHFA land vintage is read only by cli/turbo-t1.ts; make data never copies it (no 'frozen' key)."""
    import yaml
    src = next(x for x in yaml.safe_load((ROOT / "pipeline/sources.yaml").read_text())["sources"] if x["id"] == "fhfa_land_county")
    assert "frozen" not in src
    e = next(x for x in MANIFEST["files"] if x["source_id"] == "fhfa_land_county")
    assert e["pipeline_frozen"] is False and hashlib.sha256((ROOT / e["file"]).read_bytes()).hexdigest() == e["sha256"]


def test_a_changed_frozen_file_is_refused(tmp_path, monkeypatch):
    e = next(x for x in MANIFEST["files"] if x["source_id"] == "bls_ppi_residential_inputs")
    bad = tmp_path / "bad.parquet"
    shutil.copyfile(ROOT / e["file"], bad)
    bad.write_bytes(bad.read_bytes() + b"x")
    monkeypatch.setattr(R, "ROOT", tmp_path)
    (tmp_path / "data/frozen").mkdir(parents=True)
    (tmp_path / e["file"]).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(bad, tmp_path / e["file"])
    (tmp_path / "data/frozen/manifest.json").write_text(json.dumps(MANIFEST))
    monkeypatch.setattr(R, "FROZEN_MANIFEST", tmp_path / "data/frozen/manifest.json")
    (tmp_path / "processed").mkdir()
    with pytest.raises(SystemExit, match="does not match its SHA-256"):
        R.use_frozen({"id": e["source_id"], "frozen": e["file"], "name": "x", "publisher": "x", "license": "x"}, tmp_path / "processed")


def test_frozen_files_are_within_the_size_rule():
    import yaml
    cfg = yaml.safe_load((ROOT / "tools/rules/config.yaml").read_text())
    for e in MANIFEST["files"]:
        assert (ROOT / e["file"]).stat().st_size <= cfg["max_file_bytes"]
