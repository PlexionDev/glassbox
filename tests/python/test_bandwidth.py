"""Bandwidth protection (D-190): caps, concurrency and politeness, conditional GET, checksum fallback, resumable
downloads, schedule window, monthly budget, the per-run report, and that the law corpus inherits it.

Local fakes only: urllib's opener is replaced by an in-memory server, so nothing leaves the process (R17; sockets
are also blocked by pytest-socket)."""

from __future__ import annotations

import base64
import datetime as dt
import email.message
import hashlib
from http import client as httpclient
import io
import json
import threading
import urllib.error
import urllib.request

import pytest

from pipeline import bandwidth, http
from pipeline.law import access

BIG = bytes(range(256)) * 400  # 102,400 bytes


class FakeResponse:
    def __init__(self, url: str, status: int, body: bytes, hdrs: dict[str, str], cut_after: int | None = None) -> None:
        self.url, self.status, self.code = url, status, status
        self.headers = email.message.Message()
        for k, v in hdrs.items():
            self.headers[k] = v
        self._body, self._cut = io.BytesIO(body), cut_after

    def read(self, n: int = -1) -> bytes:
        data = self._body.read(16384 if n is None or n < 0 or n > 16384 else n)  # a network read returns pieces
        if self._cut is not None and self._body.tell() > self._cut:
            raise httpclient.IncompleteRead(data[: max(0, self._cut - (self._body.tell() - len(data)))])
        return data

    def readinto(self, b) -> int:
        data = self.read(len(b))
        b[: len(data)] = data
        return len(data)

    def readline(self, limit: int = -1) -> bytes:
        return self._body.readline(limit)

    def geturl(self) -> str:
        return self.url

    def close(self) -> None:
        pass


class FakeServer:
    """url -> {"body", "etag", "last_modified", "digest", "length" (send Content-Length), "cut_once" (interrupt the
    first full response after this many bytes)}; records every request's headers."""

    def __init__(self) -> None:
        self.files: dict[str, dict] = {}
        self.seen: list[dict[str, str]] = []
        self.open_now = 0
        self.open_max = 0
        self.lock = threading.Lock()

    def put(self, url: str, body: bytes, **kw) -> None:
        self.files[url] = {"body": body, "length": True, **kw}

    def __call__(self, req, timeout=None, context=None):
        url = req.full_url
        hdrs = {k.lower(): v for k, v in req.header_items()}
        self.seen.append(hdrs)
        f = self.files[url]
        out = {}
        if f.get("etag"):
            out["ETag"] = f["etag"]
        if f.get("last_modified"):
            out["Last-Modified"] = f["last_modified"]
        if f.get("digest"):
            out["Repr-Digest"] = f"sha-256=:{f['digest']}:"
        if ("if-none-match" in hdrs and hdrs["if-none-match"] == f.get("etag")) or \
                ("if-modified-since" in hdrs and "if-none-match" not in hdrs and hdrs["if-modified-since"] == f.get("last_modified")):
            raise urllib.error.HTTPError(url, 304, "Not Modified", httpclient.HTTPMessage(), None)
        body, status = f["body"], 200
        rng = hdrs.get("range")
        if rng and hdrs.get("if-range") in (f.get("etag"), f.get("last_modified")):
            start = int(rng.split("=")[1].rstrip("-"))
            if start >= len(body):
                raise urllib.error.HTTPError(url, 416, "Range Not Satisfiable", httpclient.HTTPMessage(), None)
            out["Content-Range"] = f"bytes {start}-{len(body) - 1}/{len(body)}"
            body, status = body[start:], 206
        if f["length"]:
            out["Content-Length"] = str(len(body))
        cut = f.pop("cut_once", None) if status == 200 else None
        return FakeResponse(url, status, body, out, cut)


class Opener:
    def __init__(self, server: FakeServer) -> None:
        self.server = server

    def open(self, req, timeout=None):
        return self.server(req, timeout)


