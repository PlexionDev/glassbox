"""Pencils observed measure (coordinator ruling 4, D-389; lane P, D-399): what the funnel shows in place of the modelled
Pencils stage until an E-193 tranche passes.

What:   Buildings with 2 to 4 homes (BPS 2-unit and 3-4-unit columns, imputed block) permitted in 2021 to 2025, the homes
        in them, and the municipalities with any, for the state, every county, House and Senate district and municipality
        of Pennsylvania; written to app/public/bundles/pa/pencils/ in the app schema (app/schemas/pencils-*.schema.json on
        f5/funnel-app) with status not_passed and pass_record null.
Linking: each BPS row goes to the places-list municipality (10-digit state, county and county subdivision code, as
        app/public/bundles/pa/places/municipality) by its BPS ID: the ID's code in the latest year whose county
        subdivision code is in the places list (so a municipality whose code changed, such as Penn Hills, keeps its
        places-list code), else by its county subdivision code, else by its name within its county. "County ...
        Unincorporated Area" rows are credited to the county (and the state), and to House and Senate districts by the
        county's 2020 block housing units in each district; they belong to no municipality. A municipality in more than
        one county is credited to the county part its permit office reports in, as the BPS county table does (the other
        parts show their own rows, if any).
Shares: buildings are shared first (largest remainder); the homes of each share are the municipality's homes per
        building times its buildings, held to 2 x buildings <= homes <= 4 x buildings, again by largest remainder, so
        every area's pair is possible and the parts add to the whole.
Coverage: a municipality with no row of its own in a county with a county permit office row is reported by that office:
        where the office reported no 2-4 unit building in the five years, the municipality is an observed zero; otherwise
        its file says the permits are in the county total, not by municipality, and it is left out of places_total. A
        municipality with no row and no county office is not an observed zero: its file says "not in the Building
        Permits Survey 2021 to 2025" and it is left out of places_total of every larger area.
Checks (asserted on every build): every county equals the BPS county table for 2021 to 2025 (pipeline/sealed
        read_county_permits), the state equals its sum, House and Senate districts add to the state, every area's homes
        lie in [2 x buildings, 4 x buildings], and no row with permits is left unlinked.
Why here: kept apart from pipeline/builder_econ_inputs.py, which reads no permit row (tests/python/test_builder_econ_inputs.py),
        and from pipeline/e193_place_reader.py, which refuses Pennsylvania. These PA annual rows were already seen and are
        allowed for this display only; they are never an E-193 input.
Usage:  uv run --frozen python -m pipeline.pencils_observed
"""

from __future__ import annotations

import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
OBS_YEARS = (2021, 2022, 2023, 2024, 2025)
OBS_LABEL = "Where small buildings were permitted in the last five years (observed, not a model estimate)"
PENCILS_DIR = ROOT / "app/public/bundles/pa/pencils"
SRC = "Census Building Permits Survey annual place files 2021 to 2025 (data/raw/census_bps_place_national), 2-unit and 3-4-unit buildings, imputed estimates"
DISTRICT_NOTE = "municipal totals shared out by 2020 block housing units; not where the permits were issued"
NOT_COVERED = "not in the Building Permits Survey 2021 to 2025"


def _norm(name: str) -> str:
    n = name.lower()
    for w in ("township", "borough", "municipality", "city", "town"):
        n = n.replace(w, "")
    return re.sub(r"[^a-z]", "", n)


