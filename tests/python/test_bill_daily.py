"""The daily bill run (bills/daily.py, D-442): refuses a frozen or judged checkout and any checkout that is not the
main build or the test copy, refuses a second run the same day, and writes no key into its log or table. The key
value is a made-up test string built at run time."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from bills import daily, keys, watch

FAKE = "-".join(["daily", "test", "only", str(os.getpid())])


def _repo(tmp: Path) -> Path:
    r = tmp / "checkout"
    r.mkdir()
    for args in (["init", "-q", "-b", "main"], ["-c", "user.email=test", "-c", "user.name=test", "commit", "-q", "--allow-empty", "-m", "x"]):
        subprocess.run(["git", *args], cwd=r, check=True, capture_output=True)
    return r


def test_guard_refuses_frozen_and_judged_checkouts(tmp_path):
    r = _repo(tmp_path)
    assert daily.checkout_refusal(r, allowed=[r]) is None
    assert "not the main build or the test copy" in daily.checkout_refusal(r, allowed=[])
    for m in daily.FROZEN_MARKERS:
        (r / m).write_text("")
        assert "marker file" in daily.checkout_refusal(r, allowed=[r])
        (r / m).unlink()
    subprocess.run(["git", "tag", "freeze-9"], cwd=r, check=True)
    assert "tag freeze-9" in daily.checkout_refusal(r, allowed=[r])
    subprocess.run(["git", "tag", "-d", "freeze-9"], cwd=r, check=True, capture_output=True)
    subprocess.run(["git", "checkout", "-q", "-b", "judged-copy"], cwd=r, check=True)
    assert "branch judged-copy" in daily.checkout_refusal(r, allowed=[r])


def test_guard_refuses_writes_outside_or_into_a_frozen_checkout(tmp_path, monkeypatch):
    r = _repo(tmp_path)
    monkeypatch.setattr(daily, "ALLOWED", [r])
    assert daily.write_refusal(r / "bills" / "x.json", r) is None
    assert "outside the checkout" in daily.write_refusal(tmp_path / "elsewhere.json", r)
    (r / "FROZEN").write_text("")
    assert "marker file" in daily.write_refusal(r / "bills" / "x.json", r)


def test_one_run_a_day(tmp_path):
    st = tmp_path / "stamp.json"
    assert daily.stamp_refusal("2026-11-30", st) is None
    daily.take_stamp("2026-11-30", st)
    assert "already happened today" in daily.stamp_refusal("2026-11-30", st)
    assert daily.stamp_refusal("2026-12-01", st) is None


def test_the_run_log_and_table_hold_no_key(tmp_path, monkeypatch):
    monkeypatch.setattr(keys, "_keychain", lambda service: FAKE)
    k = keys.get_key("openstates", env=False)
    assert k is not None
    monkeypatch.setattr(daily, "checkout_refusal", lambda root, allowed=None: None)
    monkeypatch.setattr(daily, "write_refusal", lambda path, root=None: None)
    monkeypatch.setattr(daily, "STAMP", tmp_path / "stamp.json")
    monkeypatch.setattr(daily, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(watch, "APP_FILE", tmp_path / "app.json")
    monkeypatch.setattr(watch, "app_file", lambda: {})

    def fake_run(states, keyed=True, log=None, keychain_only=False):
        assert keychain_only
        log.append({"state": "oh", "verdict": "failed", "reason": f"HTTPError 401 for key {FAKE} and {k}"})

    monkeypatch.setattr(watch, "run", fake_run)
    from bills import first_reading  # f7/record: the first reading step reads the network; a stand-in here
    monkeypatch.setattr(first_reading, "run", lambda log=None: log.append({"state": "pa", "verdict": "read", "bills": 0}))
    monkeypatch.setattr(daily.subprocess, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, f"mapped {FAKE}", ""))
    assert daily.main([]) == 0
    out = list((tmp_path / "runs").iterdir())
    assert {p.suffix for p in out} == {".json", ".md"}
    for p in out:
        assert FAKE not in p.read_text()
    assert daily.main([]) == 3  # the stamp: a second run the same day is refused


def test_the_table_has_every_place_and_montana_waits():
    rows = daily.table_rows([])
    assert len(rows) == 51
    mt = next(r for r in rows if r["place"] == "Montana")
    assert mt["channel"] == "excluded until its blind score" and mt["housing_bills"] is None


def test_a_test_never_touches_the_real_stamp(tmp_path, monkeypatch):
    real = daily.STAMP
    before = real.read_bytes() if real.exists() else None
    monkeypatch.setattr(daily, "STAMP", tmp_path / "s.json")
    daily.take_stamp("2026-11-30")
    assert (tmp_path / "s.json").exists() and daily.stamp_refusal("2026-11-30")
    assert (real.read_bytes() if real.exists() else None) == before


def test_legiscan_reads_every_states_bill_numbers_and_not_resolutions():
    from bills import legiscan
    nums = ["HB0012", "SB3", "H5001", "S0002", "A01234", "AB10", "LD1", "LB77", "HF5", "SF6", "B26-0123",
            "HR4", "SR5", "HJR1", "SJR2", "HCR3", "AJR1", "LR12", "SCR9"]
    d = {"masterlist": {"session": {"session_name": "test"}, **{str(i): {"number": n, "title": "t"} for i, n in enumerate(nums)}}}
    got = [r["number"] for r in legiscan.parse_masterlist(d, "xx")]
    assert got == ["HB 12", "SB 3", "H 5001", "S 2", "A 1234", "AB 10", "LD 1", "LB 77", "HF 5", "SF 6", "B 123"]


def test_open_states_since_stamp_has_no_trailing_z(monkeypatch, tmp_path):
    seen = []

    def fake_get(path, params, key, budget, transport=None):
        seen.append(params)
        if path.startswith("/jurisdictions"):
            return {"legislative_sessions": [{"identifier": "s1", "start_date": "2025-01-01"}]}, {"verdict": "read"}
        return {"results": [], "pagination": {"max_page": 1}}, {"verdict": "read"}

    monkeypatch.setattr(watch, "os_get", fake_get)
    store = tmp_path / "oh" / "s1.json"
    store.parent.mkdir(parents=True)
    store.write_text(json.dumps({"session": "s1", "complete": True, "next_page": 1, "updated_through": "2026-11-29T12:00:00Z", "bills": {}}))
    watch.fetch_openstates("oh", object(), watch.OsBudget(), raw_dir=tmp_path)
    assert seen[-1]["updated_since"] == "2026-11-29T12:00:00"
