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
"""

from __future__ import annotations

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


def request(url: str, *, extra_headers: dict[str, str] | None = None, data: bytes | None = None) -> urllib.request.Request:
    """A urllib Request carrying headers(extra_headers)."""
    return urllib.request.Request(url, data=data, headers=headers(extra_headers))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def open_url(url: str, *, timeout: float, extra_headers: dict[str, str] | None = None, data: bytes | None = None,
             follow_redirects: bool = True, context: ssl.SSLContext | None = None):
    """Open `url` with the project headers; returns the response (use as a context manager). With
    follow_redirects=False a redirect raises urllib.error.HTTPError, whose headers carry its Location."""
    req = request(url, extra_headers=extra_headers, data=data)
    if not follow_redirects and context is not None:
        raise ValueError("open_url: context is only supported with follow_redirects=True")
    if follow_redirects:
        return urllib.request.urlopen(req, timeout=timeout, context=context)  # noqa: S310 (callers pass fixed https URLs)
    return urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout)


def fetch_bytes(url: str, *, timeout: float = 120) -> bytes:
    """One GET into memory with the project headers."""
    with open_url(url, timeout=timeout) as r:
        return r.read()


def _audit(event: str, args: tuple) -> None:
    """Run-time guard on every urllib request made in this process (sys.audit event 'urllib.Request': url, data,
    headers, method). Raises before any connection if the User-Agent is not the project's or a header value is
    email-like."""
    if event != "urllib.Request":
        return
    hdrs = {str(k).lower(): str(v) for k, v in dict(args[2] or {}).items()}
    if hdrs.get("user-agent") != USER_AGENT:
        raise RuntimeError(f"outbound request to {args[0]} without the project User-Agent: use pipeline.http")
    if "from" in hdrs or any(EMAIL_LIKE.search(v) for v in hdrs.values()):
        raise RuntimeError(f"outbound request to {args[0]} with an email-like or From header")


if not getattr(sys, "_glassbox_http_audit", False):  # audit hooks cannot be removed; install once per process
    sys.addaudithook(_audit)
    sys._glassbox_http_audit = True


MIN_INTERVAL_S = 1.0
_last_request: dict[str, float] = {}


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


def download(url: str, dest: Path, retries: int = 4, timeout_s: int = 120, post_json: dict | None = None) -> dict:
    """Download `url` to `dest` (POSTing `post_json` if given). Returns {"url", "bytes", "sha256"}."""
    host = urlparse(url).netloc
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(retries + 1):
        wait = MIN_INTERVAL_S - (time.monotonic() - _last_request.get(host, 0.0))
        if wait > 0:
            time.sleep(wait)
        _last_request[host] = time.monotonic()
        extra, body = None, None
        if post_json is not None:
            extra, body = {"Content-Type": "application/json"}, json.dumps(post_json).encode()
        context = _ssl_context() if attempt > 0 and _ssl_failed.get(host) else None
        try:
            with open_url(url, timeout=timeout_s, extra_headers=extra, data=body, context=context) as resp, tmp.open("wb") as out:
                while chunk := resp.read(1 << 20):
                    out.write(chunk)
            break
        except urllib.error.HTTPError as exc:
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
    tmp.replace(dest)
    return {"url": url, "bytes": dest.stat().st_size, "sha256": sha256_of(dest)}
