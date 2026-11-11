"""Pencils observed measure (coordinator ruling 4, D-389; lane P, D-393): what the funnel shows in place of the modelled
Pencils stage until an E-193 tranche passes.

What:   Buildings with 2 to 4 homes (BPS 2-unit and 3-4-unit columns, imputed block) permitted in 2021 to 2025, the homes
        in them, and the municipalities with any, for the state, every county, House and Senate district and municipality
        of Pennsylvania; written to app/public/bundles/pa/pencils/ in the app schema (app/schemas/pencils-*.schema.json on
        f5/funnel-app) with status not_passed and pass_record null.
Why here: kept apart from pipeline/builder_econ_inputs.py, which reads no permit row (tests/python/test_builder_econ_inputs.py),
        and from pipeline/e193_place_reader.py, which refuses Pennsylvania. These PA annual rows were already seen and are
        allowed for this display only; they are never an E-193 input.
Usage:  uv run --frozen python -m pipeline.pencils_observed
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"

# Coordinator ruling 4 (D-389): the pre-declared observed measure shown in place of the modelled Pencils stage until a
# tranche passes. Pennsylvania annual place rows 2021 to 2025 (already seen; allowed for this display, never an E-193
# input: pipeline/e193_place_reader.py refuses Pennsylvania). Buildings with 2 units or 3 to 4 units (imputed block).

OBS_YEARS = (2021, 2022, 2023, 2024, 2025)
OBS_LABEL = "Where small buildings were permitted in the last five years (observed, not a model estimate)"
PENCILS_DIR = ROOT / "app/public/bundles/pa/pencils"


def observed_by_municipality() -> tuple[dict[str, dict[str, int]], dict]:
    """{county subdivision geoid (10 digits): {buildings, homes}} from the PA annual place files, sealed county-years,
    sealed places and masked states dropped on identifiers first; rows with no FIPS MCD linked by BPS ID to the latest
    MCD code of that ID (as pipeline/kb_place_data.py)."""
    from pipeline.district_allocation import _sealed_places
    from pipeline.no_inspection import is_masked
    from pipeline.sealed import is_sealed
    sp = _sealed_places()
    out: dict[str, dict[str, int]] = {}
    link: dict[str, str] = {}
    stats = {"rows": 0, "dropped_on_identifiers": 0, "unlinked_buildings": 0}
    recs = []
    for y in sorted(OBS_YEARS, reverse=True):
        for rr in ("ne", "mw", "so", "we"):
            with (RAW / "census_bps_place_national" / f"{rr}{y}a.txt").open(newline="", encoding="latin-1") as f:
                r = csv.reader(f)
                h = next(r)
                mc, fc = h.index("FIPS MCD"), h.index("FIPS Place")
                for rec in r:
                    if len(rec) < 30 or not rec[0].strip().isdigit() or rec[1].strip().zfill(2) != "42":
                        continue
                    county = "42" + rec[3].strip().zfill(3)
                    id6 = "42" + rec[2].strip()
                    mcd = county + rec[mc].strip().zfill(5) if rec[mc].strip().strip("0") else None
                    fp = "42" + rec[fc].strip().zfill(5) if rec[fc].strip().strip("0") else None
                    if mcd and id6 not in link:
                        link[id6] = mcd
                    recs.append((y, county, id6, mcd, fp, rec))
    for y, county, id6, mcd, fp, rec in recs:
        stats["rows"] += 1
        if county.endswith("000") or is_sealed(county, y) or (fp and fp in sp) or "state:42" in sp or is_masked("42"):
            stats["dropped_on_identifiers"] += 1
            continue
        imp = rec[-24:-12]
        b, u = int(imp[3]) + int(imp[6]), int(imp[4]) + int(imp[7])
        g = mcd or link.get(id6)
        if g is None:
            stats["unlinked_buildings"] += b
            continue
        m = out.setdefault(g, {"buildings": 0, "homes": 0})
        m["buildings"] += b
        m["homes"] += u
    return out, stats


def _round_shares(total: int, shares: dict[str, float]) -> dict[str, int]:
    """Largest-remainder rounding: whole numbers that add to `total` exactly."""
    s = sum(shares.values())
    if total == 0 or s <= 0:
        return {k: 0 for k in shares}
    raw = {k: total * v / s for k, v in shares.items()}
    out = {k: int(math.floor(x)) for k, x in raw.items()}
    for k in sorted(raw, key=lambda k: (-(raw[k] - out[k]), k))[: total - sum(out.values())]:
        out[k] += 1
    return out


def write_observed_bundles(dest: Path = PENCILS_DIR) -> dict:
    """Write pencils/index.json and pencils/<kind>/<id>.json for every area (app/schemas/pencils-*.schema.json)."""
    import polars as pl
    from pipeline.parta.blocks import rows as pl_blocks
    places = json.loads((ROOT / "app/public/bundles/pa/places/index.json").read_text())
    munis = sorted(p.stem for p in (ROOT / "app/public/bundles/pa/places/municipality").glob("*.json"))
    name = {}
    for kind in ("county", "house", "senate", "municipality"):
        for f in (ROOT / f"app/public/bundles/pa/places/{kind}").glob("*.json"):
            name[(kind, f.stem)] = json.loads(f.read_text())["geo"]["name"]
    obs, stats = observed_by_municipality()
    # block housing units by municipality part and district (2020 PL 94-171; 2026 SLD block equivalency)
    asg = pl.read_parquet(ROOT / "data/processed/districts/sld_block_assignment.parquet", columns=["block", "state_fips", "sldl_district", "sldu_district"]).filter(pl.col("state_fips") == "42")
    dist = {b: (l, u) for b, l, u in asg.select("block", "sldl_district", "sldu_district").iter_rows()}
    hu: dict[str, dict[tuple[str, str], int]] = defaultdict(lambda: defaultdict(int))
    muni_hu: dict[str, int] = defaultdict(int)
    for b in pl_blocks():
        l, u = dist[b["block"]]
        hu[b["cousub"]][("house", l)] += b["hu"]
        hu[b["cousub"]][("senate", u)] += b["hu"]
        muni_hu[b["cousub"]] += b["hu"]
    mset = set(munis)
    # a BPS municipality code outside the 10-digit list (a municipality in more than one county) goes to its parts by
    # their 2020 block housing units
    by_code: dict[str, list[str]] = defaultdict(list)
    for m in munis:
        by_code[m[5:]].append(m)
    part: dict[str, dict[str, int]] = {m: {"buildings": 0, "homes": 0} for m in munis}
    whole_any: dict[str, bool] = {m: False for m in munis}
    split_note: set[str] = set()
    for g, v in obs.items():
        parts = [g] if g in mset else by_code.get(g[5:], [])
        if not parts:
            stats["unlinked_buildings"] += v["buildings"]
            continue
        if len(parts) > 1 or g not in mset:
            parts = by_code[g[5:]]
            split_note.update(parts)
        sh = {p: muni_hu.get(p, 0) for p in parts}
        if not any(sh.values()):
            sh = {p: 1.0 for p in parts}
        for k in ("buildings", "homes"):
            for p, x in _round_shares(v[k], sh).items():
                part[p][k] += x
        for p in parts:
            whole_any[p] = whole_any[p] or v["buildings"] > 0
    src_tab = "Census Building Permits Survey annual place files 2021 to 2025 (data/raw/census_bps_place_national), 2-unit and 3-4-unit buildings, imputed estimates"
    areas: dict[tuple[str, str], dict] = {}

    def put(kind: str, aid: str, nm: str, b: int, h: int, anyn: int, tot: int) -> None:
        areas[(kind, aid)] = {"schema_version": "f5-pencils-1", "kind": kind, "id": aid, "name": nm,
                              "observed": {"buildings": b, "homes": h, "places_with_any": anyn, "places_total": tot,
                                           "source": f"pencils/{kind}/{aid}.json#/observed: {src_tab}"}}
    for m in munis:
        put("municipality", m, name[("municipality", m)], part[m]["buildings"], part[m]["homes"], int(whole_any[m]), 1)
    counties = sorted({m[:5] for m in munis})
    for c in counties:
        ms = [m for m in munis if m[:5] == c]
        put("county", c, name[("county", c)], sum(part[m]["buildings"] for m in ms), sum(part[m]["homes"] for m in ms), sum(whole_any[m] for m in ms), len(ms))
    for kind, n in (("house", 203), ("senate", 50)):
        tot: dict[str, dict[str, int]] = defaultdict(lambda: {"buildings": 0, "homes": 0})
        members: dict[str, set[str]] = defaultdict(set)
        for m in munis:
            sh = {d: x for (k, d), x in hu.get(m, {}).items() if k == kind and x > 0}
            for d in sh:
                members[d].add(m)
            for k in ("buildings", "homes"):
                for d, x in _round_shares(part[m][k], sh).items():
                    tot[d][k] += x
        for i in range(1, n + 1):
            d = f"{i:03d}"
            label = f"State {'House' if kind == 'house' else 'Senate'} District {i}"
            put(kind, d, label, tot[d]["buildings"], tot[d]["homes"], sum(whole_any[m] for m in members[d]), max(1, len(members[d])))
    put("state", "42", "Pennsylvania", sum(part[m]["buildings"] for m in munis), sum(part[m]["homes"] for m in munis), sum(whole_any.values()), len(munis))
    index = {"schema_version": "f5-pencils-1", "fixture": False, "status": "not_passed", "registration": "E-193", "tranche": None,
             "pass_record": None,
             "observed": {"label": OBS_LABEL, "first_year": OBS_YEARS[0], "last_year": OBS_YEARS[-1],
                          "source": f"pencils/index.json#/observed: {src_tab}; districts: municipalities shared out by 2020 block housing units (PL 94-171, 2026 block equivalency files); built by pipeline/pencils_observed.py"}}
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    for (kind, aid), rec in areas.items():
        (dest / kind).mkdir(exist_ok=True)
        (dest / kind / f"{aid}.json").write_text(json.dumps(rec, indent=1) + "\n")
    st = areas[("state", "42")]["observed"]
    summary = {"years": list(OBS_YEARS), "state": st, "areas": {k: sum(1 for a in areas if a[0] == k) for k in ("state", "county", "house", "senate", "municipality")},
               "county_parts_split": sorted(split_note), "stats": stats, "places_index_geographies": places["geographies"],
               "checks": {"counties_add_to_state": sum(areas[("county", c)]["observed"]["buildings"] for c in counties) == st["buildings"],
                          "house_add_to_state": sum(areas[("house", f"{i:03d}")]["observed"]["buildings"] for i in range(1, 204)) == st["buildings"],
                          "senate_add_to_state": sum(areas[("senate", f"{i:03d}")]["observed"]["buildings"] for i in range(1, 51)) == st["buildings"]}}
    out = ROOT / "validation/builder_econ/e193/observed_measure_pa.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1) + "\n")
    return summary


if __name__ == "__main__":
    print(json.dumps(write_observed_bundles(), indent=1)[:1500])
