"""District shapes and tables for the app's district map (D-174), from the districts build (D-081).

What:   For one state, reads data/processed/districts/ (written by `make districts`) and writes, to
        outputs/app-districts/<abbr>/:
          shapes.json        GeoJSON FeatureCollection, one feature per House and Senate district
                             (properties: district, chamber "house" | "senate", name), simplified for display;
          districts.json     one row per district: district, chamber, name, seats, 2020 population;
          county_shares.json per chamber, district -> county -> share of the county's 2020 people in the
                             district (the D-081 block crosswalk), used by the bundle builder as a check on the
                             run's ACS district shares.
        app/scripts/build-bundles.ts copies the first two into the state's district bundle.
Why:    The app's map page draws the boundaries of the plans in force (TIGER/Line 2026, session year 2026).
        Full-resolution TIGER polygons are about 9 MB for Pennsylvania; the app needs a display copy.
Method: Simplification keeps shared borders identical in neighbouring districts, so no gaps or overlaps
        appear between them: every vertex is tagged with the set of districts (same chamber) whose rings
        contain it; a vertex is a fixed node where that set changes or holds three or more districts, and
        each run of vertices between two nodes is simplified once (Douglas-Peucker, tolerance below, in
        degrees) and reused, in the same or reverse order, by every ring that contains it. Rings with no
        node (islands, enclosed districts) are fixed at their lowest and highest vertex. Coordinates are
        rounded to 4 decimals (about 10 m). Display only: not for legal boundary use.
Usage:  uv run python -m districts.app_shapes --state PA [--tolerance 0.0005] [--data-dir data] [--out-dir DIR]
        uv run python -m districts.app_shapes --all [--budget 400000]   (every covered state and DC, Montana sealed;
        each state at the smallest tolerance whose shapes.json fits the budget; D-4xx districts states lane)
        uv run python -m districts.app_shapes --summary   (the committed summary the build-output tests read in CI)
Refuses a state listed in validation/no_inspection.json (D-157). PA and NH have district bundles today; only
PA is configured (app/bundles.config.json).
Source: U.S. Census Bureau TIGER/Line 2026 SLDU/SLDL and the 2026 SLD block equivalency files (public domain).
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
NO_INSPECTION = ROOT / "validation/no_inspection.json"
CHAMBER = {"sldl": "house", "sldu": "senate"}
DECIMALS = 4
# Montana keeps its reserve seal (D-284): no app shapes are built for it here (districts states lane).
SEALED = {"MT", "30"}
# Display name of each chamber (districts.json "chamber_label"). Nebraska has one chamber, coded as SLDU; DC has no
# legislature: TIGER codes its 8 Council wards as SLDU, so DC shows wards (and statewide figures), never a House.
LOWER_LABEL = {"CA": "Assembly", "NV": "Assembly", "NY": "Assembly", "WI": "Assembly", "NJ": "General Assembly",
               "MD": "House of Delegates", "VA": "House of Delegates", "WV": "House of Delegates"}
UPPER_LABEL = {"NE": "Legislature (one chamber)", "DC": "Council ward"}
# Size budget for --all: the smallest tolerance (degrees) whose shapes.json fits the budget and keeps every district.
TOLERANCES = (0.0005, 0.001, 0.002, 0.004, 0.006)
BUDGET_BYTES = 400_000

Pt = tuple[float, float]


def read_wkb_multipolygon(b: bytes) -> list[list[list[Pt]]]:
    """Little-endian WKB MultiPolygon (as districts/build.py to_wkb writes it) -> polygons of rings."""
    if not b:
        return []
    order, gtype, n = struct.unpack_from("<BII", b, 0)
    if order != 1 or gtype != 6:
        raise ValueError(f"expected little-endian WKB MultiPolygon, got order {order} type {gtype}")
    off, polys = 9, []
    for _ in range(n):
        order, gtype, nrings = struct.unpack_from("<BII", b, off)
        if order != 1 or gtype != 3:
            raise ValueError("expected WKB Polygon inside the MultiPolygon")
        off += 9
        rings = []
        for _ in range(nrings):
            (npts,) = struct.unpack_from("<I", b, off)
            off += 4
            flat = struct.unpack_from(f"<{2 * npts}d", b, off)
            off += 16 * npts
            rings.append([(flat[2 * i], flat[2 * i + 1]) for i in range(npts)])
        polys.append(rings)
    return polys


def douglas_peucker(pts: list[Pt], tol: float) -> list[Pt]:
    """Iterative Douglas-Peucker; keeps both end points."""
    if len(pts) <= 2:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    tol2 = tol * tol
    while stack:
        i, j = stack.pop()
        (x0, y0), (x1, y1) = pts[i], pts[j]
        dx, dy = x1 - x0, y1 - y0
        den = dx * dx + dy * dy
        best, at = -1.0, -1
        for k in range(i + 1, j):
            px, py = pts[k]
            if den == 0:
                d2 = (px - x0) ** 2 + (py - y0) ** 2
            else:
                t = ((px - x0) * dx + (py - y0) * dy) / den
                t = min(1.0, max(0.0, t))
                d2 = (px - x0 - t * dx) ** 2 + (py - y0 - t * dy) ** 2
            if d2 > best:
                best, at = d2, k
        if best > tol2:
            keep[at] = True
            stack += [(i, at), (at, j)]
    return [p for p, k in zip(pts, keep) if k]


def simplify_chamber(features: list[tuple[str, list[list[list[Pt]]]]], tol: float) -> dict[str, list[list[list[Pt]]]]:
    """Shared-border simplification for one chamber's districts (see the module docstring)."""
    owners: dict[Pt, set[str]] = {}
    for d, polys in features:
        for poly in polys:
            for ring in poly:
                for p in ring:
                    owners.setdefault(p, set()).add(d)
    cache: dict[tuple[Pt, ...], list[Pt]] = {}

    def chain(run: list[Pt]) -> list[Pt]:
        key = tuple(run)
        rev = key[::-1]
        if key in cache:
            return cache[key]
        if rev in cache:
            return cache[rev][::-1]
        # Canonical direction, so a border shared by two rings (traversed in opposite directions) simplifies once.
        if rev < key:
            out = douglas_peucker(list(rev), tol)[::-1]
        else:
            out = douglas_peucker(run, tol)
        cache[key] = out
        return out

    out: dict[str, list[list[list[Pt]]]] = {}
    for d, polys in features:
        new_polys = []
        for poly in polys:
            new_rings = []
            for ring in poly:
                pts = ring[:-1] if ring[0] == ring[-1] else ring[:]
                n = len(pts)
                if n < 3:
                    continue
                sets = [frozenset(owners[p]) for p in pts]
                fixed = [len(sets[i]) >= 3 or sets[i] != sets[i - 1] or sets[i] != sets[(i + 1) % n] for i in range(n)]
                if not any(fixed):
                    fixed[min(range(n), key=lambda i: pts[i])] = True
                    fixed[max(range(n), key=lambda i: pts[i])] = True
                start = fixed.index(True)
                rot = pts[start:] + pts[:start]
                frot = fixed[start:] + fixed[:start]
                nodes = [i for i, f in enumerate(frot) if f] + [n]
                res: list[Pt] = []
                for a, b in zip(nodes, nodes[1:]):
                    seg = rot[a:b + 1] if b < n else rot[a:] + rot[:1]
                    res += chain(seg)[:-1]
                rounded: list[Pt] = []
                for x, y in res:
                    q = (round(x, DECIMALS), round(y, DECIMALS))
                    if not rounded or rounded[-1] != q:
                        rounded.append(q)
                if len(rounded) > 1 and rounded[0] == rounded[-1]:
                    rounded.pop()
                if len(rounded) >= 3:
                    new_rings.append(rounded + rounded[:1])
                elif not new_rings:
                    break  # the outer ring collapsed: drop the polygon (a sliver below display resolution)
            if new_rings:
                new_polys.append(new_rings)
        out[d] = new_polys
    return out