def bps_rows(years=OBS_YEARS, raw: Path | None = None, st: str = "42") -> list[dict]:
    """The state's rows of the annual place files (Pennsylvania by default), sealed county-years, sealed places and masked
    states dropped on identifiers."""
    from pipeline.district_allocation import _sealed_places
    from pipeline.no_inspection import is_masked
    from pipeline.sealed import is_sealed
    sp = _sealed_places()
    out = []
    for y in years:
        for rr in ("ne", "mw", "so", "we"):
            with ((raw or RAW / "census_bps_place_national") / f"{rr}{y}a.txt").open(newline="", encoding="latin-1") as f:
                r = csv.reader(f)
                h = next(r)
                mc, fc, nc = h.index("FIPS MCD"), h.index("FIPS Place"), h.index("Place")
                for rec in r:
                    if len(rec) < 30 or not rec[0].strip().isdigit() or rec[1].strip().zfill(2) != st:
                        continue
                    county = st + rec[3].strip().zfill(3)
                    fp = st + rec[fc].strip().zfill(5) if rec[fc].strip().strip("0") else None
                    if county.endswith("000") or is_sealed(county, y) or (fp and fp in sp) or f"state:{st}" in sp or is_masked(st):
                        continue
                    imp = rec[-24:-12]
                    out.append({"year": y, "county": county, "id6": st + rec[2].strip(), "name": rec[nc].strip(),
                                "mcd": county + rec[mc].strip().zfill(5) if rec[mc].strip().strip("0") else None,
                                "b": int(imp[3]) + int(imp[6]), "h": int(imp[4]) + int(imp[7])})
    return out


def link(rows: list[dict], munis: dict[str, str]) -> tuple[dict, dict, dict]:
    """(by municipality code: b, h, rows), (unincorporated by county: b, h), stats. See the module docstring."""
    by_id6: dict[str, str] = {}
    for r in sorted(rows, key=lambda r: -r["year"]):  # the latest year whose code is in the places list wins
        if r["mcd"] in munis and r["id6"] not in by_id6:
            by_id6[r["id6"]] = r["mcd"]
    by_code = defaultdict(list)
    by_name = {}
    for g, nm in munis.items():
        by_code[g[5:]].append(g)
        by_name[(g[:5], _norm(nm))] = g
    out: dict = defaultdict(lambda: {"b": 0, "h": 0, "rows": 0})
    unin: dict = defaultdict(lambda: {"b": 0, "h": 0, "rows": 0, "names": set()})
    stats = {"rows": len(rows), "by_id": 0, "by_code": 0, "by_name": 0, "unincorporated_rows": 0, "unlinked": []}
    for r in rows:
        nm = r["name"].lower()
        if "unincorporated" in nm or (r["mcd"] is None and nm.endswith(" county") and r["id6"] not in by_id6):
            # a county permit office row ("Adams County", "Indiana County Part Unincorporated Area"): no municipality
            unin[r["county"]]["b"] += r["b"]
            unin[r["county"]]["h"] += r["h"]
            unin[r["county"]]["rows"] += 1
            unin[r["county"]]["names"].add(r["name"])
            stats["unincorporated_rows"] += 1
            continue
        g = by_id6.get(r["id6"])
        if g:
            stats["by_id"] += 1
        elif r["mcd"] and r["mcd"] in munis:
            g = r["mcd"]
            stats["by_code"] += 1
        elif r["mcd"] and len(by_code.get(r["mcd"][5:], [])) == 1:
            g = by_code[r["mcd"][5:]][0]
            stats["by_code"] += 1
        else:
            g = by_name.get((r["county"], _norm(r["name"])))
            if g:
                stats["by_name"] += 1
        if g is None:
            if r["b"] or r["h"]:
                stats["unlinked"].append({k: r[k] for k in ("year", "county", "id6", "name", "b", "h")})
            continue
        out[g]["b"] += r["b"]
        out[g]["h"] += r["h"]
        out[g]["rows"] += 1
    return dict(out), dict(unin), stats


def round_shares(total: int, shares: dict[str, float]) -> dict[str, int]:
    """Largest-remainder rounding: whole numbers that add to `total` exactly."""
    s = sum(shares.values())
    if total == 0 or s <= 0:
        return {k: 0 for k in shares}
    raw = {k: total * v / s for k, v in shares.items()}
    out = {k: int(math.floor(x)) for k, x in raw.items()}
    for k in sorted(raw, key=lambda k: (-(raw[k] - out[k]), k))[: total - sum(out.values())]:
        out[k] += 1
    return out


