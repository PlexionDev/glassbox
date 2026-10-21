"""County successor crosswalk for permit series broken by county changes (D-239; Paul 2026-10-20).

What:   For a state whose county codes changed (Alaska: Skagway-Hoonah-Angoon 2007, Wrangell-Petersburg and Prince of
        Wales-Outer Ketchikan 2008, Wade Hampton renamed Kusilvak 2015, Valdez-Cordova split 2019), the share of each
        old county's homes now in each current county, from the Census Bureau's official tract relationship files:
          2000 -> 2010: trf_txt/<st><fips>trf.txt, housing units in each tract part (HUPT, 2010 Census);
          2010 -> 2020: rel2020/tract/tab20_tract20_tract10_st<fips>.txt (land area of each part), weighted by the
                        2020 tract's ACS 2020-2024 housing units (data/processed/tract_housing.parquet) x the part's share
                        of the 2020 tract's land.
        The two steps are chained, so a 2000 code maps to current (2020) counties. Only old codes that are no longer
        current counties are listed; parts under 1% of an old county's homes (slivers of the area weighting) are dropped
        and the rest renormalised.
Use:    cli/run.ts maps a permit row of an old code to the current counties by these shares, for years in which the
        current county has no row of its own (a series is never double counted).
Why:    A county with a missing year is dropped from the baseline (model/src/baseline.ts alignCounties); without the
        crosswalk Alaska lost every area that changed code. Connecticut needs none: the BPS table is already on the
        planning regions for every year (pipeline/sources.yaml census_bps).
Output: validation/county_successors.json (committed; small).
Usage:  uv run python -m pipeline.county_successors [--states 02]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

import polars as pl

from pipeline.http import download, sha256_of

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/county_successors.json"
RAW = ROOT / "data/raw/census_county_successors"
STATE_ABBR = {"02": "ak"}
URL_00_10 = "https://www2.census.gov/geo/docs/maps-data/data/rel/trf_txt/{abbr}{st}trf.txt"
URL_10_20 = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/tract/tab20_tract20_tract10_st{st}.txt"


def weights_00_10(path: Path) -> dict[str, dict[str, float]]:
    """old 2000 county -> 2010 county -> housing units (2010 Census, HUPT)."""
    hu: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in csv.reader(io.StringIO(path.read_text(encoding="latin-1"))):
        if len(r) < 28:
            continue
        hu[r[0] + r[1]][r[9] + r[10]] += float(r[27] or 0)
    return hu


def weights_10_20(path: Path, tract_hu: dict[str, float]) -> dict[str, dict[str, float]]:
    """2010 county -> 2020 county -> ACS housing units, by each part's share of its 2020 tract's land."""
    rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8-sig")), delimiter="|"))
    hu: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        t20, t10 = r["GEOID_TRACT_20"], r["GEOID_TRACT_10"]
        land20 = float(r["AREALAND_TRACT_20"] or 0)
        part = float(r["AREALAND_PART"] or 0)
        share = part / land20 if land20 > 0 else 0.0
        hu[t10[:5]][t20[:5]] += share * tract_hu.get(t20, 0.0)
    return hu


def normalise(m: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    out = {}
    for old, row in m.items():
        tot = sum(row.values())
        if tot > 0:
            out[old] = {new: v / tot for new, v in row.items() if v > 0}
    return out


def build(states: list[str]) -> dict:
    RAW.mkdir(parents=True, exist_ok=True)
    tracts = pl.read_parquet(ROOT / "data/processed/tract_housing.parquet", columns=["tract", "housing_units"])
    tract_hu = dict(zip(tracts["tract"], tracts["housing_units"].fill_null(0.0)))
    out: dict = {"decision": "D-239", "built": date.today().isoformat(), "method": __doc__.split("Use:")[0].strip(), "states": {}}
    for st in states:
        f1, f2 = RAW / f"{STATE_ABBR[st]}{st}trf.txt", RAW / f"tab20_tract20_tract10_st{st}.txt"
        download(URL_00_10.format(abbr=STATE_ABBR[st], st=st), f1)
        download(URL_10_20.format(st=st), f2)
        a = normalise(weights_00_10(f1))
        b = normalise(weights_10_20(f2, tract_hu))
        current = {g for row in b.values() for g in row}
        chained: dict[str, dict[str, float]] = {}
        for old, row in a.items():  # 2000 -> 2010 -> 2020
            m: dict[str, float] = defaultdict(float)
            for mid, w in row.items():
                for new, w2 in (b.get(mid) or {mid: 1.0}).items():
                    m[new] += w * w2
            chained[old] = dict(m)
        for old, row in b.items():
            chained.setdefault(old, row)
        # Only codes that are no longer current counties are remapped (a current county keeps its own series even if its
        # boundary moved); parts under 1% of an old county's homes are boundary slivers of the area weighting, dropped.
        changed = {}
        for old, row in sorted(chained.items()):
            if old in current:
                continue
            keep = {k: v for k, v in row.items() if v >= 0.01}
            tot = sum(keep.values())
            changed[old] = {k: round(v / tot, 6) for k, v in sorted(keep.items())}
        out["states"][st] = {"successors": changed,
                             "sources": [{"url": URL_00_10.format(abbr=STATE_ABBR[st], st=st), "sha256": sha256_of(f1), "bytes": f1.stat().st_size},
                                         {"url": URL_10_20.format(st=st), "sha256": sha256_of(f2), "bytes": f2.stat().st_size}],
                             "weights": "2000->2010: HUPT (2010 Census housing units in each tract part); 2010->2020: ACS 2020-2024 housing units of the 2020 tract x the part's share of its land"}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", default="02")
    args = ap.parse_args()
    rep = build(args.states.split(","))
    OUT.write_text(json.dumps(rep, indent=1) + "\n")
    for st, s in rep["states"].items():
        print(st, json.dumps(s["successors"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
