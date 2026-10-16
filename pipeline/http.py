"""Polite file downloader for `make data`.

What:   Downloads one URL to a file and returns its SHA-256 and size.
Why:    Every source is fetched from its authoritative URL (Rules Gate R7);
        checksums let anyone confirm they got the same bytes (provenance).
Method: identifies itself, waits >= 1 s between requests to the same host,
        retries 429/5xx with back-off. Standard library only; no API keys.
        If GLASSBOX_CONTACT_EMAIL is set (e.g. in a local .env), it is added to
        the User-Agent, as some publishers ask; it is optional and never
        hard-coded. POST with a JSON body is supported for keyless APIs.
"""

from __future__ import annotations

import hashlib
import json
import os
import ssl
import time
import http.client
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

USER_AGENT = "Glassbox-pipeline/0.1 (open-source housing policy model; +https://glassbox.org)"  # BLS refuses the GitHub URL (403)


def user_agent() -> str:
    contact = os.environ.get("GLASSBOX_CONTACT_EMAIL", "").strip()
    return f"{USER_AGENT[:-1]}; {contact})" if contact else USER_AGENT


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
        headers = {"User-Agent": user_agent(), "Accept": "*/*"}  # some servers (fema.gov) refuse requests with no Accept header
        body = None
        if post_json is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(post_json).encode()
        req = urllib.request.Request(url, data=body, headers=headers)
        context = _ssl_context() if attempt > 0 and _ssl_failed.get(host) else None
        try:
            with urllib.request.urlopen(req, timeout=timeout_s, context=context) as resp, tmp.open("wb") as out:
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
