"""Single-family parcel counts and lot-size bins per county from the publishers' files (D-363 phase 2).

What:   For each recovered state, reads the downloaded file's attribute table (pipeline/fgdb.py), applies the parcel
        filter of the original count query (the `where` clause in the truth row's query_url, pipeline/where_clause.py),
        groups by the original county key and counts:
          sf_parcels      rows the filter selects;
          total_parcels   every row of the county in the same table (Vermont: every PROPTYPE='PARCEL' row, as the
                          original query family; road, rail and water polygons are not parcels);
          lot_bins_acres  the selected rows by lot size, in the bins of validation/eligible_lots_truth.json
                          (lt_0115 < 0.115 acre <= b0115_025 < 0.25 <= b025_1 < 1 <= b1_10 < 10 <= ge_10; missing = no
                          usable area), from the field named in STATES (the row's acreage_field where the file has it).
        Connecticut's file holds polygons only; its use codes come from the same dataset's CAMA table (data.ct.gov
        ibe8-9i3q), joined on CAMA_Link = link, and the original rule (the row's sf_codes) is applied: see ct_single().
        Writes validation/parcel_truth_files/counts.json: per state the file, its SHA-256, the clause, the key, the
        area field, and per county the counts; nothing else (no parcel record, owner or address).
Usage:  uv run python -m pipeline.parcel_truth_files count [STATE ...]
"""

from __future__ import annotations

import collections
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from pipeline import fgdb
from pipeline.parcel_truth_files import FILES, OUT, RAW, ROOT, ct_cama_pages, path_of, sha256
from pipeline.where_clause import compile_where, fields_of

TRUTH = ROOT / "validation/eligible_lots_truth.json"
BINS = ("lt_0115", "b0115_025", "b025_1", "b1_10", "ge_10")
SQFT_PER_ACRE, M2_PER_ACRE = 43560.0, 4046.8564224


def bin_of(acres: float | None) -> str:
    if acres is None or not acres > 0:
        return "missing"
    for edge, name in ((0.115, "lt_0115"), (0.25, "b0115_025"), (1.0, "b025_1"), (10.0, "b1_10")):
        if acres < edge:
            return name
    return "ge_10"


def norm(name: str | None) -> str:
    s = (name or "").lower().replace(".", "").replace("county", "").replace("planning region", "")
    return re.sub(r"[^a-z]", "", s)


# Per state: table name in the file's geodatabase, county key, area field and its unit, and the file's projection as
# read from the file (documented in the counts record).
STATES = {
    "WA": {"table": "Parcels_2026", "key": "COUNTY_NM", "area": "Shape_Area", "unit": "sqft",
           "area_note": "Shape_Area of the file's polygons, NAD83(HARN) Washington State Plane South, US feet (EPSG:2927, as the service's Shape__Area) / 43,560"},
    "WI": {"table": "V1200_WisconsinParcels_2026", "key": "CONAME", "area": "Shape_Area", "unit": "m2",
           "area_note": "Shape_Area of the file's polygons, Wisconsin Transverse Mercator metres (EPSG:3071, an equal-scale projection) / 4,046.856; the service's Web Mercator area was latitude-corrected to the same quantity"},
    "NJ": {"table": "Cad_parcel_mod4", "key": "COUNTY", "area": "CALC_ACRE", "unit": "acre",
           "area_note": "CALC_ACRE, as the service"},
    "VT": {"table": "Cadastral_VTPARCELS_poly_standardized_parcels", "key": "TNAME", "area": "SHAPE_Area", "unit": "m2",
           "area_note": "SHAPE_Area of the file's polygons, NAD83 Vermont State Plane metres (EPSG:32145, as the service) / 4,046.856",
           "total_where": "PROPTYPE='PARCEL'"},
    "CT": {"table": "Parcels_2026", "key": "COG", "area": "Shape_Area", "unit": "sqft",
           "area_note": "Shape_Area of the file's polygons, NAD83(2011) Connecticut State Plane US feet (EPSG:6434, as the service's Shape__Area) / 43,560"},
}
TO_ACRES = {"sqft": lambda a: a / SQFT_PER_ACRE, "m2": lambda a: a / M2_PER_ACRE, "acre": lambda a: a}