def masked_states() -> set[str]:
    rule = json.loads(NO_INSPECTION.read_text())
    return {s["abbr"] for s in rule["states"]} | {s["fips"] for s in rule["states"]}


def build(abbr: str, data_dir: Path, out_dir: Path, tol: float) -> dict:
    abbr = abbr.upper()
    if abbr in SEALED or abbr in masked_states():
        raise SystemExit(f"{abbr} is a no-inspection state (D-157, validation/no_inspection.json): refused")
    src = data_dir / "processed" / "districts"
    d = pl.read_parquet(src / "sld_districts.parquet").filter((pl.col("usps") == abbr) & ~pl.col("is_unassigned"))
    if d.is_empty():
        raise SystemExit(f"{abbr}: no districts in {src} (run: make districts, or uv run python -m districts.build --states {abbr})")
    fips = d["state_fips"][0]
    if fips in SEALED or fips in masked_states():
        raise SystemExit(f"state {abbr} is a no-inspection state (D-157): refused")
    out_dir.mkdir(parents=True, exist_ok=True)
    features, rows, stats = [], [], {}
    for ch, app_ch in CHAMBER.items():
        part = d.filter(pl.col("chamber") == ch).sort("district")
        geoms = [(r["district"], read_wkb_multipolygon(r["geometry_wkb"])) for r in part.iter_rows(named=True)]
        simple = simplify_chamber(geoms, tol)
        before = sum(len(rg) for _, ps in geoms for p in ps for rg in p)
        after = sum(len(rg) for ps in simple.values() for p in ps for rg in p)
        stats[app_ch] = {"districts": part.height, "vertices_before": before, "vertices_after": after}
        for r in part.iter_rows(named=True):
            polys = simple[r["district"]]
            if not polys:
                raise SystemExit(f"{abbr} {app_ch} {r['district']}: no polygon left after simplification (lower --tolerance)")
            features.append({"type": "Feature", "properties": {"district": r["district"], "chamber": app_ch, "name": r["name"]},
                             "geometry": {"type": "MultiPolygon", "coordinates": [[[list(p) for p in ring] for ring in poly] for poly in polys]}})
            label = LOWER_LABEL.get(abbr, "House") if app_ch == "house" else UPPER_LABEL.get(abbr, "Senate")
            rows.append({"district": r["district"], "chamber": app_ch, "chamber_label": label, "name": r["name"], "seats": r["seats"],
                         "population": r["pop_2020"]})
    shapes = {"type": "FeatureCollection", "features": features}
    (out_dir / "shapes.json").write_text(json.dumps(shapes, separators=(",", ":")) + "\n")
    (out_dir / "districts.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")

    cw = pl.read_parquet(src / "sld_crosswalk.parquet").filter(
        (pl.col("state_fips") == fips) & (pl.col("target_type") == "county") & ~pl.col("is_unassigned"))
    shares: dict[str, dict[str, dict[str, float]]] = {"house": {}, "senate": {}}
    for r in cw.iter_rows(named=True):
        shares[CHAMBER[r["chamber"]]].setdefault(r["district"], {})[r["target_geoid"]] = round(r["share_of_target"], 6)
    manifest = json.loads((src / "manifest.json").read_text())
    (out_dir / "county_shares.json").write_text(json.dumps({
        "what": "share of each county's 2020 people in each district (D-081 block crosswalk, share_of_target)",
        "source_manifest_generated_at": manifest.get("generated_at"),
        "chambers": shares,
    }, separators=(",", ":")) + "\n")
    labels = {r["chamber"]: r["chamber_label"] for r in rows}
    meta = {"state": abbr, "tolerance_degrees": tol, "chambers": labels, "decimals": DECIMALS, "stats": stats,
            "shapes_bytes": (out_dir / "shapes.json").stat().st_size,
            "source": "TIGER/Line 2026 SLDU/SLDL via data/processed/districts (D-081)",
            "outputs_sha256": {o["file"]: o["sha256"] for o in manifest.get("outputs", [])}}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


