"""D-261 (Paul, 2026-10-21): settle from each city's ordinance text whether the fresh cases' reforms changed ADU rules.

What:   Reads each city's website terms page and robots.txt, then the official ordinance or text-change documents, all
        through pipeline.http (project User-Agent, bandwidth limits, the terms-and-robots guard) with every file kept by
        the release archive; records each file's URL and SHA-256 in validation/fresh_adu/ordinance_sources.json (merged
        into the file, never replacing what is there) and writes the extracted text to outputs/fresh_adu/ (git-ignored)
        for reading. Documents are fetched only from hosts whose terms have a recorded reading (TERMS_READ_ELSEWHERE for
        a site that refuses scripts its terms page); a refusal or error is recorded, never bypassed. The readings and
        findings are hand-written in validation/fresh_adu/ordinance_findings.json. Reform text only: no outcome, permit result,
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
        "hosts": ["raleighnc.gov", "cityofraleigh0drupal.blob.core.usgovcloudapi.net", "udo.raleighnc.gov"],
        "terms": "https://raleighnc.gov/engage-city/services/web-legal-notices",
        "docs": {"TC-5-20 (ordinance 263-TC-451) text change as presented to City Council":
                 "https://cityofraleigh0drupal.blob.core.usgovcloudapi.net/drupal-prod/COR22/TC-05-20.pdf"},
        # Probes of the city's UDO site when the ordinance host was refused (they do not show TC-5-20's changes).
        "probes": {"udo.raleighnc.gov": ["https://udo.raleighnc.gov/revisions-history",
                                         "https://udo.raleighnc.gov/revisions-history?field_ordinance_number_value=263-TC-451",
                                         "https://udo.raleighnc.gov/book/export/html/196"]},
    },
    "grand_rapids_housing_now_2018": {
        "hosts": ["www.grandrapidsmi.gov"],
        "terms": "https://www.grandrapidsmi.gov/privacy-policy/",
        "docs": {"City Commission agenda action request, 2018-12-18, with the ADU zoning text amendment":
                 "https://www.grandrapidsmi.gov/media/crwjbapb/agenda-action-request-dec-2018.pdf"},
    },
}


# A site that refuses scripts its terms page: the terms were read another way (validation/fresh_adu/ordinance_findings.json).
TERMS_READ_ELSEWHERE = {"raleigh_missing_middle_2021": "raleighnc.gov web legal notices, read with WebFetch on 2026-10-21 (D-261)"}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _text(b: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join(f"[page {i + 1}]\n" + (p.extract_text() or "") for i, p in enumerate(PdfReader(io.BytesIO(b)).pages))


def main() -> int:
    rec = json.loads(OUT.read_text()) if OUT.exists() else {"decision": "D-261", "cases": {}}
    rec["fetched_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    TEXT.mkdir(parents=True, exist_ok=True)
    with bandwidth.source(SOURCE):
        for case, c in CITIES.items():
            source_access.register_gated(c["hosts"], f"{case}: official city ordinance text (D-261; site terms page read first, robots checked by the guard)")
            r: dict = {"terms": {}, "robots": {}, "docs": {}}
            try:
                _case(c, r, case)
            except source_access.AccessRefused as e:  # the guard's refusal stands: recorded, never bypassed
                r["refused"] = str(e)
            except Exception as e:  # noqa: BLE001 (any other failure is recorded, not hidden)
                r["error"] = f"{type(e).__name__}: {e}"
            rec["cases"][case] = r
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(rec, indent=1))
    return 0


def _case(c: dict, r: dict, case: str) -> None:
    try:
        t = fetch_bytes(c["terms"])
        r["terms"] = {"url": c["terms"], "status": 200, "sha256": _sha(t), "bytes": len(t)}
    except urllib.error.HTTPError as e:  # the site refuses scripts (e.g. a bot shield): read in a browser instead
        r["terms"] = {"url": c["terms"], "status": e.code, "note": "refused to a script; read separately (validation/fresh_adu/ordinance_findings.json terms_reading)"}
    if r["terms"].get("status") != 200 and case not in TERMS_READ_ELSEWHERE:
        r["skipped"] = "no terms reading recorded for this site: no document fetched"
        return
    for h in c["hosts"]:
        u = f"https://{h}/robots.txt"
        try:
            b = fetch_bytes(u)
            r["robots"][h] = {"status": 200, "sha256": _sha(b), "bytes": len(b)}
        except urllib.error.HTTPError as e:
            r["robots"][h] = {"status": e.code}
    for label, u in c["docs"].items():
        try:
            b = fetch_bytes(u)
        except source_access.AccessRefused as e:  # recorded; the probes below still run
            r["docs"][label] = {"url": u, "refused": str(e)}
            continue
        r["docs"][label] = {"url": u, "sha256": _sha(b), "bytes": len(b)}
        (TEXT / f"{case}__{_sha(b)[:12]}.txt").write_text(_text(b))
    for host, urls in (c.get("probes") or {}).items():
        for u in urls:
            b = fetch_bytes(u)
            r.setdefault("probes", {})[u] = {"sha256": _sha(b), "bytes": len(b)}


if __name__ == "__main__":
    raise SystemExit(main())
