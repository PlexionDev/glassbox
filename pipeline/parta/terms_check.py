"""Part A terms reads for the sources marked "to check" (docs/ACCURACY-PARTA-REGISTRATION.md §2 and §7; D-297, D-319).

What:   For each source the registration marks "to check" (USGS landslide inventory, OSMRE e-AMLIS, NPS National
        Register, PAD-US, EPA CWNS, EPA community water system service areas) and the sources that stay out unless
        their terms clearly clear (NCED, PA agricultural easements), reads the publisher's terms or data pages through
        pipeline/source_access.check() and pipeline.http (project User-Agent, no email header, robots, AI-agent rule,
        Crawl-delay), and records URL, UTC time, bytes, SHA-256 and the guard's verdict. Hosts are registered with
        register_gated() on the E-185 basis for the read only; a source is used later only if its terms are clearly
        open (the reading is in validation/parta/terms_review.json, written by hand from these pages).
Why:    Registration §7: every fetch through the guard with a terms row and an archive SHA-256; a refusal (an ArcGIS
        Online robots 403 among them) is recorded and never worked around.
Usage:  uv run python -m pipeline.parta.terms_check [--only id,...] | --url <id> <url> | --robots <id> <robots url> <target url>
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

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "validation/parta/terms_evidence.json"
BASIS = "E-185 Part A terms read (registration §7, approved D-297): terms and data pages only"
SOURCE = "parta_terms"

PAGES: dict[str, list[str]] = {
    "usgs_landslide_inventory": [
        "https://www.usgs.gov/programs/landslide-hazards/science/us-landslide-inventory",
        "https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
    ],
    "osmre_eamlis": [
        "https://amlis.osmre.gov/",
        "https://www.osmre.gov/disclaimer",
    ],
    "nps_nrhp_spatial": [
        "https://www.nps.gov/subjects/nationalregister/data-downloads.htm",
        "https://www.nps.gov/aboutus/disclaimer.htm",
    ],
    "usgs_padus": [
        "https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download",
    ],
    "epa_cwns_2022": [
        "https://www.epa.gov/cwns",
        "https://www.epa.gov/web-policies-and-procedures/epa-disclaimers",
    ],
    "epa_cws_service_areas": [
        "https://www.epa.gov/ground-water-and-drinking-water/community-water-system-service-area-boundaries",
    ],
    "nced": [
        "https://www.conservationeasement.us/",
    ],
    "pa_ag_easements_pasda": [
        "https://www.pasda.psu.edu/uci/SearchResults.aspx?Keyword=agricultural+conservation+easement",
    ],
}


def read(url: str) -> dict:
    host = urlparse(url).hostname or ""
    row = {"url": url, "accessed_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    try:
        source_access.register_gated([host], BASIS)
        source_access.check(url)
        with bandwidth.source(SOURCE):
            b = fetch_bytes(url, timeout=60)
        row |= {"verdict": "read", "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    except source_access.AccessRefused as e:
        row |= {"verdict": "refused by guard", "reason": str(e)[:300]}
    except Exception as e:  # network or HTTP error: recorded, not retried around the guard
        row |= {"verdict": "error", "reason": f"{type(e).__name__}: {str(e)[:250]}"}
    return row


def main(argv: list[str]) -> None:
    if "--url" in argv:  # one extra page for a source: --url <source id> <url>
        i = argv.index("--url")
        sid, u = argv[i + 1], argv[i + 2]
        old = json.loads(OUT.read_text())
        r = read(u)
        old["reads"].setdefault(sid, []).append(r)
        print(sid, r["verdict"], u, r.get("reason", ""))
        OUT.write_text(json.dumps(old, indent=1) + "\n")
        return
    if "--robots" in argv:  # --robots <source id> <robots.txt URL> <URL the stack would request>: robots read, then the guard's verdict
        i = argv.index("--robots")
        sid, robots_url, target = argv[i + 1], argv[i + 2], argv[i + 3]
        old = json.loads(OUT.read_text())
        r = read(robots_url)
        try:
            source_access.check(target)  # robots rules already read in this process: no further request
            r["verdict_for_target"] = "allowed"
        except Exception as e:
            r["verdict_for_target"] = f"refused: {str(e)[:300]}"
        r["target"] = target
        old["reads"].setdefault(sid, []).append(r)
        print(sid, r["verdict"], r.get("verdict_for_target"), r.get("reason", ""))
        OUT.write_text(json.dumps(old, indent=1) + "\n")
        return
    only = set(argv[argv.index("--only") + 1].split(",")) if "--only" in argv else None
    old = json.loads(OUT.read_text()) if OUT.exists() else {"what": "E-185 Part A terms reads (D-319)", "reads": {}}
    for sid, urls in PAGES.items():
        if only and sid not in only:
            continue
        old["reads"].setdefault(sid, [])
        for u in urls:
            r = read(u)
            old["reads"][sid].append(r)
            print(sid, r["verdict"], u, r.get("reason", ""))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(old, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
