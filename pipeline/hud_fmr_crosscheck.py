"""HUD Fair Market Rents at each county's internal point, for the W6 rent cross-check (E-081, D-117).

What:   For every county of the given states (default: the demo states, Pennsylvania and New Hampshire), the HUD Fair
        Market Rent area that contains the county's Census internal point, and that area's two-bedroom FMR. Writes
        validation/w6/hud_fmr_county.json (one small row per county; federal data, public domain).
Why:    The W6 rent-and-price module (model/src/rentPrice.ts) takes ACS median gross rent as its rent base. HUD's
        FMRs are an independent public benchmark for the same rents; the run reports the ratio as a cross-check only.
        The FMR never enters any estimate.
Method: County internal points from the Census 2024 Gazetteer (the committed sample file
        data/sample/census_gazetteer_counties/2024_Gaz_counties_national.zip). One point-in-polygon query per county
        against HUD's keyless public ArcGIS feature service "Fair Market Rents" (owner HUD.Official.Content; item
        12d2516901f947b5bb4da4e780e35f07). The layer has no year field; its data were last edited 2025-09-30, so it
        is read as the FY2026 FMRs (published for fiscal year 2026). New England FMR areas follow towns, not counties,
        so a New Hampshire county can span several FMR areas; only the area at the internal point is recorded.
        FMRs are the 40th percentile of gross rents paid by recent movers into standard-quality units (HUD); ACS
        median gross rent covers all renters and all unit sizes, so the two differ by design.
Usage:  uv run python -m pipeline.hud_fmr_crosscheck [--states 42,33]
        Needs the network (not run by `make test`).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from pipeline.http import user_agent

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/w6/hud_fmr_county.json"
GAZ = ROOT / "data/sample/census_gazetteer_counties/2024_Gaz_counties_national.zip"
ITEM = "https://www.arcgis.com/sharing/rest/content/items/12d2516901f947b5bb4da4e780e35f07"
LAYER = "https://services.arcgis.com/VTyQ9soqVukalItT/arcgis/rest/services/Fair_Market_Rents/FeatureServer/0"


def county_points(states: set[str]) -> list[dict]:
    with zipfile.ZipFile(GAZ) as z:
        text = z.read(z.namelist()[0]).decode("utf-8")
    rows = csv.DictReader(io.StringIO(text), delimiter="\t")
    out = []
    for r in rows:
        r = {k.strip(): (v or "").strip() for k, v in r.items()}
        if r["GEOID"][:2] in states:
            out.append({"geoid": r["GEOID"], "name": r["NAME"], "lat": float(r["INTPTLAT"]), "lon": float(r["INTPTLONG"])})
    return out


def fiscal_year(edited_ms: int | None) -> str:
    """FMRs for fiscal year Y+1 are published by HUD in August-September of year Y; the layer has no year field."""
    if not edited_ms:
        raise SystemExit("layer has no data edit date: fiscal year unknown")
    d = dt.datetime.fromtimestamp(edited_ms / 1000, dt.timezone.utc).date()
    fy = d.year + 1 if d.month >= 8 else d.year
    return f"FY{fy} (inferred: the layer has no year field; data last edited {d.isoformat()})"


def get_json(url: str) -> tuple[dict, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent()})
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read()
    time.sleep(1.0)  # polite: at least 1 s between requests to the same host
    return json.loads(body), body


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--states", default="42,33")
    states = set(ap.parse_args().states.split(","))
    meta, _ = get_json(f"{LAYER}?f=json")
    digest = hashlib.sha256()
    counties = {}
    for c in county_points(states):
        q = urllib.parse.urlencode({
            "geometry": f"{c['lon']},{c['lat']}", "geometryType": "esriGeometryPoint", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects", "outFields": "FMR_CODE,FMR_AREANAME,FMR_2BDR",
            "returnGeometry": "false", "f": "json"})
        for attempt in range(4):  # the service sometimes answers with an error or no features under load: retry
            data, body = get_json(f"{LAYER}/query?{q}")
            feats = data.get("features", [])
            if len(feats) == 1 and "error" not in data:
                break
            if attempt < 3:
                time.sleep(5 * (attempt + 1))
        digest.update(body)
        if len(feats) != 1:
            counties[c["geoid"]] = {"name": c["name"], "fmr_area_code": None, "fmr_area_name": None, "fmr_2br_usd": None,
                                    "note": f"{len(feats)} FMR areas at the internal point"}
            continue
        a = feats[0]["attributes"]
        counties[c["geoid"]] = {"name": c["name"], "fmr_area_code": a["FMR_CODE"], "fmr_area_name": a["FMR_AREANAME"],
                                "fmr_2br_usd": a["FMR_2BDR"]}
    edited = meta.get("editingInfo", {}).get("dataLastEditDate")
    out = {
        "source": "HUD Fair Market Rents (HUD PD&R; public ArcGIS feature service published by HUD.Official.Content)",
        "item_url": ITEM, "layer_url": LAYER,
        "license": "U.S. federal government work (public domain); HUD's item carries a no-warranty disclaimer only",
        "accessed": dt.date.today().isoformat(),
        "data_last_edited": dt.datetime.fromtimestamp(edited / 1000, dt.timezone.utc).date().isoformat() if edited else None,
        "fiscal_year": fiscal_year(edited),
        "method": "FMR area containing each county's Census 2024 Gazetteer internal point; two-bedroom FMR. New England "
                  "FMR areas follow towns, so a New Hampshire county can span several areas; only the one at the point is recorded.",
        "use": "Cross-check of the ACS median gross rent base in the W6 rent-and-price block only (E-081, D-117); never enters an estimate.",
        "responses_sha256": digest.hexdigest(),
        "counties": dict(sorted(counties.items())),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(counties)} counties -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
