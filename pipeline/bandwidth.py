"""Bandwidth protection for the pipeline's downloads (D-190, Paul 2026-10-18).

What:   The accounting and limits behind pipeline.http: a per-download size cap and a per-run byte cap, a limit on
        concurrent responses with a per-host politeness gap, an optional throughput cap, an optional schedule window,
        a monthly data budget kept in a ledger, the stored validators (ETag, Last-Modified, SHA-256) that let
        pipeline.http skip unchanged files and resume interrupted ones, and a per-run report.
Why:    Every adapter, the law corpus included, fetches through pipeline.http; putting the limits there means each one
        inherits them without its own code. The model's inputs do not change: a skipped file is the same bytes as
        the file already on disk.
Inputs: pipeline/bandwidth.yaml (or GLASSBOX_BANDWIDTH_CONFIG); GLASSBOX_BANDWIDTH_OVERRIDE=<reason> lifts the schedule
        window and the monthly budget for one run and is recorded in its report.
Output: <state_dir>/ledger.json (bytes per month), <state_dir>/validators.json, <state_dir>/runs/<time>-<pid>.json
        (one report per process that touched the network) and a short summary on stdout. state_dir is under data/,
        which is git-ignored.
Method: Standard library plus PyYAML. Opens no connection itself (only pipeline/http.py does).
"""

from __future__ import annotations

import atexit
import fcntl
import contextlib
import contextvars
import datetime as dt
import json
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "pipeline" / "bandwidth.yaml"
CONFIG_ENV = "GLASSBOX_BANDWIDTH_CONFIG"
OVERRIDE_ENV = "GLASSBOX_BANDWIDTH_OVERRIDE"

DEFAULTS: dict = {
    "per_download_max_bytes": 1 << 30,
    "per_run_max_bytes": 10 << 30,
    "max_bytes_per_second": None,
    "max_concurrent_downloads": 2,
    "slot_wait_timeout_s": 1800,
    "per_host_min_interval_s": 1.0,
    "per_host_min_interval_overrides": {},
    "conditional_get": True,
    "resume": True,
    "schedule": {"start": None, "end": None},
    "monthly_budget_bytes": 50 << 30,
    "state_dir": "data/bandwidth",
}


class BandwidthStop(RuntimeError):
    """A request refused by bandwidth protection (never retried by pipeline.http)."""


class CapExceeded(BandwidthStop):
    pass


class AcquisitionDeferred(BandwidthStop):
    pass


class AcquisitionPaused(BandwidthStop):
    pass


def load_config(path: Path | None = None) -> dict:
    """pipeline/bandwidth.yaml over the defaults; unknown keys are an error (a typo must not drop a limit)."""
    path = path or Path(os.environ.get(CONFIG_ENV) or CONFIG)
    raw = (yaml.safe_load(path.read_text()) or {}) if path.exists() else {}
    unknown = set(raw) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"{path}: unknown bandwidth settings {sorted(unknown)}")
    cfg = {**DEFAULTS, **raw, "schedule": {**DEFAULTS["schedule"], **(raw.get("schedule") or {})}}
    for k in ("per_download_max_bytes", "per_run_max_bytes", "max_bytes_per_second", "monthly_budget_bytes"):
        if cfg[k] is not None and (not isinstance(cfg[k], int) or cfg[k] <= 0):
            raise ValueError(f"{path}: {k} must be a positive whole number of bytes or null")
    ov = cfg["per_host_min_interval_overrides"] or {}
    if not isinstance(ov, dict) or any(not isinstance(v, (int, float)) or v < 0 for v in ov.values()):
        raise ValueError(f"{path}: per_host_min_interval_overrides must map host names to seconds >= 0")
    cfg["per_host_min_interval_overrides"] = ov
    if not isinstance(cfg["max_concurrent_downloads"], int) or cfg["max_concurrent_downloads"] < 1:
        raise ValueError(f"{path}: max_concurrent_downloads must be at least 1")
    for k in ("start", "end"):
        if cfg["schedule"][k] is not None:
            _minutes(cfg["schedule"][k])
    if (cfg["schedule"]["start"] is None) != (cfg["schedule"]["end"] is None):
        raise ValueError(f"{path}: schedule needs both start and end, or neither")
    return cfg


def _minutes(hhmm: str) -> int:
    h, m = str(hhmm).split(":")
    if not (0 <= int(h) < 24 and 0 <= int(m) < 60):
        raise ValueError(f"schedule time {hhmm!r} is not HH:MM")
    return int(h) * 60 + int(m)