def share_pair(b: int, h: int, shares: dict[str, float]) -> dict[str, tuple[int, int]]:
    """Buildings first (largest remainder), then homes = homes per building x buildings, held to [2b, 4b] in each part
    and adding to h exactly (largest remainder). Needs 2b <= h <= 4b for the whole."""
    if not (2 * b <= h <= 4 * b):
        raise ValueError(f"impossible pair: {b} buildings, {h} homes")
    if not shares:
        raise ValueError("no parts to share among")
    bs = round_shares(b, shares)
    if b == 0:
        return {k: (0, 0) for k in shares}
    t = {k: h * x / b for k, x in bs.items()}
    hs = {k: min(4 * bs[k], max(2 * bs[k], int(math.floor(t[k])))) for k in bs}
    rest = h - sum(hs.values())
    order = sorted(bs, key=lambda k: (-(t[k] - math.floor(t[k])), k))
    while rest > 0:
        for k in order:
            if rest > 0 and hs[k] < 4 * bs[k]:
                hs[k] += 1
                rest -= 1
    while rest < 0:
        for k in reversed(order):
            if rest < 0 and hs[k] > 2 * bs[k]:
                hs[k] -= 1
                rest += 1
    return {k: (bs[k], hs[k]) for k in bs}


PA_DISTRICTS = {"house": [(f"{i:03d}", f"State House District {i}") for i in range(1, 204)],
                "senate": [(f"{i:03d}", f"State Senate District {i}") for i in range(1, 51)]}


