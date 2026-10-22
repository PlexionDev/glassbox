"""D-261 (Paul, 2026-10-21): settle from each city's ordinance text whether the fresh cases' reforms changed ADU rules.

What:   Reads each city's website terms page and robots.txt, then the official ordinance or text-change documents, all
        through pipeline.http (project User-Agent, bandwidth limits, the terms-and-robots guard) with every file kept by
        the release archive; records each file's URL and SHA-256 in validation/fresh_adu/ordinance_sources.json and writes
        the extracted text to outputs/fresh_adu/ (git-ignored) for reading. Reform text only: no outcome, permit result,
        sealed note or North Carolina or Michigan model output is read.
Usage:  uv run --frozen python -m pipeline.fresh_adu_ordinances
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import urllib.error
from pathlib import Path

from pipeline import bandwidth, source_access
from pipeline.http import fetch_bytes

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/fresh_adu/ordinance_sources.json"
TEXT = ROOT / "outputs/fresh_adu"
SOURCE = "fresh_adu_ordinances"
CITIES = {
    "raleigh_missing_middle_2021": {
        "hosts": ["raleighnc.gov", "cityofraleigh0drupal.blob.core.usgovcloudapi.net"],
        "terms": "https://raleighnc.gov/engage-city/services/web-legal-notices",
        "docs": {"TC-5-20 (ordinance 263-TC-451) text change as presented to City Council":
                 "https://cityofraleigh0drupal.blob.core.usgovcloudapi.net/drupal-prod/COR22/TC-05-20.pdf"},
    },
    "grand_rapids_housing_now_2018": {
        "hosts": ["www.grandrapidsmi.gov"],
        "terms": "https://www.grandrapidsmi.gov/privacy-policy/",
        "docs": {"City Commission agenda action request, 2018-12-18, with the ADU zoning text amendment":
                 "https://www.grandrapidsmi.gov/media/crwjbapb/agenda-action-request-dec-2018.pdf"},
    },
}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _text(b: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join(f"[page {i + 1}]\n" + (p.extract_text() or "") for i, p in enumerate(PdfReader(io.BytesIO(b)).pages))


def main() -> int:
    rec = {"decision": "D-261", "fetched_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "cases": {}}
    TEXT.mkdir(parents=True, exist_ok=True)
    with bandwidth.source(SOURCE):
        for case, c in CITIES.items():
            source_access.register_gated(c["hosts"], f"{case}: official city ordinance text (D-261; site terms page read first, robots checked by the guard)")
            r: dict = {"terms": {}, "robots": {}, "docs": {}}
            try:
                _case(c, r, case)
            except source_access.AccessRefused as e:  # the guard's refusal stands: recorded, never bypassed
                r["refused"] = str(e)
            rec["cases"][case] = r
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(rec, indent=1))
    return 0


def _case(c: dict, r: dict, case: str) -> None:
    try:
        t = fetch_bytes(c["terms"])
        r["terms"] = {"url": c["terms"], "status": 200, "sha256": _sha(t), "bytes": len(t)}
    except urllib.error.HTTPError as e:  # the site refuses scripts (e.g. a bot shield): read in a browser instead
        r["terms"] = {"url": c["terms"], "status": e.code, "note": "refused to a script; read separately (see the record's terms_reading)"}
    for h in c["hosts"]:
        u = f"https://{h}/robots.txt"
        try:
            b = fetch_bytes(u)
            r["robots"][h] = {"status": 200, "sha256": _sha(b), "bytes": len(b)}
        except urllib.error.HTTPError as e:
            r["robots"][h] = {"status": e.code}
    for label, u in c["docs"].items():
        b = fetch_bytes(u)
        r["docs"][label] = {"url": u, "sha256": _sha(b), "bytes": len(b)}
        (TEXT / f"{case}__{_sha(b)[:12]}.txt").write_text(_text(b))


if __name__ == "__main__":
    raise SystemExit(main())
