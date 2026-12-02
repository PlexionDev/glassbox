"""D-342 (ruling 6): four sources whose terms clear can no longer be fetched afresh by script, because the guard now
refuses them (fema.gov robots disallow an AI agent on the NRI and OpenFEMA paths; services.arcgis.com and www.bts.gov
answer robots with HTTP 403; data.ca.gov robots disallow /api/ and /datastore/; checked 2026-11-07, D-340).

This test shows, with no network, that `make data` (pipeline.run.run) marks each such source limited and keeps the
stored table byte for byte, so every output built from it is unchanged. The guard's refusal is mocked at
pipeline.source_access.check, the call every fetch makes before any request (pipeline/http.py open_url); building a
request after it fails the test. Nothing here works around a robots rule or a 403: the refusal is final.
"""

from __future__ import annotations

import importlib
import json
import pytest

from pipeline import http as H
from pipeline import run as R
from pipeline import source_access as A

REFUSED = {
    "fema_nri_county": "www.fema.gov robots disallow an AI agent on the NRI download path",
    "openfema_nfip_policies": "www.fema.gov robots disallow an AI agent on the OpenFEMA path",
}
# D-447 (Paul, 2026-12-01): bts_ntm_rail_stops left this list and the registry: services.arcgis.com and www.bts.gov still
# answer robots with HTTP 403, and rail stops now come from the NTD Facility Inventory (tests/python/test_ntd_rail_stations.py)
# D-444 (Paul, 2026-11-30): hcd_apr_adu_county left this list: data.ca.gov's API is still refused, but the same Table A2
# file is read once per release under the narrow rule (pipeline/source_access.py NARROW_FILES) and the county x year
# sums are a frozen input (tests/python/test_ca_adu_narrow.py)


def _table(source: dict) -> str:
    return source.get("table") or importlib.import_module(source["adapter"]).TABLE


@pytest.fixture
def no_network(monkeypatch):
    def refuse(url: str, *a, **k):
        raise A.AccessRefused(f"{url}: refused by the guard (test, D-342)")

    def boom(*a, **k):
        raise AssertionError("a connection was opened: the guard should have refused before any request")

    monkeypatch.setattr(A, "check", refuse)
    monkeypatch.setattr(H, "request", boom)  # built only after the guard passes (pipeline/http.py open_url)


def test_the_four_sources_are_registered_and_not_frozen():
    by = {s["id"]: s for s in R.load_sources()}
    for sid in REFUSED:
        assert sid in by, sid
        assert not by[sid].get("frozen"), f"{sid}: a frozen source never reaches the guard"
        assert by[sid].get("license_status") == "conditional-documented", sid


@pytest.mark.parametrize("sid", sorted(REFUSED))
def test_make_data_marks_a_refused_source_limited_and_keeps_its_table(sid, tmp_path, no_network):
    source = next(s for s in R.load_sources() if s["id"] == sid)
    proc = tmp_path / "processed"
    proc.mkdir()
    table = _table(source)
    stored = proc / f"{table}.parquet"
    stored.write_bytes(b"PAR1 stored table, fetched before the guard refused (test bytes) PAR1")
    before = stored.read_bytes()
    old = {"id": sid, "name": source["name"], "files": [{"url": "https://example.invalid/as-fetched", "sha256": "x"}],
           "table": table, "output_sha256": "y", "fetched_at": "2026-10-15T00:00:00+00:00"}
    (proc / "provenance.json").write_text(json.dumps({"mode": "live", "sources": [old]}))

    R.run(tmp_path, fixtures=False, only={sid})

    assert stored.read_bytes() == before, f"{sid}: the stored table changed"
    rec = next(x for x in json.loads((proc / "provenance.json").read_text())["sources"] if x["id"] == sid)
    assert rec["status"] == "limited (D-217)" and "refused by the guard" in rec["reason"]
    assert rec["output_sha256"] == "y" and rec["files"] == old["files"] and rec["fetched_at"] == old["fetched_at"]
    assert sorted(p.name for p in proc.iterdir()) == sorted(["provenance.json", stored.name])
