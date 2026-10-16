"""State legislative districts — boundaries, block assignment and population-weighted crosswalks.

What:   For every state and DC, both chambers (SLDU upper, SLDL lower; Nebraska and DC have SLDU only):
        1. district boundaries from Census TIGER/Line (latest vintage, 2026) as WKB polygons;
        2. every 2020 census block assigned to one district per chamber, from the Census Redistricting Data
           Office's block equivalency files (BEF); a block missing from the BEF is assigned by its internal
           point in the TIGER polygon;
        3. crosswalks from each district to counties, places and tracts, weighted by 2020 block population
           (PL 94-171), with the share of the district's people in the target and the share of the target's
           people in the district.
Why:    The legislative layer (CLAUDE.md §8, Phase 4) reports results by district, so county and tract
        results must be split across districts by where people live, and district totals must add up to
        the state.
Input:  pipeline/sources.yaml entries census_tiger_sld, census_sld_bef, census_pl_blocks (districts_only);
        districts/seats.yaml (seats per district, with official sources).
Output: data/processed/districts/ (git-ignored; Parquet, snappy):
          sld_districts.parquet        one row per state, chamber and district code (ZZZ rows marked)
          sld_block_assignment.parquet one row per 2020 block: population, county, tract, place, SLDU, SLDL
          sld_crosswalk.parquet        district x target (county | place | tract) with both shares
          manifest.json                source URLs, vintages, SHA-256 of every raw file and output
        and districts/manifest.json (committed copy of the manifest; no data).
Memory: One state at a time: each state's tables are written to a part file and freed before the next state, the
        PL files are read line by line, the national BEF is unzipped once and read per state with a filtered scan,
        and the parts (in state order, which is the sort order) are streamed into the combined tables.
Method: Shares are sums of 2020 block populations. When a denominator has no residents (a water-only
        tract, a ZZZ area), that side's share is the share of blocks instead and weight_method says so.
Usage:  uv run python -m districts.build [--states PA NH ...] [--fetch-only] [--data-dir DIR]
        (`make districts`; the all-states check is `make districts-check`, districts/check.py).
Source: U.S. Census Bureau (public domain, 17 U.S.C. 105). No API key; bulk files only.
"""

from __future__ import annotations

import argparse
import functools
import gc
import io
import json
import shutil
import struct
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import polars as pl
import yaml

from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "pipeline/sources.yaml"
SEATS = ROOT / "districts/seats.yaml"
COMMITTED_MANIFEST = ROOT / "districts/manifest.json"
CHAMBERS = ("sldu", "sldl")
UNASSIGNED = "ZZZ"  # TIGER/BEF code for water or land not in any district

# FIPS -> (USPS, PL 94-171 folder name). 50 states and DC; Puerto Rico is not covered.
STATES: dict[str, tuple[str, str]] = {
    "01": ("AL", "Alabama"), "02": ("AK", "Alaska"), "04": ("AZ", "Arizona"), "05": ("AR", "Arkansas"),
    "06": ("CA", "California"), "08": ("CO", "Colorado"), "09": ("CT", "Connecticut"), "10": ("DE", "Delaware"),
    "11": ("DC", "District_of_Columbia"), "12": ("FL", "Florida"), "13": ("GA", "Georgia"), "15": ("HI", "Hawaii"),
    "16": ("ID", "Idaho"), "17": ("IL", "Illinois"), "18": ("IN", "Indiana"), "19": ("IA", "Iowa"),
    "20": ("KS", "Kansas"), "21": ("KY", "Kentucky"), "22": ("LA", "Louisiana"), "23": ("ME", "Maine"),
    "24": ("MD", "Maryland"), "25": ("MA", "Massachusetts"), "26": ("MI", "Michigan"), "27": ("MN", "Minnesota"),
    "28": ("MS", "Mississippi"), "29": ("MO", "Missouri"), "30": ("MT", "Montana"), "31": ("NE", "Nebraska"),
    "32": ("NV", "Nevada"), "33": ("NH", "New_Hampshire"), "34": ("NJ", "New_Jersey"), "35": ("NM", "New_Mexico"),
    "36": ("NY", "New_York"), "37": ("NC", "North_Carolina"), "38": ("ND", "North_Dakota"), "39": ("OH", "Ohio"),
    "40": ("OK", "Oklahoma"), "41": ("OR", "Oregon"), "42": ("PA", "Pennsylvania"), "44": ("RI", "Rhode_Island"),
    "45": ("SC", "South_Carolina"), "46": ("SD", "South_Dakota"), "47": ("TN", "Tennessee"), "48": ("TX", "Texas"),
    "49": ("UT", "Utah"), "50": ("VT", "Vermont"), "51": ("VA", "Virginia"), "53": ("WA", "Washington"),
    "54": ("WV", "West_Virginia"), "55": ("WI", "Wisconsin"), "56": ("WY", "Wyoming"),
}
NO_LOWER_CHAMBER = {"31", "11"}  # Nebraska is unicameral; DC's Council wards are coded as SLDU