def build_areas(rows: list[dict], munis: dict[str, str], county_names: dict[str, str], muni_hu: dict, hu: dict, chu: dict,
                st: str = "42", st_name: str = "Pennsylvania", districts: dict | None = None) -> tuple[dict, dict]:
    """Every area's observed block from the linked rows (pure; tested with synthetic inputs). Pennsylvania by default;
    New Hampshire passes its own state code, name and district lists (codes and names)."""
    districts = districts or PA_DISTRICTS
    obs, unin, stats = link(rows, munis)
    by_code = defaultdict(list)
    for m in munis:
        by_code[m[5:]].append(m)
    part = {m: (0, 0) for m in munis}
    covered = {m: False for m in munis}
    anyb = {m: False for m in munis}
    for g, v in obs.items():
        part[g] = (part[g][0] + v["b"], part[g][1] + v["h"])  # the county part the permit office reports in (as the BPS county table)
        covered[g] = True
        anyb[g] = anyb[g] or v["b"] > 0
    # a municipality with no row of its own in a county with a county permit office row is reported by that office
    by_office = {m for m in munis if not covered[m] and m[:5] in unin}
    for m in by_office:
        if unin[m[:5]]["b"] == 0:
            covered[m] = True  # the office reported no 2-4 unit building in the county: an observed zero
    areas: dict = {}

    def put(kind, aid, nm, b, h, anyn, tot, note="", office=None):
        # D-395: covered is false where no municipality of the area is in the BPS 2021 to 2025 (the screen says so);
        # places_total counts the covered municipalities only, so it can be 0
        areas[(kind, aid)] = {"schema_version": "f5-pencils-1", "kind": kind, "id": aid, "name": nm,
                              "observed": {"buildings": b, "homes": h, "places_with_any": anyn, "places_total": tot, "covered": tot > 0,
                                           "source": f"pencils/{kind}/{aid}.json#/observed: {SRC}{note}"}}
        if office:
            areas[(kind, aid)]["observed"]["office_note"] = office
    for m in munis:
        office = None
        if m in by_office:
            u = unin[m[:5]]
            note = ("; reported by the county permit office (no municipal row), which reported no building with 2 to 4 homes" if u["b"] == 0 else
                    f"; reported by the county permit office within its county total ({u['b']} buildings), not by municipality")
            # D-401: counted only inside the county office's total: the screen shows the office note, never a zero
            office = "Reported by the county permit office (no municipal row), which reported no building with two to four homes in 2021 to 2025"
            if u["b"] > 0:
                office = f"Counted in the county permit office's total for {county_names[m[:5]]} ({u['b']} buildings with two to four homes, 2021 to 2025), not by municipality"
        else:
            note = "" if covered[m] else f"; {NOT_COVERED}"
        put("municipality", m, munis[m], part[m][0], part[m][1], int(anyb[m]), int(covered[m]), note, office)
    counties = sorted({m[:5] for m in munis})
    for c in counties:
        ms = [m for m in munis if m[:5] == c]
        u = unin.get(c, {"b": 0, "h": 0})
        served = sum(1 for m in by_office if m[:5] == c)
        note = (f"; {served} municipalities reported by the county permit office ({u['b']} buildings, {u['h']} homes, included here)" if served
                else f"; includes {u['b']} buildings reported by the county permit office" if u["b"] else "")
        # D-401: the office note on screen for a county whose municipalities the county permit office reports
        cnote = (f"{served} municipalities are reported by the county permit office, not by municipality ({u['b']} buildings with two to four homes, 2021 to 2025, included here)" if served else None)
        put("county", c, county_names[c], sum(part[m][0] for m in ms) + u["b"], sum(part[m][1] for m in ms) + u["h"],
            sum(anyb[m] for m in ms), sum(covered[m] for m in ms), note, cnote)
    for kind in ("house", "senate"):
        tot = defaultdict(lambda: [0, 0])
        members = defaultdict(set)
        for m in munis:
            sh = {d: float(x) for (k, d), x in hu.get(m, {}).items() if k == kind and x > 0}
            for d in sh:
                members[d].add(m)
            if part[m][0]:
                for d, (b, h) in share_pair(part[m][0], part[m][1], sh).items():
                    tot[d][0] += b
                    tot[d][1] += h
        for c, u in unin.items():
            if u["b"]:
                served = [m for m in by_office if m[:5] == c]  # shared by the housing units of the municipalities the office serves
                sh = defaultdict(float)
                for m in served:
                    for (k, d), x in hu.get(m, {}).items():
                        if k == kind and x > 0:
                            sh[d] += x
                if not sh:
                    sh = {d: float(x) for (k, d), x in chu[c].items() if k == kind and x > 0}
                for d, (b, h) in share_pair(u["b"], u["h"], sh).items():
                    tot[d][0] += b
                    tot[d][1] += h
        for d, dname in districts[kind]:
            nserved = sum(1 for m in members[d] if m in by_office)
            dnote = (f"{nserved} municipalities here are reported by a county permit office, not by municipality; the office's total is shared by 2020 housing units" if nserved else None)
            put(kind, d, dname, tot[d][0], tot[d][1],
                sum(anyb[m] for m in members[d]), sum(covered[m] for m in members[d] if covered[m]),
                f"; {DISTRICT_NOTE}; county permit office totals shared by the 2020 block housing units of the municipalities they serve", dnote)
    ub = sum(u["b"] for u in unin.values())
    uh = sum(u["h"] for u in unin.values())
    put("state", st, st_name, sum(p[0] for p in part.values()) + ub, sum(p[1] for p in part.values()) + uh,
        sum(anyb.values()), sum(covered.values()))
    info = {"covered": covered, "unincorporated": unin, "stats": stats, "counties": counties, "by_office": by_office, "state": st, "districts": districts}
    return areas, info


