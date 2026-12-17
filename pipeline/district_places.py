"""Town and county search for "Find a district" in every state and DC (search lane, judging panel round 5).

What:   For every state and DC except Pennsylvania (which keeps its richer municipal index, bundles/pa/funnel_geo) and
        Montana (held back), writes app/public/bundles/<st>/places.json: each county, Census place (city, town,
        village, borough, census-designated place) and governing county subdivision (township or New England town),
        with the House and Senate districts that hold its residents.
Why:    The front door's district search matched only district numbers outside Pennsylvania: "Columbus" and
        "Cuyahoga" found nothing in Ohio. Constituents name towns, not district numbers.
Input:  data/raw/census_pl_occupancy/<st>2020.pl.zip (Census 2020 Redistricting Data, PL 94-171, already fetched for
        the occupancy table; the same files districts.build reads): names of counties (summary level 050), county
        subdivisions (060) and places (160), and every block's county, county subdivision, place and population (750).
        data/processed/districts/sld_block_assignment.parquet (make districts): each 2020 block's House (SLDL) and
        Senate (SLDU) district from the Census block equivalency files of the 2026 plans.
Method: A place, county subdivision or county lists every district that holds at least one of its 2020 residents
        (blocks with no residents count only when the area has none). Its county is the one holding most of its
        residents. County subdivisions are kept only where they are governing towns or townships (Census class codes
        T1 to T9); statistical divisions (CCDs) are left out. A subdivision with the same name and districts as a place
        is dropped as a duplicate. Unassigned water areas (district ZZZ) are left out.
Output: app/public/bundles/<st>/places.json (schema glassbox-places/1), small: names, county ids and district codes
        only, as rows (see "columns"; districts by position in the file's house and senate lists), places ordered by
        2020 population, largest first.
Usage:  uv run --frozen python -m pipeline.district_places [--states OH DC ...]   (make district-places)
Source: U.S. Census Bureau (public domain, 17 U.S.C. 105). No fetch: both inputs are already on disk.
"""

from __future__ import annotations

import argparse
import io
import json
import zipfile
from collections import defaultdict
from pathlib import Path

import polars as pl
import re

import yaml

from districts.build import STATES

ROOT = Path(__file__).resolve().parent.parent
PL_DIR = ROOT / "data/raw/census_pl_occupancy"
BLOCKS = ROOT / "data/processed/districts/sld_block_assignment.parquet"
OUT = ROOT / "app/public/bundles"
SCHEMA = "glassbox-places/1"
SKIP = {"42": "Pennsylvania keeps its municipal index (bundles/pa/funnel_geo/index.json)", "30": "Montana is held back"}
UNASSIGNED = "ZZZ"
RULES = ROOT / "tools/rules/config.yaml"
COLUMNS = {"counties": ["county id", "name", "House districts", "Senate districts"],
           "places": ["name", "county id (the county holding most of its residents)", "House districts", "Senate districts"],
           "districts": "positions in the house and senate lists, space-separated"}
# PL 94-171 2020 geographic header positions
G_SUMLEV, G_COUNTY, G_COUSUB, G_COUSUBCC, G_PLACE, G_BLOCKID, G_NAME, G_POP = 2, 14, 17, 18, 29, 9, 87, 90
SOURCE = ("Census 2020 Redistricting Data (PL 94-171): place, town and county names and each block's population; "
          "Census block equivalency files for the 2026 House and Senate plans (make districts). A place lists every "
          "district holding at least one of its residents.")


def _sorted(xs) -> list[str]:
    return sorted(set(xs), key=lambda s: (len(s), s))


def read_pl(st: str) -> tuple[pl.DataFrame, dict[str, str], dict[str, tuple[str, str]], dict[str, str]]:
    """Blocks (block, county, cousub, place, pop) and the names of counties, county subdivisions (with class) and places."""
    usps = STATES[st][0].lower()
    counties: dict[str, str] = {}
    cousubs: dict[str, tuple[str, str]] = {}
    places: dict[str, str] = {}
    cols: dict[str, list] = {"block": [], "county": [], "cousub": [], "place": [], "pop": []}
    with zipfile.ZipFile(PL_DIR / f"{usps}2020.pl.zip") as z, io.TextIOWrapper(z.open(f"{usps}geo2020.pl"), encoding="latin-1", newline="") as f:
        for line in f:
            p = line.rstrip("\r\n").split("|")
            lev = p[G_SUMLEV]
            if lev == "750":
                cols["block"].append(p[G_BLOCKID])
                cols["county"].append(st + p[G_COUNTY])
                cols["cousub"].append(st + p[G_COUNTY] + p[G_COUSUB])
                cols["place"].append(st + p[G_PLACE])
                cols["pop"].append(int(p[G_POP]))
            elif lev == "050":
                counties[st + p[G_COUNTY]] = p[G_NAME]
            elif lev == "060":
                cousubs[st + p[G_COUNTY] + p[G_COUSUB]] = (p[G_NAME], p[G_COUSUBCC])
            elif lev == "160":
                places[st + p[G_PLACE]] = p[G_NAME]
    return pl.DataFrame(cols), counties, cousubs, places


