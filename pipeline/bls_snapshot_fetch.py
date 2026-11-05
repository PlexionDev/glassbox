"""D-296: the single frozen BLS CPI and PPI snapshot, fetched once through pipeline.http.

What:   Downloads each file in pipeline.source_access.BLS_SNAPSHOT_FILES (the only bls.gov files outside QCEW open
        data the guard passes) to data/raw/bls_cpi_ppi_snapshot/. Every request goes through pipeline.http.open_url:
        the guard (robots, AI-agent rule, Crawl-delay, and the one-fetch rule: a file already archived is refused),
        bandwidth protection and the release archive, which keeps the bytes with their SHA-256. A refusal or an HTTP
        error stops the run; no other publisher is substituted and no file is fetched twice.
Run:    uv run --frozen python -m pipeline.bls_snapshot_fetch [URL ...]   (default: every listed file not yet archived)
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlparse

from pipeline import bandwidth, http, source_access

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / source_access.BLS_SNAPSHOT_SOURCE


def main(argv: list[str]) -> int:
    urls = argv or sorted(u for u in source_access.BLS_SNAPSHOT_FILES if not source_access.bls_snapshot_archived(u))
    for url in urls:
        if not source_access.bls_snapshot_file(url):
            raise SystemExit(f"{url}: not a D-296 snapshot file")
        with bandwidth.source(source_access.BLS_SNAPSHOT_SOURCE):
            rec = http.download(url, RAW / Path(urlparse(url).path).name, timeout_s=600)
        print(f"{url} {rec['bytes']} bytes sha256 {rec['sha256']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