@pytest.fixture
def srv(monkeypatch, tmp_path):
    server = FakeServer()
    monkeypatch.setattr(urllib.request, "urlopen", server)
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Opener(server))
    sleeps: list[float] = []
    monkeypatch.setattr(bandwidth.time, "sleep", lambda s: sleeps.append(s))
    server.sleeps = sleeps
    bandwidth.configure(dict(bandwidth.DEFAULTS), tmp_path / "bw")
    yield server
    bandwidth._meter = None  # no report from the test process


def cfg(**kw) -> dict:
    return {**bandwidth.DEFAULTS, **kw}


def test_config_file_loads_with_conservative_defaults(tmp_path):
    c = bandwidth.load_config()
    assert c["per_download_max_bytes"] == 1 << 30 and c["per_run_max_bytes"] == 10 << 30
    assert c["monthly_budget_bytes"] == 50 << 30 and c["max_concurrent_downloads"] == 2
    assert c["per_host_min_interval_s"] >= 1.0 and c["conditional_get"] and c["resume"]
    assert c["schedule"] == {"start": None, "end": None} and c["state_dir"] == "data/bandwidth"
    bad = tmp_path / "b.yaml"
    bad.write_text("per_download_max_byte: 5\n")
    with pytest.raises(ValueError, match="unknown"):
        bandwidth.load_config(bad)
    bad.write_text("schedule: {start: '25:00', end: '01:00'}\n")
    with pytest.raises(ValueError):
        bandwidth.load_config(bad)


def test_state_dir_is_git_ignored():
    import subprocess

    out = subprocess.run(["git", "check-ignore", "data/bandwidth/ledger.json"], cwd=bandwidth.ROOT, capture_output=True, text=True)
    assert out.returncode == 0


def test_per_download_cap_refuses_on_announced_size_and_while_reading(srv, tmp_path):
    bandwidth.configure(cfg(per_download_max_bytes=50_000), tmp_path / "bw")
    srv.put("https://a.test/big", BIG)
    with pytest.raises(bandwidth.CapExceeded, match="over the per-download cap"):
        http.download("https://a.test/big", tmp_path / "big.bin", retries=0)
    srv.put("https://a.test/chunked", BIG, length=False)  # no Content-Length: stopped part way
    with pytest.raises(bandwidth.CapExceeded, match="while downloading"):
        http.fetch_bytes("https://a.test/chunked")
    assert not (tmp_path / "big.bin").exists()
    assert bandwidth.meter().report()["totals"]["refused"] == 2


def test_per_run_cap_stops_the_next_download(srv, tmp_path):
    bandwidth.configure(cfg(per_run_max_bytes=150_000), tmp_path / "bw")
    srv.put("https://a.test/1", BIG)
    srv.put("https://a.test/2", BIG)
    http.download("https://a.test/1", tmp_path / "1.bin")
    with pytest.raises(bandwidth.CapExceeded, match="per-run cap"):
        http.download("https://a.test/2", tmp_path / "2.bin")


