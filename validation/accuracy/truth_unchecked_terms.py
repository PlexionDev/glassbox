"""Terms reading for the six unchecked D-042 truth rows (D-302): terms, licence and metadata pages only.

What:   Reads, for each Pennsylvania truth row whose source terms were unchecked (Blair, Carbon, Erie, Mifflin, Snyder,
        Union), the terms, licence and metadata pages of the service the row was counted from: the REST layer and
        service metadata (?f=json: copyright text, description, licence fields), the county GIS or hub page, and
        ArcGIS Online item metadata. Every request goes through pipeline.http (project User-Agent, no email in any
        header, bandwidth limits, the release archive) and pipeline.source_access.check() (terms basis, robots, the
        AI-agent rule, Crawl-delay); each host is registered with register_gated() on this reading's basis. A refusal
        or a failure is recorded as it is and never worked around.
Never:  no query endpoint (no count, no record, no geometry), no data download, no login, token, form or
        click-through, no contact with any county. Staff names, emails and phone numbers on the pages are not copied.
Output: validation/accuracy/truth_unchecked_terms_evidence.json (every fetch: URL, UTC time, status, bytes, SHA-256).
        Bodies are cached under data/truth_terms_audit/ (git-ignored) so a rerun repeats no request. The class of each
        row is read by hand from these pages and recorded in pipeline/access_extra.yaml `datasets:` and in
        validation/accuracy/truth_terms_review.py.
Usage:  uv run --frozen python validation/accuracy/truth_unchecked_terms.py [extra URL ...]
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import urllib.error
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline import bandwidth, source_access  # noqa: E402
from pipeline.http import fetch_bytes  # noqa: E402

EVIDENCE = ROOT / "validation/accuracy/truth_unchecked_terms_evidence.json"
CACHE = ROOT / "data/truth_terms_audit"
SOURCE = "truth_unchecked_terms"
BASIS = "D-302 terms reading of the six unchecked D-042 truth rows: terms, licence and metadata pages only"

PAGES = {
    "42013": ["https://gis.blaircountypa.gov/server/rest/services/CoB_Web/Parcels_Basic_External/MapServer/0?f=json",
              "https://gis.blaircountypa.gov/server/rest/services/CoB_Web/Parcels_Basic_External/MapServer?f=json",
              "https://www.arcgis.com/sharing/rest/search?q=Parcels_Basic_External&num=20&f=json"],
    "42025": ["https://gis.carboncounty.com/arcgis/rest/services/Parcels_Universal/MapServer/0?f=json",
              "https://gis.carboncounty.com/arcgis/rest/services/Parcels_Universal/MapServer?f=json",
              "https://carboncounty.com/services/geographical_information_systems_mapping/",
              "https://www.arcgis.com/sharing/rest/search?q=Parcels_Universal%20Carbon&num=20&f=json",
              "https://www.arcgis.com/sharing/rest/content/items/1a19ee2da86b4d1a992950627690475a?f=json",  # the service's own item
              "https://www.arcgis.com/sharing/rest/portals/dbmvQjTMiMGbWCNp?f=json"],  # the item's organisation (Carbon County GIS)
    "42049": ["https://gis.eriecountypa.gov/server/rest/services/Hosted/TaxParcel049_Final_WFL1/FeatureServer/1?f=json",
              "https://gis.eriecountypa.gov/server/rest/services/Hosted/TaxParcel049_Final_WFL1/FeatureServer?f=json",
              "https://www.arcgis.com/sharing/rest/search?q=TaxParcel049_Final_WFL1&num=20&f=json",
              "https://www.arcgis.com/sharing/rest/search?q=url%3Agis.eriecountypa.gov&num=50&f=json",
              "https://www.arcgis.com/sharing/rest/search?q=Erie%20County%20Pennsylvania%20tax%20parcels&num=25&f=json"],
    "42087": ["https://gis.mifflincountypa.gov/arcgis/rest/services/Hosted/parcels_101326/FeatureServer/0?f=json",
              "https://gis.mifflincountypa.gov/arcgis/rest/services/Hosted?f=json",
              "https://www.arcgis.com/sharing/rest/search?q=parcels_101326&num=20&f=json"],
    "42109": ["https://gis.unionco.org/server/rest/services/LandRecords/Snyder_Land_Records_3_6_26_Update/MapServer/1?f=json",
              "https://gis.unionco.org/server/rest/services/LandRecords/Snyder_Land_Records_3_6_26_Update/MapServer?f=json",
              "https://www.snydercounty.org/community-resources/geographic-info-system-gis/",
              "https://www.arcgis.com/sharing/rest/search?q=Snyder_Land_Records&num=20&f=json"],
    "42119": ["https://gis.unionco.org/server/rest/services/LandRecords/Union_Land_Records_3_6_26_Update/MapServer/9?f=json",
              "https://gis.unionco.org/server/rest/services/LandRecords/Union_Land_Records_3_6_26_Update/MapServer?f=json",
              "https://www.arcgis.com/sharing/rest/search?q=Union_Land_Records&num=20&f=json",
              "https://www.arcgis.com/sharing/rest/search?q=orgid%3AoX0kbxItOpLtURFa&num=100&f=json",  # the county GIS organisation's public items
              "https://www.arcgis.com/sharing/rest/content/items/08c79ef4ef78486ab018ded8d2a990ef?f=json",  # GIS Department hub
              "https://www.arcgis.com/sharing/rest/content/items/8981be43363f40ffac3155f4894956be?f=json",  # open-data hub (CC-BY-SA)
              "https://www.arcgis.com/sharing/rest/content/items/8981be43363f40ffac3155f4894956be/data?f=json",
              "https://www.arcgis.com/sharing/rest/search?q=group%3A067ef3aa0da4481083d9d50f54eecdcc&num=100&f=json"],  # that hub's catalogue
}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _evidence() -> dict:
    return json.loads(EVIDENCE.read_text()) if EVIDENCE.exists() else {"decision": "D-302", "basis": BASIS, "fetches": {}}


def get(url: str, ev: dict) -> dict:
    """One request through the guard, cached by URL; a refusal or failure is recorded, never retried around."""
    if "/query" in urllib.parse.urlparse(url).path:
        raise SystemExit(f"{url}: query endpoints are not read here")
    path = CACHE / _sha(url.encode())
    if url in ev["fetches"]:
        r = dict(ev["fetches"][url])
        if path.exists():
            r["body"] = path.read_bytes()
        return r
    source_access.register_gated([urllib.parse.urlparse(url).hostname or ""], BASIS)
    r: dict = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    b = None
    try:
        with bandwidth.source(SOURCE):
            b = fetch_bytes(url, timeout=90)
        r.update(status=200, sha256=_sha(b), bytes=len(b))
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b)
    except source_access.AccessRefused as e:
        r["refused"] = str(e)[:400]
    except urllib.error.HTTPError as e:
        r["status"] = e.code
    except Exception as e:  # noqa: BLE001 (network failures are recorded as not reachable)
        r["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    ev["fetches"][url] = dict(r)
    EVIDENCE.write_text(json.dumps(ev, indent=1, sort_keys=True) + "\n")
    if b is not None:
        r["body"] = b
    return r


def main(argv: list[str]) -> int:
    ev = _evidence()
    urls = argv or [u for v in PAGES.values() for u in v]
    for u in urls:
        r = get(u, ev)
        print(u, {k: v for k, v in r.items() if k != "body"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