# PL 94-171 2020 geographic header (pipe-delimited, 97 fields): positions used here.
GEO_FIELDS = 97
G_SUMLEV, G_LOGRECNO, G_GEOCODE, G_STATE, G_COUNTY, G_PLACE, G_TRACT, G_BLOCK = 2, 7, 9, 12, 14, 29, 32, 34
G_POP100, G_LAT, G_LON = 90, 92, 93
SEG1_FIELDS = 149  # 5 identifiers + P1 (71 cells) + P2 (73 cells); P1_001N (total population) is cell 0


# --------------------------------------------------------------------------- sources and fetching


def load_sources() -> dict[str, dict]:
    return {s["id"]: s for s in yaml.safe_load(SOURCES.read_text())["sources"] if s.get("districts_only")}


def load_seats() -> dict:
    return yaml.safe_load(SEATS.read_text())


def planned_files(sources: dict[str, dict], fips: list[str]) -> list[tuple[str, str, str]]:
    """(source id, url, file name) for every raw file the build needs."""
    tiger = sources["census_tiger_sld"]
    v = tiger["fetch"]["vintage"]
    out = []
    for st in fips:
        for ch in CHAMBERS:
            if ch == "sldl" and st in NO_LOWER_CHAMBER:
                continue
            name = f"tl_{v}_{st}_{ch}.zip"
            out.append(("census_tiger_sld", f"{tiger['url']}{ch.upper()}/{name}", name))
    bef = sources["census_sld_bef"]
    out += [("census_sld_bef", f"{bef['url']}{n}", n) for n in ("sldu26.zip", "sldl26.zip")]
    pl_src = sources["census_pl_blocks"]
    for st in fips:
        usps, folder = STATES[st]
        name = f"{usps.lower()}2020.pl.zip"
        out.append(("census_pl_blocks", f"{pl_src['url']}{folder}/{name}", name))
    return out


def fetch(raw_root: Path, sources: dict[str, dict], fips: list[str], refresh: bool = False) -> list[dict]:
    """Download every planned file into raw_root/<source id>/ (kept between runs unless refresh)."""
    records = []
    for sid, url, name in planned_files(sources, fips):
        dest = raw_root / sid / name
        if dest.exists() and not refresh and zipfile.is_zipfile(dest):
            rec = {"url": url, "bytes": dest.stat().st_size, "sha256": sha256_of(dest), "cached": True}
        else:
            fetch_cfg = sources[sid].get("fetch", {})
            # Download beside the cached file and replace it only once the new file is a valid zip, so a rejected
            # or broken download (including with --refresh) never overwrites a good copy.
            tmp = dest.with_name(dest.name + ".download")
            for attempt in range(5):
                print(f"  fetching {url}", flush=True)
                # www2.census.gov's firewall sometimes answers 200 with an HTML "Request Rejected" page, and for a
                # few files does so every time for the bare URL; a query string (ignored by the file server) gets
                # the same bytes. The manifest records the canonical URL and the SHA-256 of what was received.
                get = url if attempt == 0 else f"{url}?attempt={attempt}"
                rec = download(get, tmp, timeout_s=int(fetch_cfg.get("timeout_s", 300))) | {"url": url}
                if zipfile.is_zipfile(tmp):
                    tmp.replace(dest)
                    break
                time.sleep(5 * (attempt + 1))
            else:
                tmp.unlink(missing_ok=True)
                raise RuntimeError(f"{url}: not a zip file after 5 attempts (server rejected the request)")
        records.append({"source": sid, "file": name} | rec)
    return records


# --------------------------------------------------------------------------- PL 94-171 blocks


