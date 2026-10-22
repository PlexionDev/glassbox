"""D-257 (Paul, 2026-10-21): one attempt to obtain California's as-published 2018-2019 HCD APR ADU files from the
Internet Archive, for the Raleigh fresh case's pre-cutoff ADU rate.

What:   terms   reads the Internet Archive's terms of use and both hosts' robots.txt, records their SHA-256.
        search  a fixed, pre-declared set of keyless CDX queries (QUERIES) for captures dated on or before Raleigh's
                cutoff (2020-12-31); a capture counts only if it is dated by then, is an actual data file (CSV or
                spreadsheet, HTTP 200 at capture), and is downloaded as captured (id_ form) and checksummed.
        Everything goes through pipeline.http (project User-Agent, bandwidth limits, the terms-and-robots guard) and
        every fetched file is kept by the release archive. One attempt only: no other site, no retry at another archive.
Data:   no outcome, fresh_cases outcome value or sealed note is read; nothing about North Carolina or Michigan.
Output: validation/fresh_adu/wayback_attempt.json.
Usage:  uv run --frozen python -m pipeline.fresh_adu_wayback terms|search
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode

from pipeline import bandwidth, source_access
from pipeline.http import fetch_bytes

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/fresh_adu/wayback_attempt.json"
HOSTS = ["web.archive.org", "archive.org"]
TERMS_URL = "https://archive.org/about/terms"
ROBOTS = ["https://web.archive.org/robots.txt", "https://archive.org/robots.txt"]
CUTOFF = "20201231"  # Raleigh as of 2020-12-31 (captures dated on or before this day)
# Declared before any query is sent: the dataset page and its downloads on data.ca.gov, the current resource's dump and
# API endpoints, and HCD's own site paths for APR data.
QUERIES = [
    {"url": "data.ca.gov/dataset/housing-element-annual-progress-report-apr-data-by-jurisdiction-and-year", "matchType": "prefix"},
    {"url": "data.ca.gov/datastore/dump/fe505d9b-8c36-42ba-ba30-08bc4f34e022", "matchType": "prefix"},
    {"url": "data.ca.gov/api/3/action/datastore_search", "matchType": "prefix", "filter": "original:.*fe505d9b.*"},
    {"url": "hcd.ca.gov", "matchType": "domain", "filter": "original:(?i).*(apr|annual.?progress).*\\.(csv|xlsx?)$"},
]
DATA_MIME = ("text/csv", "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream")
SOURCE = "fresh_adu_wayback"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _gate() -> None:
    source_access.register_gated(HOSTS, "Internet Archive (D-257 one attempt; terms of use and robots read first, hashes in validation/fresh_adu/wayback_attempt.json)")


def _load() -> dict:
    return json.loads(OUT.read_text()) if OUT.exists() else {"decision": "D-257", "what": __doc__.split("Data:")[0].strip()}


def terms() -> None:
    _gate()
    rec = _load()
    import urllib.error
    robots: dict[str, dict] = {}
    with bandwidth.source(SOURCE):
        t = fetch_bytes(TERMS_URL)
        for u in ROBOTS:
            try:
                b = fetch_bytes(u)
                robots[u] = {"status": 200, "sha256": _sha(b), "bytes": len(b)}
            except urllib.error.HTTPError as e:  # 404: no rules (pipeline/source_access.py)
                robots[u] = {"status": e.code, "rules": "none (404)" if e.code == 404 else "unreadable"}
    text = t.decode("utf-8", "replace")
    js_only = "Javascript is required" in text and len(t) < 5000
    rec["terms"] = {"url": TERMS_URL, "sha256": _sha(t), "bytes": len(t), "read_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    "readable_by_script": not js_only}
    rec["robots"] = robots
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({k: rec[k] for k in ("terms", "robots")}, indent=1))


def search() -> None:
    rec = _load()
    ta = rec.get("terms_assessment") or {}
    if ta.get("allows") is not True or not ta.get("assessed_by") or not ta.get("decision"):
        raise SystemExit("the Internet Archive's terms were not read and found to allow this use (terms_assessment.allows, assessed_by, decision): no CDX query is sent (D-257)")
    _gate()
    found, queries = [], []
    with bandwidth.source(SOURCE):
        for q in QUERIES:
            params = {**q, "to": CUTOFF, "output": "json", "fl": "timestamp,original,mimetype,statuscode,digest,length", "limit": "500"}
            url = "https://web.archive.org/cdx/search/cdx?" + urlencode(params)
            body = fetch_bytes(url)
            rows = json.loads(body or b"[]")
            rows = rows[1:] if rows and rows[0] and rows[0][0] == "timestamp" else rows
            queries.append({"query": q, "cdx_url": url, "rows": len(rows), "sha256": _sha(body)})
            for ts, orig, mime, status, digest, length in rows:
                if status == "200" and ts[:8] <= CUTOFF and (mime in DATA_MIME or orig.lower().endswith((".csv", ".xlsx", ".xls"))):
                    found.append({"timestamp": ts, "original": orig, "mimetype": mime, "cdx_digest": digest, "length": length})
        seen, files = set(), []
        for f in found:
            key = (f["original"], f["cdx_digest"])
            if key in seen:
                continue
            seen.add(key)
            cap = f"https://web.archive.org/web/{f['timestamp']}id_/{f['original']}"
            b = fetch_bytes(cap)
            head = b[:2000].decode("utf-8", "replace")
            files.append({**f, "capture_url": cap, "sha256": _sha(b), "bytes": len(b), "first_line": head.splitlines()[0][:300] if head else ""})
    rec["search"] = {"cutoff_inclusive": CUTOFF, "queries": queries, "candidate_captures": files,
                     "searched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({"queries": [{"q": x["query"]["url"], "rows": x["rows"]} for x in queries], "candidates": [{k: v for k, v in c.items() if k != "first_line"} | {"first_line": c["first_line"][:160]} for c in files]}, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["terms", "search"])
    {"terms": terms, "search": search}[ap.parse_args().cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
