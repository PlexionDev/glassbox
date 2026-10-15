"""Polite file downloader for `make data`.

What:   Downloads one URL to a file and returns its SHA-256 and size.
Why:    Every source is fetched from its authoritative URL (Rules Gate R7);
        checksums let anyone confirm they got the same bytes (provenance).
Method: identifies itself, waits >= 1 s between requests to the same host,
        retries 429/5xx with back-off. Standard library only; no API keys.
"""

from __future__ import annotations

import hashlib
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

USER_AGENT = "PERMIT-pipeline/0.1 (open-source housing policy model; +https://github.com/PlexionDev/permit)"
MIN_INTERVAL_S = 1.0
_last_request: dict[str, float] = {}


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, retries: int = 4, timeout_s: int = 120) -> dict:
    """Download `url` to `dest`. Returns {"url", "bytes", "sha256"}."""
    host = urlparse(url).netloc
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(retries + 1):
        wait = MIN_INTERVAL_S - (time.monotonic() - _last_request.get(host, 0.0))
        if wait > 0:
            time.sleep(wait)
        _last_request[host] = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp, tmp.open("wb") as out:
                while chunk := resp.read(1 << 20):
                    out.write(chunk)
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(2 ** attempt * 2)
                continue
            raise RuntimeError(f"{url}: HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < retries:
                time.sleep(2 ** attempt * 2)
                continue
            raise RuntimeError(f"{url}: {exc}") from exc
    tmp.replace(dest)
    return {"url": url, "bytes": dest.stat().st_size, "sha256": sha256_of(dest)}