def read_pl_blocks(zip_path: Path, st: str) -> tuple[pl.DataFrame, int]:
    """2020 blocks for one state: block, county, tract, place, internal point, population; plus the state total.

    Streams the geographic header and segment 1 line by line, keeping only the block columns used here.
    """
    usps = STATES[st][0].lower()
    cols: dict[str, list] = {k: [] for k in ("logrecno", "block", "county3", "tract6", "place5", "lat", "lon", "pop100")}
    state_total = None
    with zipfile.ZipFile(zip_path) as z:
        with io.TextIOWrapper(z.open(f"{usps}geo2020.pl"), encoding="latin-1", newline="") as f:
            for line in f:
                p = line.rstrip("\r\n").split("|")
                if len(p) != GEO_FIELDS:
                    raise ValueError(f"{zip_path.name}: geographic header has {len(p)} fields, expected {GEO_FIELDS}")
                if p[G_SUMLEV] == "040":
                    state_total = int(p[G_POP100])
                elif p[G_SUMLEV] == "750":
                    for k, i in (("logrecno", G_LOGRECNO), ("block", G_GEOCODE), ("county3", G_COUNTY),
                                 ("tract6", G_TRACT), ("place5", G_PLACE)):
                        cols[k].append(p[i])
                    cols["lat"].append(float(p[G_LAT]))
                    cols["lon"].append(float(p[G_LON]))
                    cols["pop100"].append(int(p[G_POP100]))
        if state_total is None or not cols["block"]:
            raise ValueError(f"{zip_path.name}: no state or block records")
        geo = pl.DataFrame(cols, schema={
            "logrecno": pl.Utf8, "block": pl.Utf8, "county3": pl.Utf8, "tract6": pl.Utf8, "place5": pl.Utf8,
            "lat": pl.Float64, "lon": pl.Float64, "pop100": pl.Int64})
        del cols
        logrec, pop = [], []
        with io.TextIOWrapper(z.open(f"{usps}000012020.pl"), encoding="latin-1", newline="") as f:
            for line in f:
                p = line.split("|", 6)
                logrec.append(p[4])
                pop.append(int(p[5]))
    seg_df = pl.DataFrame({"logrecno": logrec, "pop": pop}, schema={"logrecno": pl.Utf8, "pop": pl.Int64})
    del logrec, pop
    df = geo.join(seg_df, on="logrecno", how="left")
    del geo, seg_df
    if df["pop"].null_count():
        raise ValueError(f"{zip_path.name}: {df['pop'].null_count()} blocks missing from segment 1")
    if (df["pop"] != df["pop100"]).any():
        raise ValueError(f"{zip_path.name}: P1_001N differs from the header's POP100 for some blocks")
    if df["block"].is_duplicated().any():
        raise ValueError(f"{zip_path.name}: duplicate block GEOIDs")
    df = df.with_columns(
        state_fips=pl.lit(st),
        county=pl.lit(st) + pl.col("county3"),
        tract=pl.lit(st) + pl.col("county3") + pl.col("tract6"),
        place=pl.lit(st) + pl.col("place5"),
    ).select("block", "state_fips", "county", "tract", "place", "lat", "lon", "pop")
    return df, state_total


# --------------------------------------------------------------------------- block equivalency files


def _bef_select(chamber: str) -> list[pl.Expr]:
    return [pl.col("GEOID").alias("block"), pl.col("STATEFP").alias("state_fips"),
            pl.col(f"{chamber.upper()}ST").alias("district")]


@functools.lru_cache(maxsize=8)
def _zip_key(zip_path: Path, mtime_ns: int, size: int) -> str:
    """Checksum prefix of a zip, hashed once per process per file version (mtime and size are part of the key)."""
    return sha256_of(zip_path)[:16]


def extract_bef(zip_path: Path) -> Path:
    """Unzip the national BEF text file next to the zip (once), so each state can be read with a filtered scan."""
    with zipfile.ZipFile(zip_path) as z:
        info = next(i for i in z.infolist() if i.filename.startswith("National"))
        # Keyed to the zip's checksum: a refreshed download (even one of the same size) never reuses a stale copy.
        key = _zip_key(zip_path, zip_path.stat().st_mtime_ns, zip_path.stat().st_size)
        dest = zip_path.parent / f"{zip_path.stem}_{key}_{info.filename}"
        # Earlier copies: other checksums, and the unkeyed name used before the key was added.
        for old in [*zip_path.parent.glob(f"{zip_path.stem}_*_{info.filename}"), zip_path.parent / f"{zip_path.stem}_{info.filename}"]:
            if old != dest:
                old.unlink(missing_ok=True)
        if not dest.exists() or dest.stat().st_size != info.file_size:
            tmp = dest.with_suffix(".part")
            with z.open(info) as src, tmp.open("wb") as out:
                while chunk := src.read(1 << 20):
                    out.write(chunk)
            tmp.replace(dest)
    return dest


