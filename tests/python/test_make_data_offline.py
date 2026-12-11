"""`make data` is offline (replication review, finding 4; decision record "offline reproduce route").

The offline data build once fetched the Census county population centers file when its cache was empty and then
wrote a check date into a tracked release-archive record, so a clean replication was dirty after step 2. These tests
run the same two commands `make data` runs, with every socket disabled in the child process, and require that they
succeed and that the working tree is exactly as it was (no tracked file changed, no new untracked file).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline import http

ROOT = Path(__file__).resolve().parents[2]

# The child process disables every socket before anything is imported, then runs the module as `python -m` would.
NO_NETWORK = (
    "import os, runpy, sys; sys.path.insert(0, os.getcwd()); import pytest_socket; "
    "pytest_socket.disable_socket(allow_unix_socket=False); mod = sys.argv[1]; sys.argv = [mod] + sys.argv[2:]; "
    "runpy.run_module(mod, run_name='__main__', alter_sys=True)"
)


def _status() -> str | None:
    if shutil.which("git") is None or not (ROOT / ".git").exists():
        return None
    r = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=ROOT, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def test_offline_mode_refuses_before_any_request(tmp_path):
    http.set_offline("test")
    try:
        with pytest.raises(http.OfflineError):
            http.open_url("https://www2.census.gov/", timeout=5)
        dest = tmp_path / "sub" / "file.txt"
        with pytest.raises(http.OfflineError):
            http.download("https://www2.census.gov/file.txt", dest)
        assert not dest.parent.exists(), "download() created a folder while offline"
    finally:
        http.set_offline(None)
    assert http.offline() is None or os.environ.get("GLASSBOX_OFFLINE") == "1"


def test_seismic_query_points_come_from_the_sample_offline(monkeypatch):
    from adapters.national import usgs_seismic as U

    calls = []
    monkeypatch.setattr(http, "download", lambda *a, **k: calls.append(a))
    http.set_offline("test")
    try:
        text = U._centers_text({"id": "usgs_seismic_county"})
    finally:
        http.set_offline(None)
    assert calls == []
    assert text == (ROOT / "data/sample/usgs_seismic_county" / U.CENTERS_FILE).read_text(encoding="utf-8")


def test_make_data_with_network_disabled_leaves_the_tree_clean(tmp_path):
    """The two commands of `make data` (FIXTURES=1, the default), into a scratch data folder, sockets disabled."""
    before = _status()
    cache = ROOT / "data/cache/usgs_seismic_county"
    cache_before = cache.exists()
    env = {**os.environ, "GLASSBOX_OFFLINE": "1"}
    for args in (["pipeline.run", "--fixtures", "--data-dir", str(tmp_path / "data")], ["pipeline.market_signals", "build"]):
        r = subprocess.run([sys.executable, "-c", NO_NETWORK, *args], cwd=ROOT, env=env, capture_output=True, text=True, timeout=900)
        assert r.returncode == 0, f"{' '.join(args)} failed offline:\n{r.stdout[-2000:]}\n{r.stderr[-4000:]}"
        assert "SocketBlockedError" not in r.stderr and "tried to use socket" not in r.stderr, f"{args[0]} tried the network:\n{r.stderr[-2000:]}"
    assert (tmp_path / "data/processed/provenance.json").exists()
    assert cache.exists() == cache_before, "make data wrote a download cache"
    after = _status()
    if before is not None:
        assert after == before, f"make data changed the working tree:\nbefore:\n{before}\nafter:\n{after}"
