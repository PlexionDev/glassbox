"""Keys for the bill watch's keyed channels (D-442, bills/keys.py): a key never reaches a log, print, file, URL, cache,
error message or fixture; it is sent as a header; everything runs with no key. The key value here is a made-up test
string, built at run time so no fixture or source line holds it whole."""

from __future__ import annotations

import json
import logging
import os
import pickle
import subprocess
import sys
from pathlib import Path

import pytest

from bills import keys, watch

ROOT = Path(__file__).resolve().parents[2]
FAKE = "-".join(["test", "only", "not", "a", "real", "value", str(os.getpid())])
FIX = json.loads((ROOT / "tests" / "fixtures" / "bill_watch" / "openstates_synthetic.json").read_text())


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(keys, "_keychain", lambda service: None)  # never read the real Keychain in a test
    monkeypatch.setenv("OPENSTATES_API_KEY", FAKE)
    k = keys.get_key("openstates")
    assert k is not None
    return k


def test_no_key_anywhere_means_none(monkeypatch):
    monkeypatch.setattr(keys, "_keychain", lambda service: None)
    for s, spec in keys.SERVICES.items():
        monkeypatch.delenv(spec["env"], raising=False)
        assert keys.get_key(s) is None


def test_key_text_forms_are_redacted(key, capsys, caplog):
    for shown in (str(key), repr(key), f"{key}", "{}".format(key), json.dumps({"k": key}, default=str), "%s" % (key,)):
        assert FAKE not in shown and "redacted" in shown
    print(key)
    logging.getLogger("t").warning("key %s %r", key, key)
    assert FAKE not in capsys.readouterr().out
    assert FAKE not in caplog.text
    with pytest.raises(TypeError):
        pickle.dumps(key)  # never into a cache
    assert keys.redact(f"before {FAKE} after") == "before [redacted] after"
    assert key.header() == {"X-API-KEY": FAKE}  # sent only as a header


def test_a_service_that_takes_keys_in_urls_is_refused_without_showing_the_key(monkeypatch):
    monkeypatch.setattr(keys, "_keychain", lambda service: None)
    monkeypatch.setenv("LEGISCAN_API_KEY", FAKE)
    k = keys.get_key("legiscan")
    with pytest.raises(ValueError) as e:
        k.header()
    assert FAKE not in str(e.value)


def test_open_states_channel_sends_the_key_as_a_header_and_writes_it_nowhere(key, tmp_path):
    seen = []
    pages = iter([json.dumps(FIX["jurisdiction"]).encode()] + [json.dumps(p).encode() for p in FIX["pages"]])

    def transport(url, headers):
        seen.append((url, headers))
        return next(pages)
    budget = watch.OsBudget(10)
    records, access, refusal = watch.fetch_openstates("pa", key, budget, transport=transport, raw_dir=tmp_path)
    assert refusal is None and access["session"] == "2025-2026"
    assert [r["number"] for r in records] == ["HB 9001", "SB 9002"]  # the resolution is skipped
    hb = next(r for r in records if r["number"] == "HB 9001")
    assert hb["sponsor"] == "Test Sponsor" and hb["chamber"] == "House" and hb["last_action_date"] == "2026-11-20"
    assert hb["url"].startswith("https://www.palegis.us/") and hb["text_url"].endswith("PN9999")
    assert next(r for r in records if r["number"] == "SB 9002")["final"] == "enacted"
    for url, headers in seen:
        assert FAKE not in url and "apikey" not in url
        assert headers == {"X-API-KEY": FAKE}
    rule = watch.load_rule()
    w = watch.build_watch("pa", records, rule, {"checked_utc": "2026-11-26T18:00:00Z", "access": access}, None, {})
    everything = json.dumps(w) + json.dumps(access) + "".join(p.read_text() for p in tmp_path.rglob("*") if p.is_file())
    assert FAKE not in everything
    # an error whose message carries the key is recorded redacted
    def failing(url, headers):
        raise RuntimeError(f"server echoed {headers['X-API-KEY']}")
    d, row = watch.os_get("/bills", {"page": 1}, key, watch.OsBudget(1), transport=failing)
    assert d is None and FAKE not in row["reason"] and "[redacted]" in row["reason"]
    # the run cap stops requests before they are made
    d, row = watch.os_get("/bills", {}, key, watch.OsBudget(0), transport=failing)
    assert row["verdict"] == "not read"