def read_bef(zip_path: Path, chamber: str, st: str) -> pl.DataFrame:
    """BEF rows for one state and chamber: block -> district code. A per-state copy in the zip must match."""
    national = extract_bef(zip_path)
    df = (pl.scan_csv(national, infer_schema=False).filter(pl.col("STATEFP") == st)
          .select(_bef_select(chamber)).collect(engine="streaming"))
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            if n.startswith(f"{st}_") and n.endswith(".txt"):
                part = pl.read_csv(z.read(n), infer_schema=False).select(_bef_select(chamber))
                if not part.sort("block").equals(df.sort("block")):
                    raise ValueError(f"{zip_path.name}: {n} differs from the national file; check which is current")
    if df["block"].is_duplicated().any():
        raise ValueError(f"{zip_path.name}: a block is listed more than once")
    if not df["block"].str.starts_with(st).all():
        raise ValueError(f"{zip_path.name}: block GEOIDs that do not start with state code {st}")
    return df


# --------------------------------------------------------------------------- TIGER polygons


def _signed_area(ring: list[tuple[float, float]]) -> float:
    return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1])) / 2


def point_in_ring(x: float, y: float, ring: list[tuple[float, float]]) -> bool:
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def point_in_rings(x: float, y: float, rings: list[list[tuple[float, float]]]) -> bool:
    """Even-odd rule over all rings (holes included)."""
    return sum(point_in_ring(x, y, r) for r in rings) % 2 == 1


def polygons_from_rings(rings: list[list[tuple[float, float]]]) -> list[list[list[tuple[float, float]]]]:
    """Shapefile convention: outer rings clockwise (negative signed area), holes counter-clockwise."""
    outers = [r for r in rings if _signed_area(r) < 0]
    holes = [r for r in rings if _signed_area(r) >= 0]
    if not outers:  # tolerate files with reversed orientation
        outers, holes = holes, []
    polys = [[o] for o in outers]
    for h in holes:
        x, y = h[0]
        owners = [i for i, o in enumerate(outers) if point_in_ring(x, y, o)]
        if owners:
            polys[min(owners, key=lambda i: abs(_signed_area(outers[i])))].append(h)
        else:
            polys.append([h])
    return polys


def to_wkb(polys: list[list[list[tuple[float, float]]]]) -> bytes:
    """WKB MultiPolygon (little-endian), lon/lat."""
    out = [struct.pack("<BII", 1, 6, len(polys))]
    for poly in polys:
        out.append(struct.pack("<BII", 1, 3, len(poly)))
        for ring in poly:
            pts = ring if ring[0] == ring[-1] else ring + ring[:1]
            out.append(struct.pack("<I", len(pts)))
            out.append(struct.pack(f"<{2 * len(pts)}d", *(c for pt in pts for c in pt)))
    return b"".join(out)


def read_tiger(zip_path: Path, chamber: str) -> list[dict]:
    """One record per district polygon: attributes, rings (for point tests) and WKB."""
    import shapefile  # pyshp (MIT)

    stem = zip_path.name[:-4]
    with zipfile.ZipFile(zip_path) as z:
        r = shapefile.Reader(shp=io.BytesIO(z.read(stem + ".shp")), dbf=io.BytesIO(z.read(stem + ".dbf")))
        fields = [f[0] for f in r.fields[1:]]
        code_field = f"{chamber.upper()}ST"
        out = []
        for sr in r.iterShapeRecords():
            rec = dict(zip(fields, sr.record))
            pts, idx = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
            rings = [[(float(x), float(y)) for x, y in pts[idx[i]:idx[i + 1]]] for i in range(len(idx) - 1)]
            rings = [rg for rg in rings if len(rg) >= 4]
            out.append({
                "state_fips": rec["STATEFP"], "district": rec[code_field], "name": rec["NAMELSAD"],
                "lsy": rec["LSY"], "mtfcc": rec["MTFCC"], "aland_m2": int(rec["ALAND"]), "awater_m2": int(rec["AWATER"]),
                "intpt_lat": float(rec["INTPTLAT"]), "intpt_lon": float(rec["INTPTLON"]),
                "bbox": tuple(sr.shape.bbox), "rings": rings,
                "geometry_wkb": to_wkb(polygons_from_rings(rings)) if rings else b"",
            })
    return out