def in_window(schedule: dict, now: dt.datetime) -> bool:
    """True when `now` (local) is inside [start, end); a window may wrap midnight; no window = always."""
    if schedule.get("start") is None:
        return True
    s, e, t = _minutes(schedule["start"]), _minutes(schedule["end"]), now.hour * 60 + now.minute
    return s <= t < e if s < e else (t >= s or t < e) if s > e else True


def human(n: float) -> str:
    """Bytes in binary units (the settings are powers of two: 1 GiB, 10 GiB, 50 GiB)."""
    for unit in ("B", "KiB", "MiB", "GiB"):
        if abs(n) < 1024 or unit == "GiB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GiB"


_override: str | None = None


def set_override(reason: str | None) -> None:
    """Lift the schedule window and the monthly budget for this process (python -m pipeline.run --bandwidth-override)."""
    global _override
    _override = reason or None


_source: contextvars.ContextVar[str | None] = contextvars.ContextVar("glassbox_bandwidth_source", default=None)
_SKIP_MODULES = ("pipeline.http", "pipeline.bandwidth", "contextlib", "urllib.", "http.", "json.", "zipfile")
_SKIP_EXACT = {"io", "_io", "json", "urllib", "zipfile", "threading", "concurrent.futures.thread"}


@contextlib.contextmanager
def source(name: str):
    """Label the requests made inside the block with a source id (pipeline.run sets one per source)."""
    token = _source.set(name)
    try:
        yield
    finally:
        _source.reset(token)


def current_source() -> str:
    """The label set by source(), else the module that called pipeline.http (e.g. pipeline.law.access)."""
    if (s := _source.get()) is not None:
        return s
    f = sys._getframe(1)
    while f is not None:
        mod = f.f_globals.get("__name__", "")
        if mod not in _SKIP_EXACT and not mod.startswith(_SKIP_MODULES):
            return mod
        f = f.f_back
    return "unknown"


def _row() -> dict:
    return {"requests": 0, "bytes_fetched": 0, "files_skipped": 0, "bytes_skipped": 0, "files_unchanged_by_checksum": 0,
            "files_resumed": 0, "bytes_resumed": 0, "refused": 0}


_SHARED = threading.local()


@contextlib.contextmanager
def shared_slot():
    """Requests made in this block use the download slot the thread already holds (pipeline.http's redirect check)."""
    prev = getattr(_SHARED, "on", False)
    _SHARED.on = True
    try:
        yield
    finally:
        _SHARED.on = prev