def test_open_states_session_too_large_for_one_run_resumes(key, tmp_path):
    pages = iter([json.dumps(FIX["jurisdiction"]).encode(), json.dumps(FIX["pages"][0]).encode()])
    r1, a1, why = watch.fetch_openstates("pa", key, watch.OsBudget(2), transport=lambda u, h: next(pages), raw_dir=tmp_path)
    assert r1 is None and "not yet read in full" in why and a1["progress"]["next_page"] == 2
    pages = iter([json.dumps(FIX["jurisdiction"]).encode(), json.dumps(FIX["pages"][1]).encode()])
    r2, a2, why = watch.fetch_openstates("pa", key, watch.OsBudget(5), transport=lambda u, h: next(pages), raw_dir=tmp_path)
    assert why is None and a2["progress"]["complete"] and len(r2) == 2


def test_everything_runs_with_the_environment_cleared():
    before = watch.APP_FILE.read_bytes()
    env = {"PATH": "/usr/bin:/bin", "GLASSBOX_ARCHIVE": "0"}
    r = subprocess.run([sys.executable, "-m", "bills.watch", "run", "--offline"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "saved check of" in r.stdout
    assert watch.APP_FILE.read_bytes() == before  # the saved watch files stand, unchanged
    r = subprocess.run([sys.executable, "-m", "bills.watch", "check"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr


def test_no_fixture_or_committed_watch_file_holds_a_key_shaped_header():
    for p in list((ROOT / "tests" / "fixtures" / "bill_watch").rglob("*")) + list(watch.WATCH.glob("*.json")):
        if p.is_file():
            t = p.read_text(errors="replace")
            assert "X-API-KEY" not in t and "apikey=" not in t.lower(), p


def test_open_states_only_where_no_official_channel_is_allowed(key, monkeypatch):
    """With a key: Ohio, Arizona, Indiana and Oklahoma from Open States; Florida only when its official list is not
    read; every other state keeps its official channel."""
    assert {"oh", "az", "in", "ok"} <= watch.OS_STATES and watch.OS_GAP_FILL == {"fl", "nm", "ne", "nd"}
    assert not watch.OS_STATES & {"pa", "nh", "ks", "mi", "nc", "ma", "wi", "fl", "mn", "co", "mt"}  # official channels kept; Montana sealed
    calls, official = [], []
    monkeypatch.setattr(watch, "fetch_openstates", lambda *a, **k: calls.append(a[0]) or (None, {"channel": "Open States API v3", "reads": []}, "x"))
    monkeypatch.setattr(watch, "write_json", lambda *a, **k: None)
    monkeypatch.setattr(watch, "FETCH", {s: (lambda rule, s=s: official.append(s) or (None, {"reads": []}, "test refusal")) for s in watch.STATES})
    monkeypatch.setattr(watch, "load_watch", lambda abbr: None)
    monkeypatch.setattr(watch, "app_file", lambda: {})
    monkeypatch.setattr("bills.keys.get_key", lambda s, **kw: key)
    backups = []
    monkeypatch.setattr(watch, "legiscan_backup", lambda abbr, k: backups.append(abbr) or (None, {"channel": "LegiScan API", "reads": []}))
    watch.run(["in", "ok", "oh", "az", "pa", "fl"], keyed=True)
    assert backups == ["in", "ok", "oh", "az", "fl"]  # LegiScan only where Open States (and the official list) had a gap
    assert calls == ["in", "ok", "oh", "az", "fl"]  # Florida only after its official read failed
    assert "pa" in official and "fl" in official


def test_no_key_value_or_query_form_in_committed_files_or_logs():
    """The 'apikey=' query form never appears in a committed file or a log; a key given in the environment never does
    either. Never reads the Keychain."""
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    logs = [p for d in ("outputs/logs", "data/bandwidth/runs") for p in (ROOT / d).glob("*") if p.is_file()] if (ROOT / "outputs").exists() else []
    env_key = (os.environ.get("OPENSTATES_API_KEY") or "").strip()
    skip = {"tests/python/test_bill_keys.py", "bills/keys.py"}  # these name the forbidden form to test for it
    for rel in files:
        if rel in skip:
            continue
        p = ROOT / rel
        if not p.is_file() or p.stat().st_size > 20_000_000:
            continue
        t = p.read_bytes()
        assert b"apikey=" not in t.lower(), rel
        assert not env_key or env_key.encode() not in t, rel
    for p in logs[-200:]:
        t = p.read_bytes()
        assert b"apikey=" not in t.lower(), p
        assert not env_key or env_key.encode() not in t, p