def check(areas: dict, info: dict, county_table: dict[str, tuple[int, int]]) -> list[str]:
    """The asserted checks of the module docstring; returns the problems (empty: all hold)."""
    st = areas[("state", info.get("state", "42"))]["observed"]
    probs = [f"county {c}: {areas[('county', c)]['observed']['buildings']}/{areas[('county', c)]['observed']['homes']} vs BPS county {county_table.get(c)}"
             for c in info["counties"] if (areas[("county", c)]["observed"]["buildings"], areas[("county", c)]["observed"]["homes"]) != tuple(county_table.get(c, (0, 0)))]
    if (st["buildings"], st["homes"]) != (sum(v[0] for v in county_table.values()), sum(v[1] for v in county_table.values())):
        probs.append(f"state {st['buildings']}/{st['homes']} vs the BPS county table")
    for kind in ("house", "senate"):
        # base districts only (New Hampshire's floterial House districts overlap them and are left out of the sum)
        s = [sum(areas[(kind, d)]["observed"][k] for d, _ in info.get("districts", PA_DISTRICTS)[kind]) for k in ("buildings", "homes")]
        if s != [st["buildings"], st["homes"]]:
            probs.append(f"{kind} districts add to {s}, state {st['buildings']}/{st['homes']}")
    for (kind, aid), a in areas.items():
        o = a["observed"]
        if not (2 * o["buildings"] <= o["homes"] <= 4 * o["buildings"]):
            probs.append(f"{kind} {aid}: impossible pair {o['buildings']}/{o['homes']}")
    if info["stats"]["unlinked"]:
        probs.append(f"rows with permits left unlinked: {info['stats']['unlinked']}")
    return probs


