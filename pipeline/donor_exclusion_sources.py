"""D-274 donor exclusions: read each listed reform's official text (legal facts only) for validation/retrocasts/fresh_donor_exclusions.json.

What:   For each city in SOURCES, reads its website terms page (the first candidate that answers), then the official
        ordinance, council record or city page that states the reform's adoption and effective dates, all through
        pipeline.http (project User-Agent, bandwidth limits, the terms-and-robots guard), so the release archive keeps
        every file. Records each file's URL, status and SHA-256 in validation/retrocasts/fresh_donor_exclusion_sources.json
        (merged, never replacing what is there) and writes extracted text to outputs/donor_exclusions/ (git-ignored) for
        reading. A refusal or error is recorded, never bypassed. The readings (citation, dates) are hand-written into the
        exclusion list. Reform text only: no permit count, outcome or model output is read.
Usage:  uv run --frozen python -m pipeline.donor_exclusion_sources [city ...]
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
import urllib.error
from pathlib import Path

from pipeline import bandwidth, source_access
from pipeline.http import fetch_bytes

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/retrocasts/fresh_donor_exclusion_sources.json"
TEXT = ROOT / "outputs/donor_exclusions"
SOURCE = "donor_exclusion_sources"
SOURCES = {
    "saint_paul": {
        "hosts": ["www.stpaul.gov"],
        "terms": ["https://www.stpaul.gov/website-policies"],
        "docs": {
            "City Council Ordinance 22-1 (1-4 Unit Housing Study Phase 1)": "https://www.stpaul.gov/sites/default/files/2022-01/CC%20Ordinance%2022-1%201-4%20Unit%20Housing%20Study%20Phase%201.pdf",
            "City Council Ordinance 23-43 (1-6 unit housing)": "https://www.stpaul.gov/sites/default/files/2023-11/CC_Ordinance_23-43.pdf",
            "City page: 1-4 Unit Housing Study (adoption and effective dates)": "https://www.stpaul.gov/departments/planning-and-economic-development/planning/completed-projects/1-4-unit-housing-study",
            "City page: 1-6 unit housing (Ordinance 23-43 dates)": "https://www.stpaul.gov/departments/planning-and-economic-development/planning/current-activities/1-6-unit-housing",
        },
    },
    "texas_sb15": {
        "hosts": ["capitol.texas.gov"],
        "terms": ["https://capitol.texas.gov/AboutUs/Privacy.aspx", "https://capitol.texas.gov/Resources/Policies.aspx", "https://capitol.texas.gov/AboutUs/Policies.aspx"],
        "docs": {
            "SB 15 (89th Legislature, Regular Session), enrolled text": "https://capitol.texas.gov/tlodocs/89R/billtext/html/SB00015F.htm",
            "SB 15 enrolled bill analysis": "https://capitol.texas.gov/tlodocs/89R/analysis/html/SB00015F.htm",
        },
    },
    "census_2020_texas": {  # SB 15's population tests (Gov. Code 311.005(3): the most recent federal decennial census)
        # api.census.gov is refused by the source guard (its robots.txt is an HTML page), so the Population Estimates
        # file on www2.census.gov is read: its ESTIMATESBASE2020 column is the April 1, 2020 base built from the census.
        "hosts": ["www.census.gov", "www2.census.gov"],
        "terms": ["https://www.census.gov/data/developers/about/terms-of-service.html"],
        "docs": {
            "Census Bureau subcounty population estimates, Texas (SUB-EST2023_48: places, place parts by county, counties)": "https://www2.census.gov/programs-surveys/popest/datasets/2020-2023/cities/totals/sub-est2023_48.csv",
        },
    },
    "arlington_va": {
        "hosts": ["www.arlingtonva.us"],
        "terms": ["https://www.arlingtonva.us/Home/Terms-Conditions"],
        "docs": {
            "County news release: County Board Adopts Expanded Housing Options (2023-03-22)": "https://www.arlingtonva.us/About-Arlington/Newsroom/Articles/2023/County-Board-Adopts-Expanded-Housing-Options",
            "County Board statement on the EHO appeal decision (2025-06-25)": "https://www.arlingtonva.us/About-Arlington/Newsroom/Articles/2025/County-Board-Statement-regarding-the-Recent-EHO-Trial-Appeal-Decision",
        },
    },
    "alexandria_va": {
        "hosts": ["www.alexandriava.gov"],
        "terms": ["https://www.alexandriava.gov/Legal"],
        "docs": {
            "City page: Zoning for Housing/Housing for All (Council action 2023-11-28)": "https://www.alexandriava.gov/go/4303",
        },
    },
    "bloomington_in": {
        "hosts": ["bloomington.in.gov"],
        "terms": ["https://bloomington.in.gov/web"],
        "docs": {
            "Common Council legislation file: Ordinance 21-23": "https://bloomington.in.gov/onboard/legislationFiles/5630",
        },
    },
    "chicago": {
        "hosts": ["www.chicago.gov"],
        "terms": ["https://www.chicago.gov/city/en/general/terms-of-use.html", "https://www.chicago.gov/city/en/terms.html"],
        "docs": {
            "City page: Additional Dwelling Units (ADU) Ordinance": "https://www.chicago.gov/city/en/depts/doh/provdrs/homeowners/svcs/adu-ordinance.html",
        },
    },
    "cincinnati": {
        "hosts": ["www.cincinnati-oh.gov"],
        "terms": ["https://www.cincinnati-oh.gov/cityofcincinnati/privacy-security/"],
        "docs": {
            "City page: Connected Communities": "https://www.cincinnati-oh.gov/planning/connected-communities/",
            "City page: Connected Communities (alternate path)": "https://www.cincinnati-oh.gov/connected-communities",
        },
    },
}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _text(b: bytes) -> str:
    if b[:5] == b"%PDF-":
        from pypdf import PdfReader
        return "\n".join(f"[page {i + 1}]\n" + (p.extract_text() or "") for i, p in enumerate(PdfReader(io.BytesIO(b)).pages))
    t = b.decode("utf-8", "replace")
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
    return re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", t))


def _city(c: dict, r: dict, name: str) -> None:
    for u in c["terms"]:
        try:
            t = fetch_bytes(u)
        except urllib.error.HTTPError as e:
            r["terms_attempts"].append({"url": u, "status": e.code})
            continue
        r["terms"] = {"url": u, "status": 200, "sha256": _sha(t), "bytes": len(t)}
        (TEXT / f"{name}__terms.txt").write_text(_text(t))
        break
    if not r.get("terms"):
        r["skipped"] = "no terms page answered a script: no document fetched"
        return
    for label, u in c["docs"].items():
        try:
            b = fetch_bytes(u)
        except source_access.AccessRefused as e:
            r["docs"][label] = {"url": u, "refused": str(e)}
            continue
        except urllib.error.HTTPError as e:
            r["docs"][label] = {"url": u, "status": e.code}
            continue
        r["docs"][label] = {"url": u, "status": 200, "sha256": _sha(b), "bytes": len(b)}
        (TEXT / f"{name}__{_sha(b)[:12]}.txt").write_text(_text(b))


def main(only: list[str] | None = None) -> int:
    rec = json.loads(OUT.read_text()) if OUT.exists() else {"decision": "D-274", "what": "official texts read for the donor exclusion list (legal facts only)", "cities": {}}
    rec["fetched_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    TEXT.mkdir(parents=True, exist_ok=True)
    with bandwidth.source(SOURCE):
        for name, c in SOURCES.items():
            if only and name not in only:
                continue
            r: dict = {"terms_attempts": [], "docs": {}}
            try:
                source_access.register_gated(c["hosts"], f"{name}: official municipal reform text for the D-274 donor exclusions (terms page read first; robots checked by the guard)")
                _city(c, r, name)
            except source_access.AccessRefused as e:  # the guard's refusal stands: recorded, never bypassed
                r["refused"] = str(e)
            except Exception as e:  # noqa: BLE001 (any other failure is recorded, not hidden)
                r["error"] = f"{type(e).__name__}: {e}"
            rec["cities"][name] = r
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({k: {kk: (vv if kk != "docs" else {l: d.get("status", d.get("refused", "?")) for l, d in vv.items()}) for kk, vv in v.items()} for k, v in rec["cities"].items()}, indent=1))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main(sys.argv[1:] or None))