# Connecticut planning regions by the file's COG name (the nine 2022 regions, Census GEOIDs 09110 to 09190).
CT_COG = {"Capitol Region": "09110", "CT Metropolitan": "09120", "Lower CT River Valley": "09130",
          "Naugatuck Valley": "09140", "Northeastern CT": "09150", "Northwest Hills": "09160",
          "South Central Regional": "09170", "Southeastern CT": "09180", "Western CT": "09190"}


def truth_rows(state: str) -> list[dict]:
    rows = json.loads(TRUTH.read_text())["rows"]
    return [r for r in rows if r["state"] == state and FILES[state]["dataset"] and r.get("query_url")]


def recorded_where(rows: list[dict]) -> str:
    """The one `where` clause all of a state's rows were counted with."""
    ws = {parse_qs(urlparse(r["query_url"]).query).get("where", [""])[0] for r in rows}
    if len(ws) != 1:
        raise SystemExit(f"{rows[0]['state']}: rows carry {len(ws)} different where clauses: {sorted(ws)}")
    return ws.pop()


def gdb_dir(state: str) -> Path:
    d = RAW / f"parcel_truth_{state.lower()}/extract"
    gdbs = sorted(d.rglob("*.gdb"))
    if len(gdbs) != 1:
        raise SystemExit(f"{state}: expected one .gdb under {d} (unzip the downloaded file there), found {len(gdbs)}")
    return gdbs[0]


def vt_county_of() -> dict[str, str]:
    """Vermont town name (TNAME as written in the file) -> county GEOID, from the Census 2020 county subdivision
    gazetteer (www2.census.gov, read through the guard). Names are matched without the legal suffix (town, city,
    gore, grant, location); an incorporated-village sub-area that is not a county subdivision of its own is matched
    through its parent town (TOWN), as the original roll-up did."""
    p = RAW / "parcel_truth_vt/census/2020_gaz_cousubs_50.txt"
    out = {}
    for line in p.read_text().splitlines()[1:]:
        f = line.split("\t")
        name = re.sub(r"\s+(town|city|gore|grant|location|unorganized territory)$", "", f[3].strip(), flags=re.I)
        out.setdefault(norm(name), f[1][:5])
        out.setdefault(norm(f[3]), f[1][:5])
    return out


def county_geoid(state: str, rows: list[dict]):
    by = {norm(r["county"]): r["geoid"] for r in rows}
    if state == "CT":
        return lambda key, row: CT_COG.get(key)
    if state == "VT":
        towns = vt_county_of()

        def vt_names(k: str) -> list[str]:
            k = re.sub(r"^saint\b", "St", k.strip(), flags=re.I)  # the file writes Saint, the Census St.
            return [k, k.replace(" Gore", "'s gore"), re.sub(r"\s+(town|city)$", "", k, flags=re.I)]

        def vt(key, row):
            # Essex Junction became a city in 2022, after the 2020 subdivisions: it is matched through its parent town
            # (TOWN), like the incorporated-village sub-areas.
            for k in [*vt_names(key or ""), *vt_names(row.get("TOWN") or ""), re.sub(r"\s+junction$", "", key or "", flags=re.I)]:
                if k and norm(k) in towns:
                    return towns[norm(k)]
            return None
        return vt
    fips = {"WA": "53", "WI": "55", "NJ": "34"}[state]

    def name_or_code(key, row):
        """The county name, or (Washington's file) the county's three-digit FIPS code written without leading zeros."""
        k = str(key or "").strip()
        if k.isdigit():
            g = fips + k.zfill(3)
            return g if g in by.values() else None
        return by.get(norm(k))
    return name_or_code


# Connecticut's recorded rule (truth row sf_codes, notes): single-family by description, excluding vacant, condo,
# PUD and exempt; in a town with no such description, generic residential descriptions (or none) with occupancy 1
# and a parcel type that is not a condo.
CT_SF = re.compile(r"SINGLE\s*FAM|ONE\s*FAMILY|1[\s-]*FAMILY|\bSFR\b|RES\s*DWELLING", re.I)
CT_NOT = re.compile(r"VACANT|CONDO|PUD|EXEMPT", re.I)
CT_GENERIC = re.compile(r"^\s*RESIDENT", re.I)


def ct_explicit(desc: str | None) -> bool:
    return bool(desc) and bool(CT_SF.search(desc)) and not CT_NOT.search(desc)


def ct_generic(desc: str | None, occupancy, parcel_type: str | None) -> bool:
    try:
        occ = float(occupancy) if occupancy not in (None, "") else None
    except ValueError:
        occ = None
    return (desc is None or bool(CT_GENERIC.match(desc))) and occ == 1 and "CONDO" not in (parcel_type or "").upper()


