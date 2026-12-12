"""Polite file downloader for `make data`.

What:   Downloads one URL to a file and returns its SHA-256 and size.
Why:    Every source is fetched from its authoritative URL (Rules Gate R7);
        checksums let anyone confirm they got the same bytes (provenance).
Method: identifies itself, waits >= 1 s between requests to the same host,
        retries 429/5xx with back-off. Standard library only; no API keys.
        The User-Agent identifies the project only — never a person or an email
        address (Paul, 2026-10-16). POST with a JSON body is supported for keyless APIs.
        In our Python code this module is the only place that opens an HTTP connection:
        every other fetch goes through download(), request(), open_url() or fetch_bytes(),
        which always send the project User-Agent and refuse any header value that looks
        like an email address (Paul, 2026-10-18). tests/python/test_outbound_guard.py
        checks every call site; third-party tools we run (uv, npm, the OpenTimestamps
        client, CI actions) are listed there with what they send. Importing this module
        (any `pipeline` import does) also installs an audit hook that refuses, at run time,
        any urllib request in this process whose User-Agent is not the project's or whose
        headers hold an email-like value, so a path the static scan misses still fails.
        Bandwidth protection (D-190, pipeline/bandwidth.py and pipeline/bandwidth.yaml) sits in open_url, so every
        caller inherits it: schedule window, monthly budget and per-run cap checked before each request, a limit on
        open responses with a per-host gap between request starts, per-download and per-run caps enforced on the
        announced size and while reading, and bytes counted per source and host. download() adds conditional GET
        (ETag / Last-Modified, SHA-256 fallback) and resumable .part files (Range + If-Range, size and checksum
        checked on completion).
        Terms and robots (D-217, pipeline/source_access.py): open_url refuses any URL whose host has no recorded terms
        basis, any bls.gov URL that is not a documented BLS data product, and any URL the host's robots.txt disallows.
        Release archive (Paul, 2026-10-21; pipeline/release_archive.py): download() and fetch_bytes() keep every file as
        fetched under data/archive/<source>/<date>/ and record it in validation/release_archive_manifest.json.
        Offline mode (repro lane, decision record "offline reproduce route"): `make data` (fixtures) calls set_offline(),
        or GLASSBOX_OFFLINE=1 is set, and then every request in this process is refused before any connection
        (OfflineError, raised by open_url and by the audit hook below), so an offline build cannot fetch anything or
        write a release-archive record; callers that have an offline fallback (the committed sample) use it.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import ssl
import sys
import time
import http.client
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from pipeline import bandwidth

class OfflineError(ConnectionError):
    """A request made while offline mode is on (set_offline() or GLASSBOX_OFFLINE=1): refused before any connection."""


_OFFLINE_REASON: str | None = None


def set_offline(reason: str | None) -> None:
    """Refuse every request in this process from now on (reason given) or allow them again (None)."""
    global _OFFLINE_REASON
    _OFFLINE_REASON = reason


def offline() -> str | None:
    """Why requests are refused in this process, or None when they are allowed."""
    if _OFFLINE_REASON:
        return _OFFLINE_REASON
    return "GLASSBOX_OFFLINE=1" if os.environ.get("GLASSBOX_OFFLINE") == "1" else None


def _refuse_if_offline(url: str) -> None:
    why = offline()
    if why:
        raise OfflineError(f"offline ({why}): no request is made for {url}")


USER_AGENT = "Glassbox-pipeline/0.1 (open-source housing policy model; +https://glassbox.org)"  # BLS refuses the GitHub URL (403)


def user_agent() -> str:
    """Project identification only; no personal contact details, from any setting."""
    return USER_AGENT


# An email-like header value is refused (the regex has no literal address, so the Rules Gate's R5 does not flag it).
EMAIL_LIKE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Headers for every outbound request: the project User-Agent and Accept */* (some servers, e.g. fema.gov, refuse
    requests without Accept), plus `extra` (Range, Content-Type, ...). A caller cannot replace the User-Agent, and no
    header value may look like an email address."""
    out = {"User-Agent": user_agent(), "Accept": "*/*"}
    for k, v in (extra or {}).items():
        if k.lower() in ("user-agent", "from"):
            raise ValueError(f"header {k!r} is set by pipeline.http only")
        out[k] = v
    for k, v in out.items():
        if EMAIL_LIKE.search(str(v)):
            raise ValueError(f"header {k!r} looks like it holds an email address")
    return out