def areas(df: pl.DataFrame, key: str) -> dict[str, dict]:
    """Per area: districts (House, Senate) holding its residents, its main county and its population."""
    out: dict[str, dict] = {}
    for k, g in df.group_by(key):
        k = k[0]
        live = g.filter(pl.col("pop") > 0)
        use = live if live.height else g
        house = [d for d in use["sldl_district"].drop_nulls().unique().to_list() if d != UNASSIGNED]
        senate = [d for d in use["sldu_district"].drop_nulls().unique().to_list() if d != UNASSIGNED]
        main = g.group_by("county").agg(pl.col("pop").sum()).sort(["pop", "county"], descending=[True, False])["county"][0]
        out[k] = {"house": _sorted(house), "senate": _sorted(senate), "county": main, "pop": int(g["pop"].sum())}
    return out


def gate_words() -> re.Pattern:
    """The Rules Gate's restricted-source and banned-copy patterns (tools/rules/config.yaml, read only). A handful of real
    place names match them; those places are left out of the index rather than the gate's lists being changed, and the
    file counts them (left_out_by_word_rules)."""
    cfg = yaml.safe_load(RULES.read_text())
    pats = [r["pattern"] for r in cfg.get("restricted_patterns", [])] + list(cfg.get("banned_copy_patterns", []))
    # The neutrality rule (D-228) bars party names from every generated file, so a place named after a party
    # (Indiana's Democrat and Republican townships, Republican City in Nebraska) is left out the same way.
    pats.append(r"\b(?:Democrat\w*|Republican\w*|GOP|Independent Party)\b")
    return re.compile("|".join(f"(?:{p})" for p in pats), re.I)


def build_state(st: str, blocks: pl.DataFrame) -> dict:
    usps, _ = STATES[st]
    df, cnames, cousubs, pnames = read_pl(st)
    sld = blocks.filter(pl.col("state_fips") == st).select("block", "sldl_district", "sldu_district")
    df = df.join(sld, on="block", how="left")
    missing = df["sldu_district"].null_count()
    if missing:
        raise ValueError(f"{usps}: {missing} PL blocks have no district assignment")
    by_county = areas(df, "county")
    for c, a in by_county.items():
        a["name"] = cnames[c]
    counties_raw = sorted(by_county.items())
    out_places: list[dict] = []
    seen: set[tuple] = set()
    by_place = areas(df.filter(pl.col("place") != st + "99999"), "place")
    for pid, a in by_place.items():
        if pid not in pnames:
            continue
        rec = {"id": pid, "name": pnames[pid], "county": a["county"], "house": a["house"], "senate": a["senate"], "pop": a["pop"]}
        out_places.append(rec)
        seen.add((pnames[pid].rsplit(" ", 1)[0].lower(), tuple(a["house"]), tuple(a["senate"])))
    by_cousub = areas(df, "cousub")
    for cid, a in by_cousub.items():
        name, cls = cousubs.get(cid, ("", ""))
        if not name or not cls.startswith("T") or cid.endswith("00000"):
            continue
        if (name.rsplit(" ", 1)[0].lower(), tuple(a["house"]), tuple(a["senate"])) in seen:
            continue
        out_places.append({"id": cid, "name": name, "county": cid[:5], "house": a["house"], "senate": a["senate"], "pop": a["pop"]})
    words = gate_words()
    kept = [r for r in out_places if not words.search(r["name"])]
    left_out = len(out_places) - len(kept)
    out_places = sorted(kept, key=lambda r: (-r["pop"], r["name"], r["id"]))
    return {"schema": SCHEMA, "state": STATES[st][1].replace("_", " "), "abbr": usps, "fips": st, "source": SOURCE,
            "columns": COLUMNS, "left_out_by_word_rules": left_out, **packed(counties_raw, out_places)}


def packed(counties: list[tuple[str, dict]], places: list[dict]) -> dict:
    """District codes listed once, each as an "id" field (so an id such as Vermont's R10 reads as an id, never as a
    rule code); counties and places refer to them by position, space-separated."""
    ids = {ch: _sorted({d for _, a in counties for d in a[ch]} | {d for r in places for d in r[ch]}) for ch in ("house", "senate")}
    pos = {ch: {d: i for i, d in enumerate(ids[ch])} for ch in ids}
    ref = lambda ch, ds: " ".join(str(pos[ch][d]) for d in ds)  # noqa: E731
    return {"house": [{"id": d} for d in ids["house"]], "senate": [{"id": d} for d in ids["senate"]],
            "counties": [[c, a["name"], ref("house", a["house"]), ref("senate", a["senate"])] for c, a in counties],
            "places": [[r["name"], r["county"], ref("house", r["house"]), ref("senate", r["senate"])] for r in places]}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--states", nargs="*", help="USPS codes (default: every state and DC but PA and MT)")
    a = ap.parse_args(argv)
    want = {s.upper() for s in a.states} if a.states else None
    fips = [st for st, (u, _) in STATES.items() if st not in SKIP and (want is None or u in want)]
    blocks = pl.read_parquet(BLOCKS, columns=["block", "state_fips", "sldl_district", "sldu_district"]).filter(pl.col("state_fips").is_in(fips))
    for st in fips:
        doc = build_state(st, blocks)
        dest = OUT / doc["abbr"].lower() / "places.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False) + "\n")
        print(f"{doc['abbr']}: {len(doc['counties'])} counties, {len(doc['places'])} places and towns, {dest.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
