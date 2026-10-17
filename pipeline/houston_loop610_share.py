"""Houston homes inside and outside Loop 610, 2010 Census (D-098, E-071): evidence for the Houston retrocast's eligible share.

What:   From the 2010 Census Redistricting Data (PL 94-171) for Texas: (1) Houston city's housing units by county part
        (summary level 155: Harris, Fort Bend, Montgomery), for the case's single-county note; (2) housing units in
        Houston's blocks (summary level 750, place 35000) whose internal point lies inside an approximate Loop 610
        polygon drawn from the freeway's interchanges (LOOP_610 below; a judgment, not a surveyed boundary).
Why:    The case's ls_place_eligible_share starts from the share of the city's homes outside the Loop (the area the 2013
        ordinance newly opened to small lots); 2010 Census counts were public in 2011, before the 2013-04-23 cutoff.
Input:  https://www2.census.gov/census_2010/01-Redistricting_File--PL_94-171/Texas/tx2010.pl.zip (public domain),
        downloaded to data/raw_asof/houston_pl2010/ (not in the repo).
Output: validation/retrocasts/houston_lot_size_2013/loop610_share.json
Usage:  uv run python -m pipeline.houston_loop610_share
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
URL = "https://www2.census.gov/census_2010/01-Redistricting_File--PL_94-171/Texas/tx2010.pl.zip"
RAW = ROOT / "data/raw_asof/houston_pl2010"
OUT = ROOT / "validation/retrocasts/houston_lot_size_2013/loop610_share.json"
# (lat, lon) vertices, clockwise from the north-west corner: West Loop at US 290 and at US 59, the south-west corner
# near Bellaire, South Loop at Kirby, SH 288 and I-45, East Loop at Telephone Rd, the Ship Channel bridge and I-10 East,
# North Loop near US 59 and I-45. Read from maps by hand: about ±0.005° (a few hundred metres).
LOOP_610 = [(29.8085, -95.4545), (29.7335, -95.4560), (29.7000, -95.4520), (29.6800, -95.4270), (29.6815, -95.3855),
            (29.6935, -95.3020), (29.7150, -95.2780), (29.7340, -95.2650), (29.7740, -95.2630), (29.8060, -95.2780),
            (29.8100, -95.3740)]
H001001 = 149  # 0-based field of total housing units in the PL part-2 file (5 header fields + P3 (71) + P4 (73))


def inside(lat: float, lon: float, poly: list[tuple[float, float]] = LOOP_610) -> bool:
    """Even-odd ray test in degrees (fine at this scale)."""
    c = False
    for i in range(len(poly)):
        (y1, x1), (y2, x2) = poly[i], poly[(i + 1) % len(poly)]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            c = not c
    return c


def main() -> int:
    zpath = RAW / "tx2010.pl.zip"
    rec = {"url": URL, "sha256": sha256_of(zpath)} if zpath.exists() else download(URL, zpath)
    parts, blocks = {}, {}
    with zipfile.ZipFile(zpath) as z:
        with z.open("txgeo2010.pl") as f:
            for raw in f:
                line = raw.decode("latin-1")
                if line[45:50] != "35000" or line[11:13] != "00":
                    continue
                if line[8:11] == "155":
                    parts[line[18:25]] = line[29:32]
                elif line[8:11] == "750":
                    blocks[line[18:25]] = (float(line[336:347]), float(line[347:359]))
        by_county: dict[str, int] = {}
        total = inside_n = 0
        with z.open("tx000022010.pl") as f:
            for raw in f:
                r = raw.decode("latin-1").split(",")
                if r[4] in parts:
                    by_county[parts[r[4]]] = int(r[H001001])
                elif r[4] in blocks:
                    h = int(r[H001001])
                    total += h
                    inside_n += h if inside(*blocks[r[4]]) else 0
    res = {"source": rec["url"], "sha256": rec["sha256"],
           "houston_housing_units_by_county_part": {f"48{k}": v for k, v in sorted(by_county.items())},
           "houston_housing_units_blocks": total, "inside_loop_610": inside_n, "outside_loop_610": total - inside_n,
           "share_outside": round((total - inside_n) / total, 4), "polygon": LOOP_610,
           "note": "All housing units, not single-family lots; the polygon is an approximation (judgment). Used as one input to ls_place_eligible_share (overlay.yaml)."}
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "polygon"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