def request(url: str, *, extra_headers: dict[str, str] | None = None, data: bytes | None = None, method: str | None = None) -> urllib.request.Request:
    """A urllib Request carrying headers(extra_headers); method: e.g. "HEAD" (D-397, E-194 preflight), else urllib's default."""
    return urllib.request.Request(url, data=data, headers=headers(extra_headers), method=method)


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only after the target passes the terms-and-robots guard (D-217)."""

    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        from pipeline import source_access
        same_host_robots = source_access.is_robots_fetch(newurl) and urlparse(newurl).hostname == urlparse(req.full_url).hostname
        if not same_host_robots:
            with bandwidth.shared_slot(), source_access.redirect_from(req.full_url):  # a robots read for the target uses this response's slot (D-272: no deadlock); the narrow rule (D-444) needs the redirect's origin
                source_access.check(newurl)
        bandwidth.meter().gate(newurl, bandwidth.current_source())  # schedule, budget and run caps for the target too
        return super().redirect_request(req, fp, code, msg, hdrs, newurl)


def _https_handlers() -> list:
    """D-444: TLS verified against the same CA bundle download() uses (_ssl_context), for every request, so a robots.txt
    read and the file it allows trust the same roots; before, robots reads and urlopen() used the system store, and hosts
    whose root is only in the bundle read as "robots unavailable". Verification is never turned off."""
    ctx = _ssl_context()
    return [urllib.request.HTTPSHandler(context=ctx)] if ctx is not None else []




class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def open_url(url: str, *, timeout: float, extra_headers: dict[str, str] | None = None, data: bytes | None = None,
             follow_redirects: bool = True, context: ssl.SSLContext | None = None, method: str | None = None):
    """Open `url` with the project headers; returns the response (use as a context manager). With
    follow_redirects=False a redirect raises urllib.error.HTTPError, whose headers carry its Location.
    Bandwidth protection applies to every call (module docstring); a refusal raises bandwidth.BandwidthStop."""
    _refuse_if_offline(url)  # before the robots and terms check, which would itself fetch robots.txt
    from pipeline import source_access
    if not source_access.is_robots_fetch(url):
        source_access.check(url)  # terms basis, BLS documented products only, robots (D-217): every fetch, no bypass
    req = request(url, extra_headers=extra_headers, data=data, method=method)
    if not follow_redirects and context is not None:
        raise ValueError("open_url: context is only supported with follow_redirects=True")
    meter, src = bandwidth.meter(), bandwidth.current_source()
    meter.gate(url, src)
    release = meter.acquire(url)
    try:
        if follow_redirects and context is None:  # the installed opener carries _CheckedRedirect: redirects re-checked (D-217)
            resp = urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 (callers pass fixed https URLs)
        else:
            handlers = [*_https_handlers(), _NoRedirect] if not follow_redirects else [urllib.request.HTTPSHandler(context=context), _CheckedRedirect()]
            resp = urllib.request.build_opener(*handlers).open(req, timeout=timeout)
        return _Metered(resp, url, src, meter, release)
    except urllib.error.HTTPError:
        release()
        meter.count_request(url, src)  # 304, 404, a refused redirect: a request, with no body counted
        raise
    except BaseException:
        release()
        raise


def _content_length(resp) -> int | None:
    """Bytes this response will carry (Content-Length; the slice, for a 206), or None when not announced."""
    cl = (resp.headers.get("Content-Length") or "").strip()
    return int(cl) if cl.isdigit() else None


class _Metered:
    """A response that counts what is read, stops at the caps and frees its slot when closed or at end of body."""

    def __init__(self, resp, url: str, src: str, meter: bandwidth.Meter, release) -> None:
        self._resp, self._url, self._src, self._meter, self._release = resp, url, src, meter, release
        self._got, self._first, self._closed = 0, True, False
        try:
            meter.check_size(url, src, _content_length(resp))
        except bandwidth.BandwidthStop:
            self.close()
            raise

    def _count(self, n: int) -> None:
        self._got += n
        first, self._first = self._first, False
        try:
            self._meter.add(self._url, self._src, n, self._got, first)
        except bandwidth.BandwidthStop:
            self.close()
            raise

    def read(self, n: int | None = -1) -> bytes:
        if n is None or n < 0:  # whole body, in chunks so a cap stops it part way
            parts = []
            while chunk := self.read(1 << 20):
                parts.append(chunk)
            return b"".join(parts)
        data = self._resp.read(n)
        self._count(len(data))
        if not data and n:
            self._finish()
        return data

    def readinto(self, b) -> int:
        n = self._resp.readinto(b)
        self._count(n)
        if not n and len(b):
            self._finish()
        return n

    def readline(self, limit: int = -1) -> bytes:
        line = self._resp.readline(limit)
        self._count(len(line))
        if not line:
            self._finish()
        return line

    def __iter__(self):
        while line := self.readline():
            yield line

    def _finish(self) -> None:
        try:
            if self._first:  # a response closed before any read (refused, or body-less) is still a request
                self._first = False
                self._meter.count_request(self._url, self._src)
        finally:
            self._release()
            self._meter.flush()

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._finish()
            finally:
                self._resp.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self) -> None:  # a response dropped without close() still frees its slot
        release = self.__dict__.get("_release")
        if release is not None:
            release()

    def __getattr__(self, name: str):  # headers, status, geturl, getcode, getheader, ...
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._resp, name)


def fetch_bytes(url: str, *, timeout: float = 120) -> bytes:
    """One GET into memory with the project headers."""
    with open_url(url, timeout=timeout) as r:
        body = r.read()
    from pipeline import release_archive, source_access
    if not source_access.is_robots_fetch(url):
        release_archive.on_fetch(url, body, bandwidth.current_source())  # the bytes as fetched, dated (Paul, 2026-10-21)
    return body


def _audit(event: str, args: tuple) -> None:
    """Run-time guard on every urllib request made in this process (sys.audit event 'urllib.Request': url, data,
    headers, method). Raises before any connection if the User-Agent is not the project's or a header value is
    email-like."""
    if event != "urllib.Request":
        return
    _refuse_if_offline(str(args[0]))
    hdrs = {str(k).lower(): str(v) for k, v in dict(args[2] or {}).items()}
    if hdrs.get("user-agent") != USER_AGENT:
        raise RuntimeError(f"outbound request to {args[0]} without the project User-Agent: use pipeline.http")
    if "from" in hdrs or any(EMAIL_LIKE.search(v) for v in hdrs.values()):
        raise RuntimeError(f"outbound request to {args[0]} with an email-like or From header")


if not getattr(sys, "_glassbox_http_audit", False):  # audit hooks cannot be removed; install once per process
    sys.addaudithook(_audit)
    sys._glassbox_http_audit = True


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# Certificate bundles tried, in order, when the default store cannot verify a server (e.g. macOS lacking a
# newer root for ftp.cdc.gov). Verification always stays on; only the set of trusted roots differs.
_CA_BUNDLES = ("/opt/homebrew/etc/openssl@3/cert.pem", "/usr/local/etc/openssl@3/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt")


_ssl_failed: dict[str, bool] = {}


def _ssl_context() -> ssl.SSLContext | None:
    for path in _CA_BUNDLES:
        if os.path.exists(path):
            return ssl.create_default_context(cafile=path)
    return None


def _server_sha256(hdrs) -> str | None:
    """SHA-256 of the whole file when the server states it (Repr-Digest, RFC 9530; or Digest, RFC 3230), as hex."""
    for name in ("Repr-Digest", "Digest"):
        for part in (hdrs.get(name) or "").split(","):
            k, _, v = part.strip().partition("=")
            if k.lower() == "sha-256" and v:
                try:
                    digest = base64.b64decode(v.strip().strip(":"), validate=True)
                    return digest.hex() if len(digest) == 32 else None
                except ValueError:
                    return None
    return None


def download(url: str, dest: Path, retries: int = 4, timeout_s: int = 120, post_json: dict | None = None,
             expect: str | None = None) -> dict:
    """Download `url` to `dest` (POSTing `post_json` if given). Returns {"url", "bytes", "sha256"}.

    GETs are conditional when `dest` is the file we last stored for this URL (If-None-Match / If-Modified-Since); a 304
    keeps it. Without validators, a new file identical to `dest` (same SHA-256) leaves `dest` untouched. An interrupted
    GET keeps its .part file and resumes with Range + If-Range when the server gave an ETag or Last-Modified; the
    finished file must have the announced size and match any SHA-256 the server states or we stored for that ETag.
    POSTs are never conditional or resumed. Every request goes through open_url (bandwidth protection, D-190).

    `expect="zip"` (inferred when `dest` or the URL path ends in .zip) requires the PK\\x03\\x04 signature and a non-HTML
    Content-Type; an HTTP 200 "Request Rejected" page raises RuntimeError and nothing is written to `dest`."""
    _refuse_if_offline(url)  # nothing is created, archived or retried while offline
    if expect is None and (dest.suffix.lower() == ".zip" or urlparse(url).path.lower().endswith(".zip")):
        expect = "zip"
    host = urlparse(url).netloc
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    meter, src = bandwidth.meter(), bandwidth.current_source()
    cfg = meter.cfg
    plain_get = post_json is None
    stored = bandwidth.validators(dest) if plain_get else {}
    if stored.get("url") != url:
        stored = {}
    hashed: dict[str, str | None] = {}

    def old_sha() -> str | None:  # the file on disk, hashed only when needed (some are 0.6 GB)
        if "sha" not in hashed:
            hashed["sha"] = sha256_of(dest) if dest.exists() else None
        return hashed["sha"]

    cond: dict[str, str] = {}
    if plain_get and cfg["conditional_get"] and stored.get("sha256") and dest.exists() \
            and dest.stat().st_size == stored.get("bytes") and old_sha() == stored["sha256"]:
        if stored.get("etag"):  # the ETag is exact; Last-Modified (whole seconds) only when there is no ETag
            cond["If-None-Match"] = stored["etag"]
        elif stored.get("last_modified"):
            cond["If-Modified-Since"] = stored["last_modified"]
    extra, body = None, None
    if post_json is not None:
        extra, body = {"Content-Type": "application/json"}, json.dumps(post_json).encode()
    for attempt in range(retries + 1):
        partial = stored.get("partial") or {}
        validator = partial.get("etag") or partial.get("last_modified")
        offset = tmp.stat().st_size if tmp.exists() else 0
        if offset and not (plain_get and cfg["resume"] and validator):
            tmp.unlink()  # cannot prove the server's file is the one the .part began; start over
            offset = 0
        hdrs = {**(extra or {}), **cond}
        if offset:
            hdrs |= {"Range": f"bytes={offset}-", "If-Range": validator}
        context = _ssl_context() if attempt > 0 and _ssl_failed.get(host) else None
        try:
            with open_url(url, timeout=timeout_s, extra_headers=hdrs or None, data=body, context=context) as resp:
                rng = re.match(r"bytes (\d+)-\d+/(\d+)", resp.headers.get("Content-Range") or "")
                resumed = resp.status == 206 and offset and rng and int(rng.group(1)) == offset
                if resp.status == 206 and not offset:
                    raise RuntimeError(f"{url}: partial response (206) to a request for the whole file")
                if resp.status == 206 and not resumed:  # not the range we asked for: drop the .part, start over
                    tmp.unlink(missing_ok=True)
                    stored.pop("partial", None)
                    continue
                if resumed:
                    total = int(rng.group(2))
                    meter.check_size(url, src, total, offset)
                    meter.note("resumed", url, src, saved=offset)
                else:
                    offset, cl = 0, resp.headers.get("Content-Length")
                    total = int(cl) if cl and cl.isdigit() else None
                    partial = {"etag": resp.headers.get("ETag"), "last_modified": resp.headers.get("Last-Modified"), "total": total}
                    if plain_get:
                        stored = {**stored, "url": url, "partial": partial}
                        bandwidth.set_validators(dest, stored)
                expect_sha = _server_sha256(resp.headers) or (stored.get("sha256") if partial.get("etag") and
                                                                 partial.get("etag") == stored.get("etag") else None)
                ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                with tmp.open("ab" if resumed else "wb") as out:
                    while chunk := resp.read(1 << 20):
                        out.write(chunk)
            if expect == "zip":
                with tmp.open("rb") as f:
                    magic = f.read(4)
                if magic != b"PK\x03\x04" or ctype in ("text/html", "application/xhtml+xml"):
                    tmp.unlink(missing_ok=True)
                    stored.pop("partial", None)
                    raise RuntimeError(f"{url}: expected a zip but got Content-Type {ctype or 'unknown'} starting {magic!r}; not saved")
            size = tmp.stat().st_size
            if total is not None and size != total:
                raise http.client.IncompleteRead(b"", total - size)
            new_sha = sha256_of(tmp)
            if expect_sha and new_sha != expect_sha:
                tmp.unlink()
                stored.pop("partial", None)
                raise RuntimeError(f"{url}: SHA-256 {new_sha[:12]} does not match the expected {expect_sha[:12]}; .part discarded")
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 304 and cond:
                tmp.unlink(missing_ok=True)
                meter.note("skipped", url, src, saved=dest.stat().st_size)
                bandwidth.set_validators(dest, {k: v for k, v in stored.items() if k != "partial"}
                                         | {"checked_at": _now()})
                _archive(url, dest, old_sha(), src, stored.get("last_modified"), not_modified=True)  # confirmed current: a dated check
                return {"url": url, "bytes": dest.stat().st_size, "sha256": old_sha()}
            if exc.code == 416 and offset:
                whole = re.match(r"bytes \*/(\d+)", (exc.headers.get("Content-Range") if exc.headers else None) or "")
                if whole and int(whole.group(1)) == offset:  # the .part was already complete (stopped before its rename)
                    size, new_sha = offset, sha256_of(tmp)
                    break
                tmp.unlink(missing_ok=True)  # the .part no longer fits the server's file; start over
                stored.pop("partial", None)
                continue
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 ** attempt * 2)
                continue
            raise RuntimeError(f"{url}: HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, http.client.IncompleteRead, ConnectionResetError) as exc:
            if isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError):
                _ssl_failed[host] = True  # retry with another trusted CA bundle (verification stays on)
            if attempt < retries:
                time.sleep(2 ** attempt * 2)
                continue
            raise RuntimeError(f"{url}: {exc}") from exc
    else:
        raise RuntimeError(f"{url}: no complete download after {retries + 1} attempts")
    if dest.exists() and dest.stat().st_size == size and new_sha == old_sha():
        tmp.unlink()  # identical bytes: leave the file (and its timestamp) as it was
        meter.note("unchanged", url, src)
    else:
        tmp.replace(dest)
    if plain_get:
        bandwidth.set_validators(dest, {"url": url, "etag": partial.get("etag"), "last_modified": partial.get("last_modified"),
                                        "sha256": new_sha, "bytes": size, "checked_at": _now()})
    _archive(url, dest, new_sha, src, partial.get("last_modified"))
    return {"url": url, "bytes": size, "sha256": new_sha}


def _archive(url: str, dest: Path, sha: str, src: str, last_modified: str | None, not_modified: bool = False) -> None:
    """Release archive (pipeline/release_archive.py, Paul 2026-10-21): the file as fetched, under a dated path, never
    overwritten; identical bytes are recorded as unchanged with no second copy. An archive failure fails the fetch
    (fail-closed: no acquisition goes unrecorded)."""
    from pipeline import release_archive
    release_archive.on_download(url, dest, sha, src, last_modified, not_modified)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


urllib.request.install_opener(urllib.request.build_opener(*_https_handlers(), _CheckedRedirect()))  # urlopen() everywhere re-checks redirects (D-217) and verifies against the bundle (D-444)