def covered_states(data_dir: Path) -> list[str]:
    """Every state and DC in the districts build, less Montana (sealed) and any no-inspection state."""
    d = pl.scan_parquet(data_dir / "processed" / "districts" / "sld_districts.parquet").select("usps", "state_fips").unique().collect()
    masked = SEALED | masked_states()
    return sorted(u for u, f in d.iter_rows() if u not in masked and f not in masked)


def build_within_budget(abbr: str, data_dir: Path, out_dir: Path, budget: int = BUDGET_BYTES) -> dict:
    """The smallest tolerance in TOLERANCES whose shapes fit the budget with every district kept; the coarsest that
    keeps every district if none fits (recorded in meta.json as over_budget)."""
    meta = None
    for tol in TOLERANCES:
        try:
            meta = build(abbr, data_dir, out_dir, tol)
        except SystemExit as e:  # a district collapsed at this tolerance: keep the last good one
            if meta is None or "no polygon left" not in str(e):
                raise
            meta = build(abbr, data_dir, out_dir, prev)
            break
        prev = tol
        if meta["shapes_bytes"] <= budget:
            break
    meta["budget_bytes"] = budget
    meta["over_budget"] = meta["shapes_bytes"] > budget
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


# D-519: the build outputs are git-ignored (outputs/), so CI could not check them and the 101 build-output tests in
# tests/python/test_districts_states.py skipped. This committed summary (about 100 KB) holds, per state, exactly what
# those tests check: the district ids and labels in shapes.json and districts.json, the file sizes, whether every
# feature has coordinates, and the county ids in counties.json and county_shares.json. The tests check the summary in
# CI and, where the outputs are built, that the summary is the outputs' own (so it cannot drift from them).
SUMMARY = ROOT / "districts" / "app_districts_summary.json"


