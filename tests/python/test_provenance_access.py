"""Every URL in committed fetch provenance passes the current access gate (D-444), checked offline.

The statute register's sources (D-105) were captured with curl outside the gate. pipeline/law/provenance_replay.py
replayed each through pipeline.source_access.check() (check only: robots.txt read through pipeline.http, no recorded URL
fetched) and recorded every host's robots rules as read in validation/provenance_access_replay.json. Here the same
check() runs again on every URL now in the register, with those recorded rules and the network shut, so a change to the
gate's code, its terms registry or the register is caught. Strict (coordinator ruling 2026-11-27): any refused URL fails,
and so does a URL whose host has no reviewed terms basis (check() refuses it) or whose robots rules the record never read
(rerun the replay); Texas and Idaho legislature URLs (withdrawn) fail always.
"""

from __future__ import annotations

import importlib.util
import json
import urllib.robotparser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("provenance_access_replay", ROOT / "pipeline/law/provenance_replay.py")
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)
RECORD = json.loads((ROOT / "validation/provenance_access_replay.json").read_text())
WITHDRAWN_HOSTS = {"capitol.texas.gov", "legislature.idaho.gov"}


@pytest.fixture()
def offline_gate(monkeypatch):
    from pipeline import http, source_access

    def no_network(*a, **k):
        raise RuntimeError("network shut in this test: the host's robots rules are not in the replay record")
    monkeypatch.setattr(http, "open_url", no_network)
    robots, texts = {}, {}
    for key, h in RECORD["hosts"].items():
        if "refused" in h:
            robots[key] = source_access.AccessRefused(h["refused"])
        else:
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(h["robots"].splitlines())
            robots[key], texts[key] = rp, h["robots"]
    monkeypatch.setattr(source_access, "_ROBOTS", robots)
    monkeypatch.setattr(source_access, "_ROBOTS_TEXT", texts)
    monkeypatch.setattr(source_access, "_GATED", {})
    source_access.registry.cache_clear()
    yield source_access
    source_access.registry.cache_clear()


def test_every_statute_register_url_passes_the_gate(offline_gate):
    items = replay.collect("statute")
    assert len(items) > 50
    replay.register(items)
    problems = []
    for it in items:
        v, why = replay.verdict(it["url"], long_delay_ok=True)  # statute texts are fetched at the host's own pace
        if v == "allowed":
            continue
        if v == "unavailable" or "network shut" in why:
            problems.append(f"{it['id']} {it['url']}: host not in the replay record; rerun pipeline/law/provenance_replay.py")
        else:
            problems.append(f"{it['id']} {it['url']}: refused by the gate: {why}")
    assert problems == []
    assert RECORD["refused"] == [] and RECORD["counts"]["refused"] == 0


def test_no_withdrawn_texas_or_idaho_source_remains():
    from urllib.parse import urlparse
    left = [it["url"] for it in replay.collect("statute") if urlparse(it["url"]).hostname in WITHDRAWN_HOSTS]
    assert left == []
    reg = json.loads((ROOT / "validation/statute_register.json").read_text())
    assert not {s["id"] for s in reg["statutes"]} & set(reg["withdrawn"]["entries"])


def test_every_reviewed_host_is_recorded_with_its_reading_and_reads():
    """Item 3 of the ruling: each register host reviewed under D-444 has its reading and the pages read through the guard;
    a host that passes has its terms basis in pipeline/access_extra.yaml, one that fails cites no register URL."""
    import yaml
    from urllib.parse import urlparse
    extra = {e["host"] for e in yaml.safe_load((ROOT / "pipeline/access_extra.yaml").read_text())["hosts"]}
    hosts = {urlparse(it["url"]).hostname for it in replay.collect("statute")}
    for h, r in RECORD["terms_reviews"].items():
        assert r["reading"] in ("pass", "fail") and r["why"], h
        assert any(x["verdict"] == "read" for x in r["reads"]), h
        assert (h in extra) == (r["reading"] == "pass"), h
        if r["reading"] == "fail":
            assert h not in hosts, h