def write_observed_bundles(dest: Path = PENCILS_DIR) -> dict:
    """Write pencils/index.json and pencils/<kind>/<id>.json for every area, after the checks hold."""
    import polars as pl
    from pipeline.parta.blocks import rows as pl_blocks
    from pipeline.sealed import read_county_permits
    places = ROOT / "app/public/bundles/pa/places"
    munis = {f.stem: json.loads(f.read_text())["geo"]["name"] for f in (places / "municipality").glob("*.json")}
    cnames = {f.stem: json.loads(f.read_text())["geo"]["name"] for f in (places / "county").glob("*.json")}
    asg = pl.read_parquet(ROOT / "data/processed/districts/sld_block_assignment.parquet", columns=["block", "state_fips", "sldl_district", "sldu_district"]).filter(pl.col("state_fips") == "42")
    dist = {b: (l, u) for b, l, u in asg.select("block", "sldl_district", "sldu_district").iter_rows()}
    hu: dict = defaultdict(lambda: defaultdict(int))
    chu: dict = defaultdict(lambda: defaultdict(int))
    muni_hu: dict = defaultdict(int)
    for b in pl_blocks():
        l, u = dist[b["block"]]
        for key in (("house", l), ("senate", u)):
            hu[b["cousub"]][key] += b["hu"]
            chu[b["county"]][key] += b["hu"]
        muni_hu[b["cousub"]] += b["hu"]
    areas, info = build_areas(bps_rows(), munis, cnames, muni_hu, hu, chu)
    cp = read_county_permits().filter((pl.col("state_fips") == "42") & pl.col("year").is_between(OBS_YEARS[0], OBS_YEARS[-1]))
    ct = {g: (int(b), int(h)) for g, b, h in cp.group_by("geoid").agg((pl.col("bldgs_2") + pl.col("bldgs_34")).sum(), (pl.col("units_2") + pl.col("units_34")).sum()).iter_rows()}
    if probs := check(areas, info, ct):
        raise SystemExit("pencils observed measure: checks failed:\n  " + "\n  ".join(probs[:20]))
    index = {"schema_version": "f5-pencils-1", "fixture": False, "status": "not_passed", "registration": "E-193", "tranche": None, "pass_record": None,
             "observed": {"label": OBS_LABEL, "first_year": OBS_YEARS[0], "last_year": OBS_YEARS[-1],
                          "source": f"pencils/index.json#/observed: {SRC}; districts: {DISTRICT_NOTE}; county permit office rows credited to the county; built by pipeline/pencils_observed.py"}}
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    for (kind, aid), rec in areas.items():
        (dest / kind).mkdir(exist_ok=True)
        (dest / kind / f"{aid}.json").write_text(json.dumps(rec, indent=1) + "\n")
    st = areas[("state", "42")]["observed"]
    summary = {"years": list(OBS_YEARS), "state": st, "areas": {k: sum(1 for a in areas if a[0] == k) for k in ("state", "county", "house", "senate", "municipality")},
               "municipalities_not_covered": sorted(m for m, c in info["covered"].items() if not c),
               "county_office_rows": {c: {"buildings": u["b"], "homes": u["h"], "rows": u["rows"], "names": sorted(u["names"]),
                                          "municipalities_served": sum(1 for m in info["by_office"] if m[:5] == c)} for c, u in sorted(info["unincorporated"].items())},
               "link_stats": {k: v for k, v in info["stats"].items() if k != "unlinked"},
               "checks": "asserted: every county equals the BPS county table 2021 to 2025; the state equals its sum; House and Senate districts add to the state; every area 2b <= homes <= 4b; no row with permits unlinked"}
    (ROOT / "validation/builder_econ/e193/observed_measure_pa.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


# ------------------------------------------------------------------------------------------------- New Hampshire
NH_COUNTIES = ("Belknap", "Carroll", "Cheshire", "Coos", "Grafton", "Hillsborough", "Merrimack", "Rockingham", "Strafford", "Sullivan")
NH_RSA = ROOT / "data/raw/nh_house_districts/662-5.htm"  # RSA 662:5 as read from gc.nh.gov through the guard
NH_PENCILS_DIR = ROOT / "app/public/bundles/nh/pencils"
FLOTERIAL_NOTE = ("Floterial House districts overlap base districts: a town's permits count in its base district and also "
                  "in its floterial district, so floterial districts are not added into any total across districts.")


def nh_rsa_districts(text: str, names: set[str]) -> dict[tuple[str, int], tuple[frozenset, int]]:
    """RSA 662:5 read into {(county, district number): (its towns and wards, seats)}. A town is matched against the
    2020 county subdivision names (longest name first); a ward is "<city> Ward <n>"."""
    import html as _html
    nz = lambda x: x.replace("&", "and").replace("'", "")  # noqa: E731 ("Dix's Grant" is "Dixs grant" in the 2020 names)
    t = nz(re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", text))))
    out: dict = {}
    by_len = sorted({nz(n) for n in names}, key=lambda x: -len(x))
    for ci, cty in enumerate(NH_COUNTIES):
        start = t.find(f"{cty} County District No.")
        end = t.find(f"{NH_COUNTIES[ci + 1]} County District No.") if ci + 1 < len(NH_COUNTIES) else len(t)
        sec = t[start:end]
        for m in re.finditer(r"District No\. (\d+) (.*?) (\d+)(?= District No\.| [IVX]+\. | Source\.|$)", sec):
            n, body, seats = int(m.group(1)), m.group(2), int(m.group(3))
            members, rest = [], body
            while rest:
                rest = rest.strip()
                hit = next((nm for nm in by_len if rest.lower().startswith(nm.lower()) and (len(rest) == len(nm) or rest[len(nm)] == " ")), None)
                w = re.match(re.escape(hit) + r" Ward (\d+)", rest) if hit else None  # a ward of a city: "Keene Ward 1"
                if w:
                    members.append(f"{hit} Ward {w.group(1)}")
                    rest = rest[len(w.group(0)):]
                elif hit:
                    members.append(hit)
                    rest = rest[len(hit):]
                else:
                    raise SystemExit(f"RSA 662:5 {cty} {n}: cannot read {rest[:60]!r}")
            out[(cty, n)] = (frozenset(members), seats)
    return out


def nh_floterials(rsa: dict, base_codes: dict[tuple[str, int], str], floterial_keys: list[tuple[str, int]]) -> dict[tuple[str, int], list[str]]:
    """Each floterial district's base districts: those of its county whose towns and wards all lie in it; they must
    cover it exactly (checked)."""
    out = {}
    for key in floterial_keys:
        fset = rsa[key][0]
        bases = [k for k in base_codes if k[0] == key[0] and rsa[k][0] <= fset]
        cover = frozenset().union(*(rsa[k][0] for k in bases)) if bases else frozenset()
        if cover != fset:
            raise SystemExit(f"floterial {key}: its base districts cover {sorted(cover)}, not {sorted(fset)}")
        out[key] = sorted(base_codes[k] for k in bases)
    return out


def write_observed_bundles_nh(dest: Path = NH_PENCILS_DIR) -> dict:
    """New Hampshire's observed measure (coordinator, after D-402): state, counties, towns, the 164 base House districts,
    the 39 floterial House districts (each the sum of the base districts it overlays; never added into a total) and the
    24 Senate districts; town to district by 2020 block housing units; the county-table check."""
    import polars as pl
    import yaml
    from pipeline.parta.blocks import rows as pl_blocks
    from pipeline.sealed import read_county_permits
    st = "33"
    plz = ROOT / "data/raw/census_pl_occupancy/nh2020.pl.zip"
    import io as _io
    import zipfile as _zip
    munis, cnames = {}, {}
    with _zip.ZipFile(plz) as z, _io.TextIOWrapper(z.open("nhgeo2020.pl"), encoding="latin-1", newline="") as f:
        for line in f:
            p = line.rstrip("\r\n").split("|")
            if p[2] == "060":
                munis[p[9]] = p[87]
            elif p[2] == "050":
                cnames[p[9]] = p[87]
    asg = pl.read_parquet(ROOT / "data/processed/districts/sld_block_assignment.parquet", columns=["block", "state_fips", "sldl_district", "sldu_district"]).filter(pl.col("state_fips") == st)
    dist = {b: (l, u) for b, l, u in asg.select("block", "sldl_district", "sldu_district").iter_rows()}
    hu: dict = defaultdict(lambda: defaultdict(int))
    chu: dict = defaultdict(lambda: defaultdict(int))
    muni_hu: dict = defaultdict(int)
    for b in pl_blocks(plz, st, "nh"):
        l, u = dist[b["block"]]
        for key in (("house", l), ("senate", u)):
            hu[b["cousub"]][key] += b["hu"]
            chu[b["county"]][key] += b["hu"]
        muni_hu[b["cousub"]] += b["hu"]
    # D-424: the district list from districts.app_shapes' output, which the NH district bundle copies (not the bundle)
    nd = json.loads((ROOT / "outputs/app-districts/nh/districts.json").read_text())
    districts = {"house": [(x["district"], x["name"]) for x in nd if x["chamber"] == "house"],
                 "senate": [(x["district"], x["name"]) for x in nd if x["chamber"] == "senate"]}
    areas, info = build_areas(bps_rows(st=st), munis, cnames, muni_hu, hu, chu, st=st, st_name="New Hampshire", districts=districts)
    # floterial House districts from RSA 662:5 (districts/seats.yaml lists which are floterial)
    seats = yaml.safe_load((ROOT / "districts/seats.yaml").read_text())["states"]["33"]["sldl"]
    flot = [(k.split("|")[0], int(k.split("|")[1])) for k in seats["floterial_districts"]]
    base_codes = {}
    for code, name in districts["house"]:
        m = re.match(r"State House District (\w+) (\d+)$", name)
        base_codes[(m.group(1), int(m.group(2)))] = code
    names = {re.sub(r" (town|city|township)$", "", v, flags=re.I) for v in munis.values()}
    names |= {"Wentworth's Location"}  # RSA 662:5 spelling of the 2020 "Wentworth location"
    # RSA 662:5 abbreviates the compass word in some names ("E. Kingston", "S. Hampton")
    names |= {re.sub(r"^(East|West|North|South) ", lambda m: m.group(1)[0] + ". ", n) for n in names if re.match(r"(East|West|North|South) ", n)}
    names |= {n.title() for n in names}
    if not NH_RSA.is_file():  # fetched through the guard (source nh_house_districts)
        from pipeline import bandwidth, http
        with bandwidth.source("nh_house_districts"):
            http.download("https://gc.nh.gov/rsa/html/LXIII/662/662-5.htm", NH_RSA, timeout_s=60)
    rsa = nh_rsa_districts(NH_RSA.read_text(errors="replace"), names)
    fl = nh_floterials(rsa, base_codes, flot)
    for key, bases in fl.items():
        code = f"{NH_COUNTIES.index(key[0])}{key[1]:02d}"
        if any(c == code for c, _ in districts["house"]):
            raise SystemExit(f"floterial {key}: code {code} is a base district")
        obs = [areas[("house", c)]["observed"] for c in bases]
        b, h = sum(o["buildings"] for o in obs), sum(o["homes"] for o in obs)
        areas[("house", code)] = {"schema_version": "f5-pencils-1", "kind": "house", "id": code, "name": f"State House District {key[0]} {key[1]:02d} (floterial)", "floterial": True,
                                  "observed": {"buildings": b, "homes": h, "places_with_any": sum(o["places_with_any"] for o in obs), "places_total": sum(o["places_total"] for o in obs),
                                               "covered": any(o["covered"] for o in obs), "office_note": FLOTERIAL_NOTE,
                                               "source": f"pencils/house/{code}.json#/observed: {SRC}; the sum of base districts {', '.join(bases)} (RSA 662:5; {DISTRICT_NOTE})"}}
    cp = read_county_permits().filter((pl.col("state_fips") == st) & pl.col("year").is_between(OBS_YEARS[0], OBS_YEARS[-1]))
    ct = {g: (int(b), int(h)) for g, b, h in cp.group_by("geoid").agg((pl.col("bldgs_2") + pl.col("bldgs_34")).sum(), (pl.col("units_2") + pl.col("units_34")).sum()).iter_rows()}
    if probs := check(areas, info, ct):
        raise SystemExit("pencils observed measure (New Hampshire): checks failed:\n  " + "\n  ".join(probs[:20]))
    index = {"schema_version": "f5-pencils-1", "fixture": False, "status": "not_passed", "registration": "E-193", "tranche": None, "pass_record": None,
             "observed": {"label": OBS_LABEL, "first_year": OBS_YEARS[0], "last_year": OBS_YEARS[-1], "floterial_note": FLOTERIAL_NOTE,
                          "source": f"pencils/index.json#/observed: {SRC}; districts: {DISTRICT_NOTE}; floterial House districts are the sum of the base districts they overlay (RSA 662:5) and are not added into totals; built by pipeline/pencils_observed.py --state 33"}}
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    for (kind, aid), rec in areas.items():
        (dest / kind).mkdir(exist_ok=True)
        (dest / kind / f"{aid}.json").write_text(json.dumps(rec, indent=1) + "\n")
    s = areas[("state", st)]["observed"]
    summary = {"years": list(OBS_YEARS), "state": s, "areas": {k: sum(1 for a in areas if a[0] == k) for k in ("state", "county", "house", "senate", "municipality")},
               "floterial_districts": {f"{k[0]} {k[1]}": v for k, v in fl.items()},
               "municipalities_not_covered": sorted(m for m, c in info["covered"].items() if not c),
               "link_stats": {k: v for k, v in info["stats"].items() if k != "unlinked"},
               "checks": "asserted: every county equals the BPS county table 2021 to 2025; the state equals its sum; base House districts and Senate districts add to the state (floterial districts left out); every area 2b <= homes <= 4b; no row with permits unlinked; every floterial district is covered exactly by its base districts"}
    (ROOT / "validation/builder_econ/e193/observed_measure_nh.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


if __name__ == "__main__":
    import sys
    s = write_observed_bundles_nh() if "--state" in sys.argv and sys.argv[sys.argv.index("--state") + 1] == "33" else write_observed_bundles()
    print(json.dumps({k: v for k, v in s.items() if k != "municipalities_not_covered"}, indent=1), len(s["municipalities_not_covered"]), "not covered")
