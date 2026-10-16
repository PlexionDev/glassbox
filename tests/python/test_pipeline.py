"""End-to-end pipeline run in fixture mode, plus the personal-data guard."""

import json

import polars as pl

from pipeline.pii import drop_pii_columns
from pipeline.run import load_sources, run


def test_fixture_run_writes_every_table_with_provenance(tmp_path):
    prov = run(tmp_path, fixtures=True)
    assert prov["mode"] == "fixtures"
    assert [s["id"] for s in prov["sources"]] == [s["id"] for s in load_sources()]
    for s in prov["sources"]:
        out = tmp_path / "processed" / f"{s['table']}.parquet"
        assert out.exists() and s["rows"] > 0
        assert all(len(f["sha256"]) == 64 for f in s["files"])
    saved = json.loads((tmp_path / "processed/provenance.json").read_text())
    assert saved["sources"][0]["license"].startswith("Public domain")


def test_fixture_run_is_deterministic(tmp_path):
    a = run(tmp_path / "a", fixtures=True)
    b = run(tmp_path / "b", fixtures=True)
    assert [s["output_sha256"] for s in a["sources"]] == [s["output_sha256"] for s in b["sources"]]


def test_pii_columns_are_dropped():
    # Connecticut's CAMA layer, for example, publishes owner names and mailing addresses.
    df = pl.DataFrame({"Link": ["1"], "Owner": ["X"], "Co-Owner": ["Y"], "Mailing Address": ["Z"],
                       "Zone": ["R-1"], "owner_name": ["W"]})
    assert drop_pii_columns(df).columns == ["Link", "Zone"]


def test_aggregate_owner_statistics_are_kept():
    # Review finding: a prefix match would have dropped census aggregates.
    df = pl.DataFrame({"owner_occupied_units": [10], "Owner": ["X"]})
    assert drop_pii_columns(df).columns == ["owner_occupied_units"]


def test_every_source_has_an_adapter_with_the_interface():
    import importlib
    for s in load_sources():
        mod = importlib.import_module(s["adapter"])
        assert callable(mod.files) and callable(mod.clean) and isinstance(mod.TABLE, str)
        assert all(url.startswith("https://") for url, _ in mod.files(s))


def test_contact_email_is_optional(monkeypatch):
    from pipeline.http import USER_AGENT, user_agent
    monkeypatch.delenv("GLASSBOX_CONTACT_EMAIL", raising=False)
    assert user_agent() == USER_AGENT
    at = "@"  # built at runtime: no literal address in the repo (R5)
    monkeypatch.setenv("GLASSBOX_CONTACT_EMAIL", f"someone{at}example.org")
    assert user_agent().endswith(f"; someone{at}example.org)")


def test_partial_run_keeps_other_sources_in_provenance(tmp_path):
    run(tmp_path, fixtures=True)
    prov = run(tmp_path, fixtures=True, only={"treasury_daily_yields"})
    saved = json.loads((tmp_path / "processed/provenance.json").read_text())
    assert {s["id"] for s in saved["sources"]} == {s["id"] for s in load_sources()}
    assert prov["sources"] == saved["sources"]  # the returned record is the merged one
