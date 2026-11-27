"""Every URL in committed fetch provenance passes the current access gate (D-444), checked offline.

The statute register's sources (D-105) were captured with curl outside the gate. pipeline/law/provenance_replay.py
replayed each through pipeline.source_access.check() (check only: robots.txt read through pipeline.http, no recorded URL
fetched) and recorded every host's robots rules as read in validation/provenance_access_replay.json. Here the same
check() runs again on every URL now in the register, with those recorded rules and the network shut, so a change to the
gate's code, its terms registry or the register is caught. A refused URL fails the test unless the record lists it as
awaiting Paul's ruling; Texas and Idaho legislature URLs (withdrawn under D-444) fail always, as does a host the record
never read (rerun the replay).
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


def test_every_statute_register_url_passes_the_gate_or_awaits_a_ruling(offline_gate):
    items = replay.collect("statute")
    assert len(items) > 50
    replay.register(items)
    listed = {r["url"] for r in RECORD["refused"]}
    problems = []
    for it in items:
        v, why = replay.verdict(it["url"])
        if v == "allowed":
            continue
        if v == "unavailable" or "network shut" in why:
            problems.append(f"{it['id']} {it['url']}: host not in the replay record; rerun pipeline/law/provenance_replay.py")
        elif it["url"] not in listed:
            problems.append(f"{it['id']} {it['url']}: refused by the gate and not awaiting a ruling: {why}")
    assert problems == []


def test_no_withdrawn_texas_or_idaho_source_remains():
    from urllib.parse import urlparse
    left = [it["url"] for it in replay.collect("statute") if urlparse(it["url"]).hostname in WITHDRAWN_HOSTS]
    assert left == []
    reg = json.loads((ROOT / "validation/statute_register.json").read_text())
    assert not {s["id"] for s in reg["statutes"]} & set(reg["withdrawn"]["entries"])


def test_record_lists_only_urls_still_in_provenance():
    now = {it["url"] for it in replay.collect("statute")}
    stale = [r["url"] for r in RECORD["refused"] if r["url"] not in now]
    assert stale == []
    assert all(r["kind"] in ("final", "pending terms review") for r in RECORD["refused"])