def ct_cama() -> dict[str, dict]:
    out = {}
    for p in ct_cama_pages():
        for r in json.loads(p.read_text()):
            if r.get("link"):
                out.setdefault(r["link"], r)
    return out


def count_state(state: str) -> dict:
    spec = STATES[state]
    rows = truth_rows(state)
    where = recorded_where(rows) if state != "CT" else None
    pred = compile_where(where) if where else None
    gdb = gdb_dir(state)
    table = fgdb.Table(fgdb.catalog(gdb)[spec["table"]])
    want = {spec["key"], spec["area"]} | ({"TOWN", "PROPTYPE"} if state == "VT" else set())
    in_total = compile_where(spec["total_where"]) if spec.get("total_where") else (lambda r: True)
    if state == "CT":
        want |= {"CAMA_Link", "Parcel_Type", "Town_Name"}
    else:
        names = {n.lower(): n for n in table.names()}
        want |= {names[f] for f in fields_of(where)}
    geo = county_geoid(state, rows)
    to_acres = TO_ACRES[spec["unit"]]
    sf = collections.Counter()
    total = collections.Counter()
    bins = collections.defaultdict(collections.Counter)
    unmatched = collections.Counter()
    selected_rows = []
    if state == "CT":
        cama = ct_cama()
        town_has_explicit = collections.defaultdict(bool)
        parcels = []
        for r in table.rows(sorted(want)):
            c = cama.get(r["CAMA_Link"] or "") or {}
            r["Town_Name"] = (r["Town_Name"] or "").strip()  # one town is written with and without a trailing space
            parcels.append((r, c))
            if ct_explicit(c.get("state_use_description")):
                town_has_explicit[r["Town_Name"]] = True
        it = ((r, ct_explicit(c.get("state_use_description")) if town_has_explicit[r["Town_Name"]]
               else ct_generic(c.get("state_use_description"), c.get("occupancy"), r["Parcel_Type"])) for r, c in parcels)
    else:
        it = ((r, pred(r)) for r in table.rows(sorted(want)))
    for r, hit in it:
        g = geo(r[spec["key"]], r)
        if g is None:
            unmatched[r[spec["key"]]] += 1
            continue
        if in_total(r):
            total[g] += 1
        if hit:
            sf[g] += 1
            a = r[spec["area"]]
            bins[g][bin_of(to_acres(a) if isinstance(a, (int, float)) else None)] += 1
    by_geoid = {r["geoid"]: r for r in rows}
    counties = {}
    for g, r in sorted(by_geoid.items()):
        b = bins.get(g, collections.Counter())
        counties[g] = {"county": r["county"], "sf_parcels": sf.get(g, 0), "total_parcels": total.get(g, 0),
                       "lot_bins_acres": {k: b.get(k, 0) for k in (*BINS, "missing")},
                       "before": {"sf_parcels": r["sf_parcels"], "total_parcels": r["total_parcels"]}}
    srs = re.findall(r'PROJCS\["([^"]+)"', table.srs() or "")
    return {"file": FILES[state]["file"], "url": FILES[state]["url"], "sha256": sha256(path_of(state)),
            "table": spec["table"], "projection": srs[0] if srs else None, "county_key": spec["key"], "where": where,
            "rule": None if where else "Connecticut sf_codes rule, pipeline/parcel_truth_count.py ct_explicit/ct_generic",
            "area_field": spec["area"], "area_note": spec["area_note"], "total_where": spec.get("total_where"),
            "rows_read": sum(total.values()) + sum(unmatched.values()),
            "rows_with_no_county": dict(unmatched.most_common(20)), "counties": counties}


def run(states: list[str]) -> None:
    out = json.loads(OUT.read_text()) if OUT.exists() else {
        "what": "D-363 phase 2: parcel-truth counts rebuilt from the publishers' files (pipeline/parcel_truth_count.py)",
        "states": {}}
    for st in states:
        res = count_state(st)
        out["states"][st] = res
        n_sf = sum(c["sf_parcels"] for c in res["counties"].values())
        n_sf0 = sum(c["before"]["sf_parcels"] or 0 for c in res["counties"].values())
        print(st, "sf", n_sf, "before", n_sf0, "unmatched", sum(res["rows_with_no_county"].values()), flush=True)
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
