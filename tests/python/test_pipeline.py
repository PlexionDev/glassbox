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


def test_user_agent_identifies_the_project_only(monkeypatch):
    from pipeline.http import USER_AGENT, user_agent
    at = "@"  # built at runtime: no literal address in the repo (R5)
    monkeypatch.setenv("GLASSBOX_CONTACT_EMAIL", f"someone{at}example.org")  # a leftover setting is ignored
    assert user_agent() == USER_AGENT and at not in user_agent()


def test_every_request_header_comes_from_the_shared_user_agent():
    """No code path may put an email (or any hand-written agent) in a request header: every User-Agent set in the
    fetch code is pipeline.http.user_agent(), and no fetch module holds an email-like literal (AI-use log 2026-10-17)."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    at = "@"
    email = re.compile(r"[A-Za-z0-9._%+-]+" + at + r"[A-Za-z0-9-]+\.[A-Za-z]{2,}")
    header = re.compile(r"""["']User-Agent["']\s*:\s*([^,}\n]+)""", re.IGNORECASE)
    files = [f for d in ("pipeline", "adapters", "districts", "tools", "cli", "scripts") for f in (root / d).rglob("*")
             if f.suffix in (".py", ".ts", ".sh") and "rules" not in f.parts]
    assert files
    for f in files:
        text = f.read_text(errors="ignore")
        assert not email.search(text), f"{f.relative_to(root)}: email-like literal"
        for m in header.finditer(text):
            assert m.group(1).strip().startswith("user_agent()"), f"{f.relative_to(root)}: User-Agent not from pipeline.http.user_agent()"


def test_partial_run_keeps_other_sources_in_provenance(tmp_path):
    run(tmp_path, fixtures=True)
    prov = run(tmp_path, fixtures=True, only={"treasury_daily_yields"})
    saved = json.loads((tmp_path / "processed/provenance.json").read_text())
    assert {s["id"] for s in saved["sources"]} == {s["id"] for s in load_sources()}
    assert prov["sources"] == saved["sources"]  # the returned record is the merged one
