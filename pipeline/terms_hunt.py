"""Terms hunt for the five open terms questions (D-340; Paul 2026-11-07: "hunt").

What:   Reads terms, licence, disclaimer and metadata pages for the sources listed in D-334 as open terms questions
        (ADU transfer cells, PASDA, City of Philadelphia licence, New Hampshire town zoning layers, the six
        conditional registry sources) through pipeline/source_access.check() and pipeline.http (project User-Agent,
        no email header, robots, AI-agent rule, Crawl-delay). Each read records URL, UTC time, bytes, SHA-256 and the
        guard's verdict in validation/terms_hunt/evidence.json. The page bodies go to outputs/terms_hunt/raw/
        (git-ignored) so the reading in docs/TERMS-HUNT-2026-11.md can be checked against them. Hosts are registered
        with register_gated() on the D-340 basis for the read only: terms, licence, disclaimer and metadata pages;
        no data query, count or download. A refusal or an HTTP 403 is recorded and never worked around.
Usage:  uv run python -m pipeline.terms_hunt <source id> <url> [<url> ...]
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

from pipeline import bandwidth, source_access
from pipeline.http import fetch_bytes

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "validation/terms_hunt/evidence.json"
RAW = ROOT / "outputs/terms_hunt/raw"
BASIS = "D-340 terms hunt (Paul, 2026-11-07): terms, licence, disclaimer and metadata pages only"
SOURCE = "terms_hunt"


def read(url: str) -> dict:
    host = urlparse(url).hostname or ""
    row = {"url": url, "accessed_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    try:
        source_access.register_gated([host], BASIS)
        source_access.check(url)
        with bandwidth.source(SOURCE):
            b = fetch_bytes(url, timeout=30)
        sha = hashlib.sha256(b).hexdigest()
        RAW.mkdir(parents=True, exist_ok=True)
        (RAW / f"{sha}.bin").write_bytes(b)
        row |= {"verdict": "read", "bytes": len(b), "sha256": sha}
    except source_access.AccessRefused as e:
        row |= {"verdict": "refused by guard", "reason": str(e)[:300]}
    except Exception as e:  # network or HTTP error (a 403 among them): recorded, not retried around the guard
        row |= {"verdict": "error", "reason": f"{type(e).__name__}: {str(e)[:250]}"}
    return row


def main(argv: list[str]) -> None:
    sid, urls = argv[0], argv[1:]
    old = json.loads(OUT.read_text()) if OUT.exists() else {
        "what": "D-340 terms hunt reads (pipeline/terms_hunt.py); bodies in outputs/terms_hunt/raw/<sha256>.bin",
        "reads": {}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    for u in urls:
        r = read(u)
        old["reads"].setdefault(sid, []).append(r)
        print(sid, r["verdict"], u, r.get("sha256", ""), r.get("reason", ""), flush=True)
        OUT.write_text(json.dumps(old, indent=1) + "\n")  # after every read, so an interrupted run keeps its record


if __name__ == "__main__":
    main(sys.argv[1:])
