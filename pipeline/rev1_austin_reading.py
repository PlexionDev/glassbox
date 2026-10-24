"""D-286 revision candidate 1: Austin HOME's covered zones read from the official ordinance text (rule b), for the tuning
retrocast austin_home_2023. Read AFTER the outcome was known (tuning case), not blind.

What:   Reads the City of Austin's site terms page and robots.txt, then Ordinance No. 20231207-001 (HOME phase 1, as
        cited in validation/retrocasts/austin_home_2023/overlay.yaml), all through pipeline.http (project User-Agent,
        bandwidth limits, the terms-and-robots guard), every file kept by the release archive. Records URL and SHA-256 in
        validation/revision1/austin_reading_sources.json and writes the text to outputs/rev1/austin/ (git-ignored).
        The reading itself is hand-written in validation/revision1/austin_reading.json. Reform text only: no permit file.
Usage:  uv run --frozen python -m pipeline.rev1_austin_reading
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import sys
import urllib.error
from pathlib import Path

from pipeline import bandwidth, source_access
from pipeline.http import fetch_bytes

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/revision1/austin_reading_sources.json"
TEXT = ROOT / "outputs/rev1/austin"
HOSTS = ["services.austintexas.gov", "www.austintexas.gov"]
TERMS = "https://www.austintexas.gov/page/privacy-policy"  # the site's policy page (no separate terms-of-use page: /page/legal-notices and /page/terms-use answer 404)
DOCS = {"Ordinance No. 20231207-001 (HOME phase 1)": "https://services.austintexas.gov/edims/document.cfm?id=421611"}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _text(b: bytes) -> str:
    from pypdf import PdfReader
    try:
        return "\n".join(f"[page {i + 1}]\n" + (p.extract_text() or "") for i, p in enumerate(PdfReader(io.BytesIO(b)).pages))
    except Exception:  # noqa: BLE001 (an HTML page)
        return b.decode("utf-8", "replace")


def main() -> int:
    extra = dict(arg.split("=", 1) for arg in sys.argv[1:])  # label=url for further official documents
    docs = {**DOCS, **extra}
    rec = json.loads(OUT.read_text()) if OUT.exists() else {"decision": "D-286", "label": "read after the outcome was known (tuning case), not blind", "docs": {}}
    rec["fetched_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    TEXT.mkdir(parents=True, exist_ok=True)
    with bandwidth.source("rev1_austin_reading"):
        source_access.register_gated(HOSTS, "D-286: City of Austin official ordinance text (site terms page read first, robots checked by the guard)")
        try:
            t = fetch_bytes(TERMS)
            rec["terms"] = {"url": TERMS, "status": 200, "sha256": _sha(t), "bytes": len(t)}
            (TEXT / "terms.txt").write_text(_text(t))
        except urllib.error.HTTPError as e:
            rec["terms"] = {"url": TERMS, "status": e.code}
        except source_access.AccessRefused as e:
            rec["terms"] = {"url": TERMS, "refused": str(e)}
        if rec["terms"].get("status") != 200:
            rec["skipped"] = "no terms reading: no document fetched"
        else:
            for h in HOSTS:
                try:
                    b = fetch_bytes(f"https://{h}/robots.txt")
                    rec.setdefault("robots", {})[h] = {"status": 200, "sha256": _sha(b)}
                except urllib.error.HTTPError as e:
                    rec.setdefault("robots", {})[h] = {"status": e.code}
            for label, u in docs.items():
                try:
                    b = fetch_bytes(u)
                except (source_access.AccessRefused, urllib.error.HTTPError) as e:
                    rec["docs"][label] = {"url": u, "refused": str(e)}
                    continue
                rec["docs"][label] = {"url": u, "sha256": _sha(b), "bytes": len(b)}
                (TEXT / f"{_sha(b)[:12]}.txt").write_text(_text(b))
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(rec, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
