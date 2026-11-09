"""Parcel-truth counts rebuilt from same-publisher files (D-363 phase 2; Paul 2026-11-08, coordinator rulings).

What:   The guard (pipeline/source_access.py) refuses the ArcGIS Online services behind the Washington, Vermont,
        Wisconsin, Connecticut and New Jersey rows of validation/eligible_lots_truth.json. D-363 phase 1 found each
        publisher's own file on a host that passes the guard (docs/PARCEL-TERMS-2026-11.md). This module
          download  fetches those files through pipeline.http.download() only (the guard, bandwidth caps and the
                    release archive with SHA-256 apply to every byte; nothing else fetches them);
          count     reads each file's attribute table (pipeline/fgdb.py, attributes only, no geometry) and applies the
                    original query's parcel filter (the `where` clause recorded in the row's query_url, evaluated by
                    pipeline/where_clause.py) and the original county key, then counts single-family parcels, all
                    parcels and the lot-size bins per county; writes validation/parcel_truth_files/counts.json.
        Counts only: no parcel record, owner, address or geometry is written anywhere.
Why:    The counts are facts the publishers release under open or disclaimer-only terms; the services they were first
        read from can no longer be read under the guard's rules, so the rows either come from the publisher's own file
        or are dropped (D-334, D-363).
          apply     writes the rebuilt counts into validation/eligible_lots_truth.json and, under D-363, removes the
                    rows no copy could recover (dropped) and the rows whose host the guard has not yet read (held
                    out), recording both in the file's removed_d363 ledger (the D-334 and D-342 pattern).
Usage:  uv run python -m pipeline.parcel_truth_files download [STATE ...]
        uv run python -m pipeline.parcel_truth_files count [STATE ...]
        uv run python -m pipeline.parcel_truth_files apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
OUT = ROOT / "validation/parcel_truth_files/counts.json"

# One file per state: the publisher's own copy recorded in pipeline/access_extra.yaml (datasets rows, D-363).
FILES = {
    "WA": {"dataset": "WA-truth-geoportal-current-parcels-gdb", "file": "Current_Parcels.gdb.zip",
           "url": "https://www.arcgis.com/sharing/rest/content/items/0f4c2ca4b589499c8df7779a01bef002/data"},
    "VT": {"dataset": "VT-truth-vcgi-parcel-snapshot", "file": "SNAPSHOT_VTPARCELS_20260309.zip",
           "url": "https://archives.vcgi.vermont.gov/files/Historical%20Snapshots%20of%20Vermont%20Parcel%20GIS%20Data/SNAPSHOT_VTPARCELS_20260309.zip"},
    "WI": {"dataset": "WI-truth-sco-v12-statewide-file", "file": "V12.0.0_Wisconsin_Parcels_2026_10.3_Uncompressed.zip",
           "url": "https://web.s3.wisc.edu/parcels/v12_parcels/V12.0.0_Wisconsin_Parcels_2026_10.3_Uncompressed.zip"},
    "CT": {"dataset": "CT-truth-opm-2026-parcel-layer-file", "file": "2026_Parcel_Layer.zip",
           "url": "https://data.ct.gov/api/views/ibe8-9i3q/files/a6cf8a35-1407-4981-951c-05ca75c11e7c?download=true&filename=2026_Parcel_Layer.zip"},
    "NJ": {"dataset": "NJ-truth-njogis-statewide-download", "file": "parcels_MOD4_Statewide.gdb.zip",
           "url": "https://geoapps.nj.gov/njgin/parcel/parcels_MOD4_Statewide.gdb.zip"},
}


def path_of(state: str) -> Path:
    return RAW / f"parcel_truth_{state.lower()}" / FILES[state]["file"]


def download(states: list[str]) -> dict:
    from pipeline import bandwidth
    from pipeline.http import download as fetch
    done = {}
    for st in states:
        f = FILES[st]
        with bandwidth.source(f"parcel_truth_{st.lower()}"):
            r = fetch(f["url"], path_of(st), timeout_s=600, expect="zip")
        done[st] = r
        print(st, r["bytes"], r["sha256"], flush=True)
    return done


# Connecticut: the parcel file carries the parcel polygons and CAMA_Link; the use codes the original query grouped by
# (State_Use, State_Use_Description, Occupancy, Model) are in the same dataset's CAMA table (data.ct.gov ibe8-9i3q, the
# publisher's own record of the 2026 collection). Only these columns are read: no owner, address or sale field.
CT_CAMA = ("https://data.ct.gov/resource/ibe8-9i3q.json?$select=link,state_use,state_use_description,occupancy,model"
           "&$order=:id&$limit={limit}&$offset={offset}")
CT_PAGE = 50000


def ct_cama_pages() -> list[Path]:
    return sorted((RAW / "parcel_truth_ct/cama").glob("page_*.json"))


def download_ct_cama() -> int:
    from pipeline import bandwidth
    from pipeline.http import download as fetch
    n, page = 0, 0
    with bandwidth.source("parcel_truth_ct"):
        while True:
            dest = RAW / f"parcel_truth_ct/cama/page_{page:03d}.json"
            fetch(CT_CAMA.format(limit=CT_PAGE, offset=page * CT_PAGE), dest, timeout_s=600, expect="json")
            rows = json.loads(dest.read_text())
            n += len(rows)
            print("CT CAMA page", page, len(rows), flush=True)
            if len(rows) < CT_PAGE:
                return n
            page += 1


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    return h.hexdigest()


def members(st: str) -> list[str]:
    with zipfile.ZipFile(path_of(st)) as z:
        return z.namelist()


# D-363 (Paul, 2026-11-08; coordinator's phase 2 rulings): what happens to each refused or unclear host's rows.
DROP_HOSTS = {  # no same-publisher copy passes the guard (docs/PARCEL-TERMS-2026-11.md)
    "gisdata.in.gov": "IN: every IndianaMap item for the parcel layer points to gisdata.in.gov, whose robots.txt redirects to an HTML page (refused); no other same-publisher copy",
    "services2.arcgis.com/MlJ0G8iWUyC7jAmu": "OH: OGRIP publishes the layer only on services2.arcgis.com (robots HTTP 403) and as Hub exports, which are a cache of the refused service",
    "services1.arcgis.com/99lidPhWCzftIe9K": "UT: UGRC publishes the inventory only on services1.arcgis.com (robots HTTP 403), as a Hub export (a cache) and in the Open SGID database (not HTTP, outside the guard)",
    "services1.arcgis.com/hGdibHYSPO59RG1h": "MA: services1.arcgis.com answers robots with HTTP 403; MassGIS's own server (arcgisserver.digital.mass.gov) answered robots with HTTP 502 on every try, the last one through the guard before phase 2; www.mass.gov and the download bucket answer HTTP 403",
}
HOLD_HOSTS = {  # terms confirmed, the guard has not read the host's robots.txt yet
    "data.cityofnewyork.us": "NYC: NYC Open Data's terms are confirmed (no restrictions on use), but robots.txt was unreachable through the guard on every try (URLError), the last one before phase 2; held out until the guard reads it",
}
TERMS_CONFIRMED = {  # unclear in the recheck; terms confirmed on the original host (counts kept as read)
    "mdgeodata.md.gov": "MD iMAP item licence: free distribution with the metadata kept, derived data acknowledge the State of Maryland; opendata.maryland.gov: Public Domain (read 2026-11-08, D-363)",
    "maps2.dcgis.dc.gov": "CC BY 4.0 in the layer's own metadata and the DCGISopendata item (read 2026-11-08, D-363)",
}


def _host_key(url: str) -> str:
    from urllib.parse import urlparse
    p = urlparse(url)
    org = p.path.strip("/").split("/")[0] if p.hostname and p.hostname.endswith(".arcgis.com") else ""
    return f"{p.hostname}/{org}" if org else (p.hostname or "")


def apply() -> dict:
    truth_p = ROOT / "validation/eligible_lots_truth.json"
    d = json.loads(truth_p.read_text())
    counts = json.loads(OUT.read_text())["states"]
    keep, dropped, held, recovered = [], [], [], []
    for r in d["rows"]:
        hk = _host_key(r.get("query_url") or "")
        host = hk.split("/")[0]
        if hk in DROP_HOSTS or host in DROP_HOSTS:
            dropped.append({"geoid": r["geoid"], "state": r["state"], "county": r["county"], "why": DROP_HOSTS.get(hk) or DROP_HOSTS[host],
                            "before": {k: r[k] for k in ("sf_parcels", "total_parcels", "lot_bins_acres")}})
            continue
        if host in HOLD_HOSTS:
            held.append({"geoid": r["geoid"], "state": r["state"], "county": r["county"], "why": HOLD_HOSTS[host],
                         "before": {k: r[k] for k in ("sf_parcels", "total_parcels", "lot_bins_acres")}})
            continue
        if host in TERMS_CONFIRMED:
            r["terms_d363"] = TERMS_CONFIRMED[host]
        st = r["state"]
        if st in counts and r["geoid"] in counts[st]["counties"] and st in FILES:
            c, s_ = counts[st]["counties"][r["geoid"]], counts[st]
            recovered.append({"geoid": r["geoid"], "state": st, "before": {k: r[k] for k in ("sf_parcels", "total_parcels", "lot_bins_acres")},
                              "after": {k: c[k] for k in ("sf_parcels", "total_parcels", "lot_bins_acres")}})
            r.update({k: c[k] for k in ("sf_parcels", "total_parcels", "lot_bins_acres")})
            r["counted_from_file_d363"] = {
                "file": s_["url"], "sha256": s_["sha256"], "table": s_["table"], "where": s_["where"] or s_["rule"],
                "county_key": s_["county_key"], "area": s_["area_note"],
                "method": "pipeline/parcel_truth_count.py; the original service query (query_url) is kept as the definition"}
        keep.append(r)
    before = len(d["rows"])
    d["rows"] = keep
    by = lambda xs: {s: sum(1 for x in xs if x["state"] == s) for s in sorted({x["state"] for x in xs})}
    d["removed_d363"] = {
        "decision": "D-363 (Paul, 2026-11-08; phase 2 by the coordinator's rulings): rows whose host the source guard refuses are recounted from a same-publisher copy that passes the guard, or dropped; rows whose terms were unclear stay when their terms are confirmed and are held out while the guard cannot read the host",
        "rows_before": before, "rows_after": len(keep),
        "dropped": {"rows": len(dropped), "by_state": by(dropped), "rows_detail": dropped},
        "held_out": {"rows": len(held), "by_state": by(held), "rows_detail": held},
        "recovered_from_files": {"rows": len(recovered), "by_state": by(recovered), "counts": "validation/parcel_truth_files/counts.json"},
        "terms_confirmed_on_original_host": {s: n for s, n in by([r for r in keep if r.get("terms_d363")]).items()},
    }
    truth_p.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")
    print("rows", before, "->", len(keep), "dropped", by(dropped), "held", by(held), "recovered", by(recovered))
    return d["removed_d363"]


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["download", "count", "list", "apply"])
    ap.add_argument("states", nargs="*")
    a = ap.parse_args(argv)
    states = [s.upper() for s in a.states] or list(FILES)
    if a.step == "download":
        download([s for s in states if s in FILES])
        if "CT" in states:
            download_ct_cama()
    elif a.step == "list":
        for st in states:
            print(st, path_of(st).exists() and members(st)[:40])
    elif a.step == "apply":
        apply()
    else:
        from pipeline import parcel_truth_count
        parcel_truth_count.run(states)


if __name__ == "__main__":
    main(sys.argv[1:])