def assign_by_point(blocks: pl.DataFrame, polys: list[dict]) -> tuple[pl.DataFrame, int]:
    """District for each block from its internal point (blocks the BEF does not list).

    Returns the assignments and the number of blocks whose point fell inside more than one polygon (overlapping
    or touching boundaries); those take the lowest code and are counted in the manifest. A point inside no
    polygon is ZZZ.
    """
    rows, multiple = [], 0
    for b, lat, lon in blocks.select("block", "lat", "lon").iter_rows():
        hits = [p["district"] for p in polys
                if p["bbox"][0] <= lon <= p["bbox"][2] and p["bbox"][1] <= lat <= p["bbox"][3]
                and point_in_rings(lon, lat, p["rings"])]
        multiple += len(set(hits)) > 1
        rows.append((b, sorted(hits)[0] if hits else UNASSIGNED))
    return pl.DataFrame(rows, orient="row", schema={"block": pl.Utf8, "district": pl.Utf8}), multiple


# --------------------------------------------------------------------------- crosswalks


def crosswalk(assign: pl.DataFrame, chamber: str, target: str) -> pl.DataFrame:
    """District x target rows with population and block-count shares in both directions."""
    d = f"{chamber}_district"
    inter = assign.group_by("state_fips", d, target).agg(pop=pl.col("pop").sum(), blocks=pl.len())
    dist_tot = inter.group_by("state_fips", d).agg(d_pop=pl.col("pop").sum(), d_blocks=pl.col("blocks").sum())
    tgt_tot = inter.group_by(target).agg(t_pop=pl.col("pop").sum(), t_blocks=pl.col("blocks").sum())
    x = inter.join(dist_tot, on=["state_fips", d]).join(tgt_tot, on=target)
    return x.select(
        "state_fips",
        pl.lit(chamber).alias("chamber"),
        pl.col(d).alias("district"),
        (pl.col("state_fips") + pl.col(d)).alias("district_geoid"),
        (pl.col(d) == UNASSIGNED).alias("is_unassigned"),
        pl.lit(target).alias("target_type"),
        pl.col(target).alias("target_geoid"),
        "pop", "blocks",
        pl.when(pl.col("d_pop") > 0).then(pl.col("pop") / pl.col("d_pop"))
          .otherwise(pl.col("blocks") / pl.col("d_blocks")).alias("share_of_district"),
        pl.when(pl.col("t_pop") > 0).then(pl.col("pop") / pl.col("t_pop"))
          .otherwise(pl.col("blocks") / pl.col("t_blocks")).alias("share_of_target"),
        pl.when((pl.col("d_pop") > 0) & (pl.col("t_pop") > 0)).then(pl.lit("block_pop_2020"))
          .when(pl.col("d_pop") > 0).then(pl.lit("block_pop_2020; target share by block count (target has no residents)"))
          .when(pl.col("t_pop") > 0).then(pl.lit("block_pop_2020; district share by block count (district has no residents)"))
          .otherwise(pl.lit("block count (neither side has residents)")).alias("weight_method"),
        # ZZZ rows (is_unassigned) have no residents; a split by anything other than population (blocks, area)
        # should filter them out first.
    )


def crosswalk_with_assignment(assign: pl.DataFrame, chamber: str, target: str) -> pl.DataFrame:
    """crosswalk() plus how the row's blocks were assigned: 'bef', 'point', or 'bef+point'."""
    d = f"{chamber}_district"
    how = (assign.group_by("state_fips", d, target)
           .agg(pl.col(f"{chamber}_assignment").unique().sort().str.join("+").alias("assignment"))
           .rename({d: "district", target: "target_geoid"}))
    return crosswalk(assign, chamber, target).join(
        how, on=["state_fips", "district", "target_geoid"], how="left")


# --------------------------------------------------------------------------- seats


def seats_for(seats: dict, st: str, chamber: str, district: str) -> int:
    if district == UNASSIGNED:
        return 0
    ent = seats["states"][st].get(chamber) or {}
    return int(ent.get("seats_by_district", {}).get(district, ent.get("seats_per_district", 1)))


# --------------------------------------------------------------------------- build


