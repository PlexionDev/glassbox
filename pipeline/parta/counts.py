"""Part A parcel count queries for development counties (E-185; registration §1 clarification 2; D-317).

What:   Server-side returnCountOnly queries on the Part C parcel layers of the development counties only (Bedford
        42009, Forest 42053, Montgomery 42091; amendment 2): the D-042 residential clause alone and with the lot-size
        field at the room rule's low, central and high settings (registration §5a: 0.069, 0.115, 0.161 acre).
        No parcel record, geometry or owner field is requested; every answer is one number. Each county passes the
        refusing reader (pipeline/parta/reader.py) before any request, so a test county is never queried.
Why:    Step 3: the full-fit to room ratio rho_fit and the room-rule sensitivity are measured in development counties;
        step 6: the residential clause defines the detached universe in parcel counties.
Output: validation/parta/measured/<geoid>.json through the reader (counts, URL, UTC time, SHA-256 of each answer).
Usage:  uv run --frozen python -m pipeline.parta.counts
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import urllib.parse
from pathlib import Path

from pipeline import bandwidth, source_access
from pipeline.http import fetch_bytes
from pipeline.parta import reader

ROOT = Path(__file__).resolve().parents[2]
AUDIT = ROOT / "validation/accuracy/partC_coverage_audit.json"
BASIS = "E-185 Part A count queries on Part C usable parcel layers (pipeline/access_extra.yaml datasets rows, D-301; counts only, D-297 clarification 2)"
ROOM = {"low": 0.069, "central": 0.115, "high": 0.161}


def layer(geoid: str) -> dict:
    r = next(x for x in json.loads(AUDIT.read_text())["counties"] if x["geoid"] == geoid)
    c = r["candidates"][r["chosen"]]
    return {"url": c["service_url"], "where": c["residential_clause"]["where"], "definition": c["residential_clause"]["definition"],
            "lot_field": c["fields"]["lot_size"]["field"], "lot_units": c["fields"]["lot_size"]["units"], "terms_class": c["terms_class"], "vintage": c["vintage"]}


def count(url: str, where: str) -> dict:
    q = urllib.parse.urlencode({"where": where, "returnCountOnly": "true", "f": "json"})
    u = f"{url.rstrip('/')}/query?{q}"
    source_access.register_gated([urllib.parse.urlparse(u).hostname or ""], BASIS)
    with bandwidth.source("parta_counts"):
        b = fetch_bytes(u, timeout=120)
    d = json.loads(b)
    if "count" not in d:
        raise RuntimeError(f"no count in answer: {str(d)[:200]}")
    return {"count": int(d["count"]), "url": u, "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "sha256": hashlib.sha256(b).hexdigest()}


def measure(geoid: str) -> dict:
    reader.may_measure(geoid)  # refuses test counties before any request
    ly = layer(geoid)
    if ly["lot_units"] != "acres":
        raise RuntimeError(f"{geoid}: lot size in {ly['lot_units']}, not acres")
    res = {"residential": count(ly["url"], ly["where"])}
    for k, a in ROOM.items():
        res[f"lot_ge_{k}"] = count(ly["url"], f"({ly['where']}) AND {ly['lot_field']} >= {a}")
    res["lot_known"] = count(ly["url"], f"({ly['where']}) AND {ly['lot_field']} > 0")
    return {"geoid": geoid, "layer": ly, "room_acres": ROOM, "counts": res,
            "not_measurable": "frontage, assessor footprint (living area, stories): the layer has neither field, so width and open area are not measured"}


def main() -> None:
    for g in reader.split()["development"]:
        p = reader.write_measured(g, measure(g))
        print(p.relative_to(ROOT), {k: v["count"] for k, v in json.loads(p.read_text())["counts"].items()}, flush=True)


if __name__ == "__main__":
    main()