def test_concurrent_downloads_are_limited_and_hosts_spaced(srv, tmp_path, monkeypatch):
    bandwidth.configure(cfg(max_concurrent_downloads=2), tmp_path / "bw")
    gate = threading.Barrier(2, timeout=5)
    real = srv.__call__

    def slow(req, timeout=None, context=None):
        with srv.lock:
            srv.open_now += 1
            srv.open_max = max(srv.open_max, srv.open_now)
        try:
            gate.wait()  # the first two meet here; a third would deadlock the barrier if it got in
        except threading.BrokenBarrierError:
            pass
        r = real(req, timeout, context)
        with srv.lock:
            srv.open_now -= 1
        return r

    monkeypatch.setattr(urllib.request, "urlopen", slow)
    for i in range(4):
        srv.put(f"https://h{i}.test/f", b"x" * 10)
    threads = [threading.Thread(target=http.fetch_bytes, args=(f"https://h{i}.test/f",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert srv.open_max == 2
    # politeness: a second request to one host waits for the gap
    monkeypatch.setattr(urllib.request, "urlopen", srv)
    srv.sleeps.clear()
    srv.put("https://same.test/a", b"a")
    http.fetch_bytes("https://same.test/a")
    http.fetch_bytes("https://same.test/a")
    assert srv.sleeps and 0.5 < srv.sleeps[-1] <= 1.0


def test_conditional_get_skips_an_unchanged_file_and_fetches_a_changed_one(srv, tmp_path):
    url, dest = "https://a.test/data.bin", tmp_path / "data.bin"
    srv.put(url, BIG, etag='"v1"', last_modified="Mon, 05 Oct 2026 10:00:00 GMT")
    first = http.download(url, dest)
    assert first["sha256"] == hashlib.sha256(BIG).hexdigest() and "if-none-match" not in srv.seen[-1]
    mtime = dest.stat().st_mtime_ns
    again = http.download(url, dest)
    assert srv.seen[-1]["if-none-match"] == '"v1"' and "if-modified-since" not in srv.seen[-1]  # the ETag is exact
    assert again == first and dest.stat().st_mtime_ns == mtime
    rep = bandwidth.meter().report()
    assert rep["totals"]["files_skipped"] == 1 and rep["totals"]["bytes_skipped"] == len(BIG)
    assert rep["totals"]["bytes_fetched"] == len(BIG)  # the 304 cost nothing
    srv.put(url, BIG[::-1], etag='"v2"')
    changed = http.download(url, dest)
    assert dest.read_bytes() == BIG[::-1] and changed["sha256"] != first["sha256"]
    # a file edited on disk is not trusted: no conditional headers
    dest.write_bytes(b"edited")
    http.download(url, dest)
    assert "if-none-match" not in srv.seen[-1] and dest.read_bytes() == BIG[::-1]


def test_checksum_fallback_leaves_an_identical_file_untouched(srv, tmp_path):
    url, dest = "https://a.test/plain.csv", tmp_path / "plain.csv"
    srv.put(url, b"a,b\n1,2\n")  # no ETag, no Last-Modified
    http.download(url, dest)
    mtime = dest.stat().st_mtime_ns
    rec = http.download(url, dest)
    assert "if-none-match" not in srv.seen[-1] and dest.stat().st_mtime_ns == mtime and not (tmp_path / "plain.csv.part").exists()
    assert rec["bytes"] == 8 and bandwidth.meter().report()["totals"]["files_unchanged_by_checksum"] == 1


def test_interrupted_download_resumes_from_its_part_file(srv, tmp_path, monkeypatch):
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    url, dest = "https://a.test/resume.bin", tmp_path / "resume.bin"
    srv.put(url, BIG, etag='"r1"', cut_once=40_000)
    rec = http.download(url, dest)
    assert dest.read_bytes() == BIG and rec["sha256"] == hashlib.sha256(BIG).hexdigest()
    assert srv.seen[-1]["range"].startswith("bytes=") and srv.seen[-1]["if-range"] == '"r1"'
    t = bandwidth.meter().report()["totals"]
    assert t["files_resumed"] == 1 and 0 < t["bytes_resumed"] <= 40_000
    assert t["bytes_fetched"] < 2 * len(BIG) - 30_000  # the resumed request did not re-fetch the start


def test_resume_restarts_when_the_server_file_changed(srv, tmp_path, monkeypatch):
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    url, dest = "https://a.test/moving.bin", tmp_path / "moving.bin"
    srv.put(url, BIG, etag='"m1"', cut_once=40_000)
    with pytest.raises(RuntimeError):
        http.download(url, dest, retries=0)
    assert (tmp_path / "moving.bin.part").exists()
    srv.put(url, BIG[::-1], etag='"m2"')  # If-Range no longer matches: the server sends the whole new file
    http.download(url, dest, retries=0)
    assert dest.read_bytes() == BIG[::-1]


def test_resume_without_a_validator_starts_over(srv, tmp_path):
    url, dest = "https://a.test/novalid.bin", tmp_path / "novalid.bin"
    (tmp_path / "novalid.bin.part").write_bytes(b"stale")
    srv.put(url, BIG)
    http.download(url, dest)
    assert "range" not in srv.seen[-1] and dest.read_bytes() == BIG


def test_finished_file_is_checked_against_the_stated_checksum(srv, tmp_path):
    url, dest = "https://a.test/digest.bin", tmp_path / "digest.bin"
    good = base64.b64encode(hashlib.sha256(BIG).digest()).decode()
    srv.put(url, BIG, digest=good)
    http.download(url, dest)
    srv.put("https://a.test/bad.bin", BIG, digest=base64.b64encode(b"\0" * 32).decode())
    with pytest.raises(RuntimeError, match="does not match"):
        http.download("https://a.test/bad.bin", tmp_path / "bad.bin")
    assert not (tmp_path / "bad.bin").exists() and not (tmp_path / "bad.bin.part").exists()


def test_post_is_never_conditional(srv, tmp_path):
    url = "https://a.test/api"
    srv.put(url, b'{"ok": 1}', etag='"p"')
    http.download(url, tmp_path / "p.json", post_json={"q": 1})
    http.download(url, tmp_path / "p.json", post_json={"q": 1})
    assert "if-none-match" not in srv.seen[-1]


def test_schedule_window(srv, tmp_path, monkeypatch):
    s = {"start": "22:00", "end": "06:00"}
    assert bandwidth.in_window(s, dt.datetime(2026, 10, 18, 23, 30)) and bandwidth.in_window(s, dt.datetime(2026, 10, 18, 5, 59))
    assert not bandwidth.in_window(s, dt.datetime(2026, 10, 18, 12, 0))
    assert bandwidth.in_window({"start": "01:00", "end": "05:00"}, dt.datetime(2026, 10, 18, 3, 0))
    assert bandwidth.in_window({"start": None, "end": None}, dt.datetime(2026, 10, 18, 12, 0))
    now = dt.datetime.now()
    closed = {"start": f"{(now.hour + 2) % 24:02d}:00", "end": f"{(now.hour + 3) % 24:02d}:00"}
    bandwidth.configure(cfg(schedule=closed), tmp_path / "bw")
    srv.put("https://a.test/w", b"w")
    monkeypatch.delenv(bandwidth.OVERRIDE_ENV, raising=False)
    with pytest.raises(bandwidth.AcquisitionDeferred, match="outside the acquisition window"):
        http.fetch_bytes("https://a.test/w")
    assert len(srv.seen) == 0  # nothing was requested
    monkeypatch.setenv(bandwidth.OVERRIDE_ENV, "test override")
    assert http.fetch_bytes("https://a.test/w") == b"w"
    assert bandwidth.meter().report()["override"] == {"reason": "test override", "used": True}


def test_monthly_budget_pauses_acquisition_and_the_override_lifts_it(srv, tmp_path, monkeypatch):
    monkeypatch.delenv(bandwidth.OVERRIDE_ENV, raising=False)
    m = bandwidth.configure(cfg(monthly_budget_bytes=150_000), tmp_path / "bw")
    srv.put("https://a.test/b1", BIG)
    srv.put("https://a.test/b2", BIG)
    http.fetch_bytes("https://a.test/b1")
    http.fetch_bytes("https://a.test/b2")  # 102,400 < 150,000 before it starts; one in-flight file may pass the budget
    led = json.loads((tmp_path / "bw" / "ledger.json").read_text())
    assert led["months"][m.month()]["bytes"] == 2 * len(BIG)
    with pytest.raises(bandwidth.AcquisitionPaused, match="monthly data budget reached"):
        http.fetch_bytes("https://a.test/b1")
    # the ledger persists across runs (a new process = a new meter)
    m2 = bandwidth.configure(cfg(monthly_budget_bytes=150_000), tmp_path / "bw")
    with pytest.raises(bandwidth.AcquisitionPaused):
        http.fetch_bytes("https://a.test/b1")
    monkeypatch.setenv(bandwidth.OVERRIDE_ENV, "Paul approved a refetch")
    assert http.fetch_bytes("https://a.test/b1") == BIG
    assert m2.report()["override"]["used"] is True


def test_run_report_by_source_and_host(srv, tmp_path):
    srv.put("https://one.test/x", BIG)
    srv.put("https://two.test/y", b"y" * 100)
    with bandwidth.source("bls_qcew_county"):
        http.download("https://one.test/x", tmp_path / "x.bin")
    http.fetch_bytes("https://two.test/y")
    out = io.StringIO()
    path = bandwidth.meter().write_report(out)
    rep = json.loads(path.read_text())
    assert rep["by_source"]["bls_qcew_county"]["bytes_fetched"] == len(BIG)
    unlabelled = [k for k in rep["by_source"] if k.endswith("test_bandwidth")]  # unlabelled: the calling module
    assert len(unlabelled) == 1 and rep["by_source"][unlabelled[0]]["bytes_fetched"] == 100
    assert set(rep["by_host"]) == {"one.test", "two.test"} and rep["totals"]["requests"] == 2
    text = out.getvalue()
    assert text.startswith("bandwidth: fetched 100.1 KiB in 2 requests") and "one.test" in text and "report:" in text
    assert bandwidth.configure(cfg(), tmp_path / "bw2").write_report(io.StringIO()) is None  # no traffic, no report


def test_law_corpus_inherits_the_protection(srv, tmp_path):
    """pipeline/law fetches through http.open_url (no redirects); it is metered and capped with no law-specific code."""
    srv.put("https://www.palegis.us/robots.txt", b"User-agent: *\nAllow: /\n")
    body = access.Gate()._get("https://www.palegis.us/robots.txt", None)
    assert body.startswith(b"User-agent")
    rep = bandwidth.meter().report()
    assert rep["by_source"]["pipeline.law.access"]["requests"] == 1 and "www.palegis.us" in rep["by_host"]
    bandwidth.configure(cfg(per_download_max_bytes=10), tmp_path / "bw")
    with pytest.raises(bandwidth.CapExceeded):
        access.Gate()._get("https://www.palegis.us/robots.txt", None)


def test_every_response_frees_its_slot(srv, tmp_path):
    bandwidth.configure(cfg(max_concurrent_downloads=1, slot_wait_timeout_s=1), tmp_path / "bw")
    srv.put("https://a.test/s", b"s" * 10)
    for _ in range(3):
        with http.open_url("https://a.test/s", timeout=5) as r:
            r.read(3)  # closed before the end of the body
    http.fetch_bytes("https://a.test/s")
    srv.put("https://a.test/s", b"s", etag='"none"')
    with pytest.raises(urllib.error.HTTPError):  # a 304 raised by the opener also frees it
        http.open_url("https://a.test/s", timeout=5, extra_headers={"If-None-Match": '"none"'})
    assert http.fetch_bytes("https://a.test/s") == b"s"


def test_last_modified_alone_is_used_when_there_is_no_etag(srv, tmp_path):
    url, dest = "https://a.test/lm.csv", tmp_path / "lm.csv"
    srv.put(url, b"x,y\n", last_modified="Tue, 06 Oct 2026 08:00:00 GMT")
    http.download(url, dest)
    http.download(url, dest)
    assert srv.seen[-1]["if-modified-since"] == "Tue, 06 Oct 2026 08:00:00 GMT"
    assert bandwidth.meter().report()["totals"]["files_skipped"] == 1


def test_a_cap_hit_on_the_first_chunk_frees_the_slot_and_counts_once(srv, tmp_path):
    bandwidth.configure(cfg(per_run_max_bytes=100, max_concurrent_downloads=1, slot_wait_timeout_s=1), tmp_path / "bw")
    srv.put("https://a.test/nolen", b"z" * 500, length=False)
    with pytest.raises(bandwidth.CapExceeded):
        http.fetch_bytes("https://a.test/nolen")
    m = bandwidth.meter()
    assert m.slots.acquire(blocking=False)  # the slot was released
    m.slots.release()
    t = m.report()["totals"]
    assert t["requests"] == 1 and t["refused"] == 1


def test_a_complete_part_file_is_finished_not_fetched_again(srv, tmp_path, monkeypatch):
    url, dest = "https://a.test/done.bin", tmp_path / "done.bin"
    srv.put(url, BIG, etag='"d1"')
    (tmp_path / "done.bin.part").write_bytes(BIG)  # stopped after writing, before the rename
    bandwidth.set_validators(dest, {"url": url, "partial": {"etag": '"d1"', "last_modified": None, "total": len(BIG)}})
    real = srv.__call__

    def full_range(req, timeout=None, context=None):
        if req.get_header("Range"):
            hdrs = httpclient.HTTPMessage()
            hdrs["Content-Range"] = f"bytes */{len(BIG)}"
            srv.seen.append({"range": req.get_header("Range")})
            raise urllib.error.HTTPError(url, 416, "Range Not Satisfiable", hdrs, None)
        return real(req, timeout, context)

    monkeypatch.setattr(urllib.request, "urlopen", full_range)
    rec = http.download(url, dest)
    assert dest.read_bytes() == BIG and rec["sha256"] == hashlib.sha256(BIG).hexdigest() and len(srv.seen) == 1


def test_error_responses_count_as_requests(srv, tmp_path):
    url, dest = "https://a.test/c.bin", tmp_path / "c.bin"
    srv.put(url, b"c", etag='"c"')
    http.download(url, dest)
    http.download(url, dest)  # 304
    assert bandwidth.meter().report()["totals"]["requests"] == 2


def test_hex_digest_values_are_ignored_not_misread():
    msg = email.message.Message()
    msg["Digest"] = "SHA-256=" + "ab" * 32  # hex, not base64
    assert http._server_sha256(msg) is None


def test_per_host_interval_overrides(tmp_path):
    c = bandwidth.load_config()
    assert c["per_host_min_interval_overrides"]["fs.usda.gov"] == 0.25
    m = bandwidth.Meter(cfg(per_host_min_interval_overrides={"fs.usda.gov": 0.25, "box.com": 0.5, "dl.box.com": 0.1}), tmp_path)
    assert m.host_gap("www.fs.usda.gov") == 0.25 and m.host_gap("fs.usda.gov:443") == 0.25
    assert m.host_gap("public.dl.box.com") == 0.1 and m.host_gap("app.box.com") == 0.5
    assert m.host_gap("www2.census.gov") == 1.0 and m.host_gap("notfs.usda.gov.example") == 1.0
    bad = tmp_path / "b.yaml"
    bad.write_text("per_host_min_interval_overrides: {x.test: -1}\n")
    with pytest.raises(ValueError):
        bandwidth.load_config(bad)


def test_zip_download_rejects_an_html_page_served_with_200(srv, tmp_path):
    url, dest = "https://a.test/data.zip", tmp_path / "data.zip"
    srv.put(url, b"<html><body>Request Rejected</body></html>")
    with pytest.raises(RuntimeError, match="expected a zip"):
        http.download(url, dest, retries=0)
    assert not dest.exists() and not (tmp_path / "data.zip.part").exists()
    srv.put("https://a.test/get?f=1", b"<html>Request Rejected</html>")  # explicit expectation, no .zip in the name
    with pytest.raises(RuntimeError, match="expected a zip"):
        http.download("https://a.test/get?f=1", tmp_path / "x.bin", retries=0, expect="zip")
    assert not (tmp_path / "x.bin").exists()
    srv.put("https://a.test/ok.zip", b"PK\x03\x04" + BIG)
    assert http.download("https://a.test/ok.zip", tmp_path / "ok.zip")["bytes"] == len(BIG) + 4


def test_a_nested_request_shares_its_threads_slot(tmp_path):
    """D-272: inside shared_slot() (the redirect check's robots read) a request uses the slot the thread holds."""
    bandwidth.configure(cfg(max_concurrent_downloads=1, slot_wait_timeout_s=1), tmp_path / "bw")
    m = bandwidth.meter()
    outer = m.acquire("https://a.test/x")
    with bandwidth.shared_slot():
        inner = m.acquire("https://b.test/robots.txt")  # would time out (BandwidthStop) if it needed a second slot
    inner()
    with pytest.raises(bandwidth.BandwidthStop):  # outside the block nothing is nested: the cap holds
        m.acquire("https://c.test/y")
    outer()
    outer()  # idempotent
    m.acquire("https://c.test/y")()
    bandwidth._meter = None