def summarize(d: Path) -> dict | None:
    """What the build-output tests check, read from one state's outputs/app-districts/<st>/ (None if not built)."""
    if not (d / "shapes.json").exists():
        return None
    shapes = json.loads((d / "shapes.json").read_text())
    rows = json.loads((d / "districts.json").read_text())
    out: dict = {"shapes_bytes": (d / "shapes.json").stat().st_size,
                 "shapes_have_coordinates": all(bool(f["geometry"]["coordinates"]) for f in shapes["features"]),
                 "chambers": {}}
    for ch in sorted({f["properties"]["chamber"] for f in shapes["features"]} | {r["chamber"] for r in rows}):
        out["chambers"][ch] = {
            "shape_ids": sorted(f["properties"]["district"] for f in shapes["features"] if f["properties"]["chamber"] == ch),
            "table_ids": sorted(r["district"] for r in rows if r["chamber"] == ch),
            "labels": sorted({r["chamber_label"] for r in rows if r["chamber"] == ch}),
        }
    c = d / "counties.json"
    if c.exists():
        fc = json.loads(c.read_text())
        out["counties"] = {"geoids": [f["properties"]["geoid"] for f in fc["features"]], "bytes": c.stat().st_size,
                           "complete": all(bool(f["geometry"]["coordinates"]) and bool(f["properties"]["name"]) for f in fc["features"])}
    cs = d / "county_shares.json"
    if cs.exists():
        out["county_share_geoids"] = sorted({g for chm in json.loads(cs.read_text())["chambers"].values() for dd in chm.values() for g in dd})
    return out


def write_summary(base: Path) -> dict:
    """Writes SUMMARY from every built state folder under base (outputs/app-districts)."""
    states = {p.name.upper(): summarize(p) for p in sorted(base.iterdir()) if p.is_dir() and p.name.upper() not in SEALED}
    doc = {"about": "Summary of outputs/app-districts (git-ignored) for the build-output tests in CI; written by "
                    "uv run python -m districts.app_shapes --summary after --all and districts.county_shapes --all (D-519).",
           "states": {k: v for k, v in states.items() if v is not None}}
    SUMMARY.write_text(json.dumps(doc, separators=(",", ":"), sort_keys=True) + "\n")
    return doc


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--state", help="USPS code, e.g. PA")
    g.add_argument("--all", action="store_true", help="every covered state and DC (Montana sealed), each within the size budget")
    g.add_argument("--summary", action="store_true", help="write districts/app_districts_summary.json from the built outputs (D-519)")
    ap.add_argument("--budget", type=int, default=BUDGET_BYTES, help="--all: shapes.json budget in bytes")
    ap.add_argument("--tolerance", type=float, default=0.0005, help="Douglas-Peucker tolerance in degrees (default 0.0005, about 50 m)")
    ap.add_argument("--data-dir", type=Path, default=ROOT / "data")
    ap.add_argument("--out-dir", type=Path, default=None)
    args = ap.parse_args()
    if args.summary:
        doc = write_summary(args.out_dir or ROOT / "outputs" / "app-districts")
        print(f"{SUMMARY.relative_to(ROOT)}: {len(doc['states'])} states")
        return 0
    if args.all:
        base = args.out_dir or ROOT / "outputs" / "app-districts"
        for st in covered_states(args.data_dir):
            m = build_within_budget(st, args.data_dir, base / st.lower(), args.budget)
            print(f"{st} tol {m['tolerance_degrees']} {m['shapes_bytes']:>8} bytes {m['chambers']}{' OVER BUDGET' if m['over_budget'] else ''}", flush=True)
        return 0
    out = args.out_dir or ROOT / "outputs" / "app-districts" / args.state.lower()
    meta = build(args.state, args.data_dir, out, args.tolerance)
    print(json.dumps(meta, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