DISTRICT_SCHEMA = {
    "state_fips": pl.Utf8, "usps": pl.Utf8, "chamber": pl.Utf8, "district": pl.Utf8, "district_geoid": pl.Utf8,
    "name": pl.Utf8, "lsy": pl.Utf8, "mtfcc": pl.Utf8, "is_unassigned": pl.Boolean, "seats": pl.Int64,
    "pop_2020": pl.Int64, "blocks": pl.Int64, "aland_m2": pl.Int64, "awater_m2": pl.Int64,
    "intpt_lat": pl.Float64, "intpt_lon": pl.Float64, "geometry_wkb": pl.Binary,
}
OUTPUT_TABLES = ("sld_districts", "sld_block_assignment", "sld_crosswalk", "state_totals")


def build_state(raw_root: Path, st: str, seats: dict, vintage) -> tuple[dict[str, pl.DataFrame], list[dict]]:
    """All four output tables for one state, each sorted the way the combined table is sorted, plus point-fallback
    counts (one entry per chamber that needed it)."""
    usps = STATES[st][0]
    point_stats: list[dict] = []
    a, state_total = read_pl_blocks(raw_root / "census_pl_blocks" / f"{usps.lower()}2020.pl.zip", st)
    district_rows = []
    for ch in CHAMBERS:
        col = f"{ch}_district"
        if ch == "sldl" and st in NO_LOWER_CHAMBER:
            a = a.with_columns(pl.lit(None, dtype=pl.Utf8).alias(col), pl.lit(None, dtype=pl.Utf8).alias(f"{ch}_assignment"))
            continue
        polys = read_tiger(raw_root / "census_tiger_sld" / f"tl_{vintage}_{st}_{ch}.zip", ch)
        b = read_bef(raw_root / "census_sld_bef" / f"{ch}26.zip", ch, st).select("block", pl.col("district").alias(col))
        extra = b.join(a.select("block"), on="block", how="anti")
        if extra.height:
            raise ValueError(f"{usps} {ch}: {extra.height} BEF blocks are not 2020 PL blocks")
        a = a.join(b, on="block", how="left").with_columns(
            pl.when(pl.col(col).is_null()).then(pl.lit("point")).otherwise(pl.lit("bef")).alias(f"{ch}_assignment"))
        del b
        missing = a.filter(pl.col(col).is_null())
        if missing.height:
            pts, multiple = assign_by_point(missing, polys)
            pts = pts.rename({"district": "pt"})
            point_stats.append({"state": usps, "chamber": ch, "point_assigned_blocks": missing.height,
                                "in_several_polygons": multiple})
            a = a.join(pts, on="block", how="left").with_columns(pl.coalesce(col, "pt").alias(col)).drop("pt")
        pop = a.group_by(col).agg(pop_2020=pl.col("pop").sum(), blocks=pl.len())
        tiger_codes = {p["district"] for p in polys}
        bef_codes = set(a[col].unique().to_list())
        if bef_codes - tiger_codes - {UNASSIGNED}:
            raise ValueError(f"{usps} {ch}: block codes not in TIGER: {sorted(bef_codes - tiger_codes)[:5]}")
        popd = {r[col]: r for r in pop.iter_rows(named=True)}
        for p in polys:
            r = popd.get(p["district"], {"pop_2020": 0, "blocks": 0})
            district_rows.append({
                "state_fips": st, "usps": usps, "chamber": ch, "district": p["district"],
                "district_geoid": st + p["district"], "name": p["name"], "lsy": p["lsy"], "mtfcc": p["mtfcc"],
                "is_unassigned": p["district"] == UNASSIGNED,
                "seats": seats_for(seats, st, ch, p["district"]),
                "pop_2020": r["pop_2020"], "blocks": r["blocks"],
                "aland_m2": p["aland_m2"], "awater_m2": p["awater_m2"],
                "intpt_lat": p["intpt_lat"], "intpt_lon": p["intpt_lon"], "geometry_wkb": p["geometry_wkb"],
            })
        # ZZZ blocks with no TIGER polygon (rare): keep them visible as an unassigned row.
        if UNASSIGNED in popd and UNASSIGNED not in tiger_codes:
            r = popd[UNASSIGNED]
            district_rows.append({
                "state_fips": st, "usps": usps, "chamber": ch, "district": UNASSIGNED, "district_geoid": st + UNASSIGNED,
                "name": "Unassigned (no district)", "lsy": str(vintage), "mtfcc": "", "is_unassigned": True, "seats": 0,
                "pop_2020": r["pop_2020"], "blocks": r["blocks"], "aland_m2": 0, "awater_m2": 0,
                "intpt_lat": None, "intpt_lon": None, "geometry_wkb": b""})
        del polys
    print(f"  {usps}: {a.height:,} blocks, population {int(a['pop'].sum()):,} (state total {state_total:,})", flush=True)
    tables = {
        "sld_districts": pl.DataFrame(district_rows, schema=DISTRICT_SCHEMA).sort("state_fips", "chamber", "district"),
        "sld_block_assignment": a.select(
            "block", "state_fips", "county", "tract", "place", "pop", "sldu_district", "sldu_assignment",
            "sldl_district", "sldl_assignment").sort("block"),
        "sld_crosswalk": pl.concat([crosswalk_with_assignment(a.filter(pl.col(f"{ch}_district").is_not_null()), ch, t)
                                    for ch in CHAMBERS for t in ("county", "place", "tract")]).sort(
            "state_fips", "chamber", "target_type", "district", "target_geoid"),
        "state_totals": pl.DataFrame({"state_fips": [st], "state_pop_2020": [state_total]}),
    }
    return tables, point_stats