class Meter:
    """Limits and counts for one process (one run)."""

    def __init__(self, cfg: dict, state_dir: Path | None = None) -> None:
        self.cfg = cfg
        self.state_dir = Path(state_dir) if state_dir else (ROOT / cfg["state_dir"])
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(cfg["max_concurrent_downloads"])
        self.next_start: dict[str, float] = {}
        self.run_bytes = 0
        self.flushed = 0
        self.rate_t0: float | None = None
        self.rate_bytes = 0
        self.rows: dict[tuple[str, str], dict] = {}
        self.refusals: list[dict] = []
        self.started = dt.datetime.now(dt.timezone.utc)
        self.override_used = False

    @property
    def override(self) -> str | None:
        """The override reason (set_override, or GLASSBOX_BANDWIDTH_OVERRIDE), read at each request."""
        return _override or os.environ.get(OVERRIDE_ENV) or None

    # --- ledger -----------------------------------------------------------------------------------------------
    @property
    def ledger_path(self) -> Path:
        return self.state_dir / "ledger.json"

    def _ledger(self) -> dict:
        try:
            return json.loads(self.ledger_path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return {"months": {}}

    @staticmethod
    def month() -> str:
        return dt.datetime.now().strftime("%Y-%m")

    def month_used(self) -> int:
        """Bytes counted this calendar month, including this run's not yet written."""
        return int(self._ledger()["months"].get(self.month(), {}).get("bytes", 0)) + (self.run_bytes - self.flushed)

    def flush(self) -> None:
        """Add this run's new bytes to the month's ledger (after each response, so a crash loses nothing)."""
        with self.lock:
            delta = self.run_bytes - self.flushed
            if delta <= 0:
                return
            with _file_lock(self.state_dir):
                led = self._ledger()
                m = led["months"].setdefault(self.month(), {"bytes": 0})
                m["bytes"] = int(m["bytes"]) + delta
                _write_json(self.ledger_path, led)
            self.flushed += delta

    # --- limits -----------------------------------------------------------------------------------------------
    def _refuse(self, exc: type[BandwidthStop], url: str, src: str, msg: str) -> BandwidthStop:
        with self.lock:
            self.row(src, url)["refused"] += 1
            self.refusals.append({"kind": exc.__name__, "source": src, "host": urlparse(url).netloc, "message": msg})
        return exc(msg)

    def row(self, src: str, url: str) -> dict:
        return self.rows.setdefault((src, urlparse(url).netloc), _row())

    def gate(self, url: str, src: str) -> None:
        """Before a request: schedule window, monthly budget, per-run cap."""
        cfg = self.cfg
        if not in_window(cfg["schedule"], dt.datetime.now()):
            if not self.override:
                s = cfg["schedule"]
                raise self._refuse(AcquisitionDeferred, url, src,
                                   f"outside the acquisition window {s['start']}-{s['end']} local time (now "
                                   f"{dt.datetime.now():%H:%M}); nothing fetched from {urlparse(url).netloc}. Rerun inside "
                                   f"the window, change schedule in pipeline/bandwidth.yaml, or set {OVERRIDE_ENV}=<reason>.")
            self.override_used = True
        budget = cfg["monthly_budget_bytes"]
        if budget is not None and (used := self.month_used()) >= budget:
            if not self.override:
                raise self._refuse(AcquisitionPaused, url, src,
                                   f"monthly data budget reached ({human(used)} of {human(budget)} in {self.month()}); "
                                   f"acquisition paused before {url}. Wait for next month, raise monthly_budget_bytes in "
                                   f"pipeline/bandwidth.yaml, or set {OVERRIDE_ENV}=<reason> (python -m pipeline.run "
                                   f"--bandwidth-override <reason>).")
            self.override_used = True
        cap = cfg["per_run_max_bytes"]
        if cap is not None and self.run_bytes >= cap:
            raise self._refuse(CapExceeded, url, src, f"per-run cap reached ({human(self.run_bytes)} of {human(cap)}); "
                                                      f"not fetching {url}. Raise per_run_max_bytes in pipeline/bandwidth.yaml.")

    def host_gap(self, host: str) -> float:
        """per_host_min_interval_s, or an override for this host or a domain it belongs to (most specific wins)."""
        name = host.split(":")[0].lower()
        hits = [(len(k), v) for k, v in self.cfg["per_host_min_interval_overrides"].items()
                if name == k.lower() or name.endswith("." + k.lower())]
        return float(max(hits)[1]) if hits else float(self.cfg["per_host_min_interval_s"] or 0)

    def acquire(self, url: str):
        """The per-host politeness gap, then a concurrency slot. Returns an idempotent release()."""
        from pipeline import source_access
        host = urlparse(url).netloc
        gap = max(self.host_gap(host), source_access.crawl_delay(url))  # robots Crawl-delay is the floor (H24, D-272)
        with self.lock:  # the per-host gap is waited out before taking a slot, so a sleeping request holds none
            now = time.monotonic()
            start = max(now, self.next_start.get(host, 0.0))
            self.next_start[host] = start + gap
        if start > now:
            time.sleep(start - now)
        # A request made inside shared_slot() (the guard reading a redirect target's robots.txt while the redirected
        # response holds this thread's slot) uses that slot: two threads each holding a slot and waiting for a second
        # one would otherwise deadlock (D-272). Nothing else is nested.
        nested = getattr(_SHARED, "on", False)
        if not nested and not self.slots.acquire(timeout=self.cfg["slot_wait_timeout_s"]):
            raise BandwidthStop(f"no download slot free after {self.cfg['slot_wait_timeout_s']} s for {url} "
                                f"(max_concurrent_downloads={self.cfg['max_concurrent_downloads']}); a response was not closed")
        done = threading.Event()

        def release() -> None:
            with self.lock:
                if done.is_set():
                    return
                done.set()
            if not nested:
                self.slots.release()

        return release

    def check_size(self, url: str, src: str, size: int | None, already: int = 0) -> None:
        """Refuse a download whose size is over the per-download cap, or whose bytes still to fetch (size - already)
        would pass the per-run cap. size None = not announced (the caps then apply while reading)."""
        if size is None:
            return
        cap = self.cfg["per_download_max_bytes"]
        if cap is not None and size > cap:
            raise self._refuse(CapExceeded, url, src, f"{url} is {human(size)}, over the per-download cap of {human(cap)}; "
                                                      f"not fetched. Raise per_download_max_bytes in pipeline/bandwidth.yaml.")
        run_cap = self.cfg["per_run_max_bytes"]
        if run_cap is not None and self.run_bytes + (size - already) > run_cap:
            raise self._refuse(CapExceeded, url, src, f"{url} ({human(size - already)}) would pass the per-run cap of "
                                                      f"{human(run_cap)} ({human(self.run_bytes)} fetched); not fetched.")

    def add(self, url: str, src: str, n: int, so_far: int, first: bool) -> None:
        """Count n received bytes (so_far = this response's total including n); stop when a cap is passed mid-stream;
        throttle to max_bytes_per_second."""
        with self.lock:
            r = self.row(src, url)
            if first:
                r["requests"] += 1
            r["bytes_fetched"] += n
            self.run_bytes += n
            run_bytes = self.run_bytes
            rate = self.cfg["max_bytes_per_second"]
            if rate:
                self.rate_t0 = self.rate_t0 or time.monotonic()
                self.rate_bytes += n
                wait = self.rate_bytes / rate - (time.monotonic() - self.rate_t0)
            else:
                wait = 0.0
        cap = self.cfg["per_download_max_bytes"]
        if cap is not None and so_far > cap:
            raise self._refuse(CapExceeded, url, src, f"{url} passed the per-download cap of {human(cap)} while downloading; stopped.")
        run_cap = self.cfg["per_run_max_bytes"]
        if run_cap is not None and run_bytes > run_cap:
            raise self._refuse(CapExceeded, url, src, f"per-run cap of {human(run_cap)} passed while downloading {url}; stopped.")
        if wait > 0:
            time.sleep(wait)

    def count_request(self, url: str, src: str) -> None:
        """A request that delivered no counted body (an error status, or closed before reading)."""
        with self.lock:
            self.row(src, url)["requests"] += 1

    def note(self, kind: str, url: str, src: str, saved: int = 0) -> None:
        """kind: skipped (304), unchanged (same SHA-256 as the file on disk), resumed (saved = bytes not re-fetched)."""
        with self.lock:
            r = self.row(src, url)
            if kind == "skipped":
                r["files_skipped"] += 1
                r["bytes_skipped"] += saved
            elif kind == "unchanged":
                r["files_unchanged_by_checksum"] += 1
            elif kind == "resumed":
                r["files_resumed"] += 1
                r["bytes_resumed"] += saved
            else:
                raise ValueError(kind)

    # --- report -----------------------------------------------------------------------------------------------
    def active(self) -> bool:
        return bool(self.rows or self.refusals)

    def report(self) -> dict:
        def total(rows) -> dict:
            out = _row()
            for r in rows:
                for k in out:
                    out[k] += r[k]
            return out

        by_source: dict[str, list[dict]] = {}
        by_host: dict[str, list[dict]] = {}
        for (src, host), r in self.rows.items():
            by_source.setdefault(src, []).append(r)
            by_host.setdefault(host, []).append(r)
        cfg = self.cfg
        return {
            "started_at": self.started.isoformat(timespec="seconds"),
            "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "pid": os.getpid(),
            "argv": sys.argv[:6],
            "totals": total(self.rows.values()),
            "by_source": {k: total(v) for k, v in sorted(by_source.items())},
            "by_host": {k: total(v) for k, v in sorted(by_host.items())},
            "refusals": self.refusals,
            "override": {"reason": self.override, "used": self.override_used} if self.override else None,
            "month": {"month": self.month(), "bytes_used": self.month_used(), "budget_bytes": cfg["monthly_budget_bytes"]},
            "limits": {k: cfg[k] for k in ("per_download_max_bytes", "per_run_max_bytes", "max_bytes_per_second",
                                           "max_concurrent_downloads", "per_host_min_interval_s",
                                           "per_host_min_interval_overrides", "schedule")},
        }

    def write_report(self, out=None) -> Path | None:
        """Write <state_dir>/runs/<time>-<pid>.json and print a summary; nothing when the run made no request."""
        if not self.active():
            return None
        self.flush()
        rep = self.report()
        path = self.state_dir / "runs" / f"{self.started:%Y%m%dT%H%M%SZ}-{os.getpid()}.json"
        _write_json(path, rep)
        t, m = rep["totals"], rep["month"]
        out = out or sys.stdout
        budget = f" of {human(m['budget_bytes'])} budget" if m["budget_bytes"] else ""
        print(f"bandwidth: fetched {human(t['bytes_fetched'])} in {t['requests']} requests; skipped {t['files_skipped']} "
              f"unchanged files ({human(t['bytes_skipped'])} not downloaded); {t['files_unchanged_by_checksum']} identical by "
              f"checksum; resumed {t['files_resumed']} ({human(t['bytes_resumed'])} not re-downloaded); refused "
              f"{t['refused']}; {m['month']}: {human(m['bytes_used'])}{budget}", file=out)
        for host, r in rep["by_host"].items():
            print(f"  {host}: {human(r['bytes_fetched'])} fetched, {r['files_skipped']} skipped, {r['files_resumed']} resumed", file=out)
        try:
            shown = path.relative_to(ROOT)
        except ValueError:
            shown = path
        print(f"  report: {shown}", file=out, flush=True)
        return path


# --- validators: what pipeline.http needs to skip unchanged files and resume partial ones ---------------------------
_vlock = threading.Lock()


@contextlib.contextmanager
def _file_lock(state_dir: Path):
    """An exclusive lock across processes (make -j, parallel scripts) around a read-modify-write of the state files."""
    state_dir.mkdir(parents=True, exist_ok=True)
    with (state_dir / ".lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def _validators_path() -> Path:
    return meter().state_dir / "validators.json"


def validators(dest: Path) -> dict:
    """Stored entry for a downloaded file: url, etag, last_modified, sha256, bytes, and a `partial` record while a
    .part file is in progress."""
    with _vlock:
        try:
            return json.loads(_validators_path().read_text()).get(str(dest.resolve()), {})
        except (FileNotFoundError, json.JSONDecodeError):
            return {}


def set_validators(dest: Path, entry: dict | None) -> None:
    with _vlock, _file_lock(meter().state_dir):
        p = _validators_path()
        try:
            allv = json.loads(p.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            allv = {}
        key = str(dest.resolve())
        if entry is None:
            allv.pop(key, None)
        else:
            allv[key] = entry
        _write_json(p, allv)


# --- the process's meter ------------------------------------------------------------------------------------------
_meter: Meter | None = None
_mlock = threading.Lock()


def meter() -> Meter:
    global _meter
    with _mlock:
        if _meter is None:
            _meter = Meter(load_config())
        return _meter


def configure(cfg: dict | None = None, state_dir: Path | None = None) -> Meter:
    """Start a fresh meter (tests, or a caller that wants a new run in one process)."""
    global _meter
    with _mlock:
        _meter = Meter({**DEFAULTS, **(cfg or load_config())}, state_dir)
        return _meter


def _at_exit() -> None:
    if _meter is not None and _meter.active():
        try:
            _meter.write_report()
        except OSError as exc:  # a report must never turn a finished run into a failure
            print(f"bandwidth: report not written ({exc})", file=sys.stderr)


atexit.register(_at_exit)


def status() -> int:
    """`make bandwidth` (python -m pipeline.run --bandwidth-status): settings, this month's use, the latest run report."""
    m = meter()
    cfg = m.cfg
    print(f"settings: {os.environ.get(CONFIG_ENV) or CONFIG.relative_to(ROOT)}")
    for k in ("per_download_max_bytes", "per_run_max_bytes", "monthly_budget_bytes", "max_bytes_per_second"):
        print(f"  {k}: {human(cfg[k]) if cfg[k] else 'off'}")
    print(f"  max_concurrent_downloads: {cfg['max_concurrent_downloads']}; per_host_min_interval_s: {cfg['per_host_min_interval_s']}")
    s = cfg["schedule"]
    print(f"  schedule: {s['start']}-{s['end']} local" if s["start"] else "  schedule: any time")
    print(f"  conditional_get: {cfg['conditional_get']}; resume: {cfg['resume']}")
    print(f"month {m.month()}: {human(m.month_used())} used" + (f" of {human(cfg['monthly_budget_bytes'])}" if cfg["monthly_budget_bytes"] else ""))
    runs = sorted((m.state_dir / "runs").glob("*.json"))
    print(f"latest run report: {runs[-1]}" if runs else "no run reports yet")
    return 0