def build(data_dir: Path, fips: list[str], fetch_only: bool = False, refresh: bool = False,
          seats: dict | None = None) -> dict:
    """One state at a time: each state's tables go to a part file and are freed before the next state; the
    parts (state order = sort order) are then streamed into the four combined tables."""
    fips = sorted(set(fips))  # a state listed twice is built once
    sources = load_sources()
    raw_root, out_dir = data_dir / "raw", data_dir / "processed" / "districts"
    files = fetch(raw_root, sources, fips, refresh)
    if fetch_only:
        return {"files": files}
    seats = seats or load_seats()
    vintage = sources["census_tiger_sld"]["fetch"]["vintage"]

    parts_dir = out_dir / "_parts"
    shutil.rmtree(parts_dir, ignore_errors=True)
    for t in OUTPUT_TABLES:
        (parts_dir / t).mkdir(parents=True)
    point_stats: list[dict] = []
    for st in sorted(fips):
        tables, stats = build_state(raw_root, st, seats, vintage)
        point_stats += stats
        for t, df in tables.items():
            df.write_parquet(parts_dir / t / f"{st}.parquet", compression="snappy")
        del tables
        gc.collect()

    outputs = {}
    for t in OUTPUT_TABLES:
        out = out_dir / f"{t}.parquet"
        parts = [parts_dir / t / f"{st}.parquet" for st in sorted(fips)]
        pl.scan_parquet(parts).sink_parquet(out, compression="snappy", maintain_order=True)
        outputs[out.name] = pl.scan_parquet(out).select(pl.len()).collect().item()
    shutil.rmtree(parts_dir)
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "states": [STATES[s][0] for s in fips],
        "sources": [{k: sources[sid][k] for k in ("id", "name", "publisher", "url", "license", "version")}
                    for sid in ("census_tiger_sld", "census_sld_bef", "census_pl_blocks")],
        "seat_table": {"path": "districts/seats.yaml", "sha256": sha256_of(SEATS)},
        "raw_files": [{k: f[k] for k in ("source", "file", "url", "bytes", "sha256")} for f in files],
        # Blocks missing from the equivalency files and placed by their internal point (none in the 2026 files).
        "point_fallback": {"blocks": sum(x["point_assigned_blocks"] for x in point_stats),
                           "in_several_polygons": sum(x["in_several_polygons"] for x in point_stats),
                           "by_state": point_stats},
        "outputs": [{"file": n, "rows": rows, "sha256": sha256_of(out_dir / n)} for n, rows in outputs.items()],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", nargs="*", help="USPS codes (default: 50 states and DC)")
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--fetch-only", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="download again even if a raw file is present")
    ap.add_argument("--no-commit-manifest", action="store_true", help="do not update districts/manifest.json")
    args = ap.parse_args()
    by_usps = {v[0]: k for k, v in STATES.items()}
    fips = sorted({by_usps[s.upper()] for s in args.states}) if args.states else sorted(STATES)  # a state listed twice is built once
    manifest = build(args.data_dir, fips, args.fetch_only, args.refresh)
    if not args.fetch_only and not args.no_commit_manifest and len(fips) == len(STATES):
        COMMITTED_MANIFEST.write_text(json.dumps(manifest, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
