"""House floor area and attached-home features for the ADU bills (D-440, E-199).

What:   From the American Housing Survey national public use files (2015, 2017, 2019, 2021, 2023; public domain;
        the same five files the Part A HOA step reads, pipeline/sources.yaml parta_ahs_puf), occupied one-family
        homes in the Middle Atlantic division, detached (BLD 02) and attached (BLD 03, rowhouses and twins), by AHS
        geography (Philadelphia metro 37980; other metros, which leave out Philadelphia and the New York metro 35620;
        not metro): weighted shares of
          - floor area in each AHS size band (UNITSIZE 1 to 9: under 500 sq ft ... 4,000 sq ft or more);
          - a basement under all or part of the house (FOUNDTYPE 1 or 2);
          - a garage or carport (GARAGE 1; the file does not separate carports, which cannot be converted, so the
            share runs high for garage conversions);
          - a lot of 1/8 acre (about 5,445 sq ft) or more (LOTSIZE 2 to 7),
        each with its replicate standard error (Fay's method, 160 replicates), pooled over the five files with each
        file's weights. Codes are read from the AHS 2023 value labels package (fetched through the source guard,
        SHA-256 recorded below). Pennsylvania counties map to the geographies by the 2013 delineation the AHS codes use
        (pipeline/parta/proxies.py county_geography). The national files carry no Pittsburgh metro code (none of the
        five has a 38300 row, though the 2023 value labels list it), so Pittsburgh-area counties take the other-metro
        shares, as do counties whose own geography has too few homes of a kind.
Why:    HB 2186 and SB 1346 let a municipality cap an ADU at half the house's floor area (limit 38), and HB 2186
        reaches rowhouse and twin lots; the model needs house sizes and what attached homes have room for.
Output: assumptions/adu_lot_stock.json (committed; shares only: no record is written). Run:
        uv run python -m pipeline.adu_lot_stock                  (the shares, from the local AHS files)
        uv run python -m pipeline.adu_lot_stock --fetch-labels   (network: the value labels package, source parta_ahs_puf)
"""

from __future__ import annotations

import csv
import glob
import json
import math
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
AHS_DIR = ROOT / "outputs/parta/ahs"  # git-ignored unzipped copies, shared with pipeline/parta/proxies.py
OUT = ROOT / "assumptions/adu_lot_stock.json"
YEARS = (2015, 2017, 2019, 2021, 2023)
FAY = 4 / 160
SIZE_BANDS = [[0, 500], [500, 750], [750, 1000], [1000, 1500], [1500, 2000], [2000, 2500], [2500, 3000], [3000, 4000], [4000, 6000]]
LABELS_URL = "https://www2.census.gov/programs-surveys/ahs/2023/AHS%202023%20Value%20Labels%20Package.zip"
LABELS_SHA256 = "03e0d170728d81ccd12c942985b6c809fbeae123096f2bbe23ab6d7f33ab217d"
GEOS = ("phl", "div_metro", "div_nonmetro")
KINDS = {"02": "detached", "03": "attached"}


def _csv(year: int) -> str:
    f = glob.glob(str(AHS_DIR / str(year) / "*.csv"))
    if not f:
        with zipfile.ZipFile(RAW / "parta_ahs_puf" / f"ahs{year}_national_flat_csv.zip") as z:
            z.extractall(AHS_DIR / str(year))
        f = glob.glob(str(AHS_DIR / str(year) / "*.csv"))
    return f[0]


def summarise() -> dict:
    import polars as pl

    rep = [f"REPWEIGHT{i}" for i in range(1, 161)]
    cols = ["DIVISION", "OMB13CBSA", "INTSTATUS", "BLD", "UNITSIZE", "FOUNDTYPE", "GARAGE", "LOTSIZE"]
    # Per (geography, kind, measure): n, total weight, weighted count, replicate totals.
    acc: dict[tuple[str, str, str], dict] = defaultdict(lambda: {"n": 0, "w": 0.0, "wy": 0.0, "rw": [0.0] * 160, "rwy": [0.0] * 160})
    years_seen: dict[str, list[int]] = defaultdict(list)

    def add(key, y, w, rws):
        a = acc[key]
        a["n"] += 1
        a["w"] += w
        a["wy"] += w * y
        for i in range(160):
            a["rw"][i] += rws[i]
            a["rwy"][i] += rws[i] * y

    for year in YEARS:
        df = (pl.scan_csv(_csv(year), infer_schema_length=0)
              .select([*cols, "WEIGHT", *rep])
              .with_columns([pl.col(c).str.strip_chars("'") for c in cols])
              .filter((pl.col("DIVISION") == "2") & (pl.col("INTSTATUS") == "1") & pl.col("BLD").is_in(list(KINDS)))
              .collect())
        for row in df.iter_rows(named=True):
            kind = KINDS[row["BLD"]]
            cbsa = row["OMB13CBSA"]
            # D-440 correction (E-199): "other metro" leaves out Philadelphia (its own geography) and the New York metro
            geos = ["phl"] if cbsa == "37980" else [] if cbsa == "35620" else ["div_nonmetro"] if cbsa == "99999" else ["div_metro"]
            if cbsa == "38300":
                raise ValueError("AHS row with the Pittsburgh metro code: add it as its own geography")
            for g in geos:
                if year not in years_seen[g]:
                    years_seen[g].append(year)
            w = float(row["WEIGHT"])
            rws = [float(row[r]) for r in rep]
            size, found, garage, lot = row["UNITSIZE"], row["FOUNDTYPE"], row["GARAGE"], row["LOTSIZE"]
            for g in geos:
                if size in {str(k) for k in range(1, 10)}:
                    for k in range(1, 10):
                        add((g, kind, f"size_{k}"), 1.0 if size == str(k) else 0.0, w, rws)
                if found in {"1", "2", "3", "4", "8"}:
                    add((g, kind, "basement"), 1.0 if found in {"1", "2"} else 0.0, w, rws)
                if garage in {"1", "2"}:
                    add((g, kind, "garage"), 1.0 if garage == "1" else 0.0, w, rws)
                if lot in {str(k) for k in range(1, 8)}:
                    add((g, kind, "lot_ge_eighth_acre"), 0.0 if lot == "1" else 1.0, w, rws)

    def share(key):
        a = acc[key]
        s = a["wy"] / a["w"]
        reps = [a["rwy"][i] / a["rw"][i] for i in range(160) if a["rw"][i] > 0]
        return {"n": a["n"], "share": round(s, 6), "se": round(math.sqrt(FAY * sum((r - s) ** 2 for r in reps)), 6)}

    out: dict = {}
    for g in GEOS:
        for kind in KINDS.values():
            if (g, kind, "size_1") not in acc:
                continue
            sizes = [share((g, kind, f"size_{k}")) for k in range(1, 10)]
            out.setdefault(g, {})[kind] = {
                "floor_area_band_shares": [s["share"] for s in sizes],
                "floor_area_n": sizes[0]["n"],
                "basement": share((g, kind, "basement")),
                "garage": share((g, kind, "garage")),
                "lot_ge_eighth_acre": share((g, kind, "lot_ge_eighth_acre")),
            }
    return {"geographies": out, "years_by_geography": {g: sorted(v) for g, v in years_seen.items()}}


def county_geography() -> dict[str, str]:
    """AHS geography per Pennsylvania county (2013 delineation): Philadelphia metro, other metro (Pittsburgh's included), not metro."""
    path = RAW / "parta_cbsa_2013" / "cbsa-est2015-alldata.csv"
    cbsa_of, metro = {}, set()
    with path.open(encoding="latin-1") as f:
        for r in csv.DictReader(f):
            if r["LSAD"] == "Metropolitan Statistical Area":
                metro.add(r["CBSA"])
            st = r["STCOU"]
            if st.startswith("42") and len(st) == 5 and r["LSAD"] == "County or equivalent":
                cbsa_of[st] = r["CBSA"]
    import polars as pl

    # Every Pennsylvania county (ACS); a county in no core-based area is not metro.
    counties = sorted(pl.read_parquet(ROOT / "data/processed/acs5_housing.parquet", columns=["geoid"])
                      .filter(pl.col("geoid").str.starts_with("42") & (pl.col("geoid").str.len_chars() == 5))["geoid"].to_list())
    out = {}
    for c in counties:
        cb = cbsa_of.get(c, "")
        out[c] = "phl" if cb == "37980" else "div_metro" if cb in metro else "div_nonmetro"
    return out


def fetch_labels() -> dict:
    """The AHS 2023 value labels package under source parta_ahs_puf, through the source guard (terms basis, robots,
    AI-agent rule; a refusal is final) and the release archive; its SHA-256 must be the one the codes were read from."""
    from pipeline import bandwidth, http

    dest = RAW / "parta_ahs_puf" / "ahs2023_value_labels.zip"
    with bandwidth.source("parta_ahs_puf"):
        rec = http.download(LABELS_URL, dest, timeout_s=300)
    if rec["sha256"] != LABELS_SHA256:
        raise ValueError(f"AHS value labels changed: {rec['sha256']} is not {LABELS_SHA256}; re-read the codes")
    return rec


def main() -> None:
    import sys

    if "--fetch-labels" in sys.argv[1:]:
        rec = fetch_labels()
        print(f"parta_ahs_puf: {LABELS_URL} {rec['bytes']:,} bytes sha256 {rec['sha256'][:12]}")
        return
    s = summarise()
    doc = {
        "what": "Occupied one-family homes in the Middle Atlantic division (New York, New Jersey, Pennsylvania), detached and attached, by AHS geography: floor-area band shares and basement, garage and lot-size shares (weighted, pooled over five national public use files; replicate standard errors). Shares only; no record is stored.",
        "decision": "D-440",
        "experiment": "E-199",
        "source": "American Housing Survey national public use files 2015, 2017, 2019, 2021 and 2023 (flat CSV), U.S. Census Bureau and HUD; public domain (pipeline/sources.yaml parta_ahs_puf)",
        "codes_from": {"url": LABELS_URL, "sha256": LABELS_SHA256, "read": "2026-11-26, through pipeline/source_access.py; fetched under source parta_ahs_puf with --fetch-labels (release archive)",
                       "used": "BLD 02 one-family detached, 03 one-family attached; UNITSIZE 1-9 size bands; FOUNDTYPE 1-2 basement (3, 4, 8 no basement; mobile-home codes and not reported left out); GARAGE 1 yes, 2 no; LOTSIZE 1 under 1/8 acre, 2-7 1/8 acre or more; INTSTATUS 1 occupied; DIVISION 2 Middle Atlantic; OMB13CBSA 37980 Philadelphia, 35620 New York (left out of other metro), 99998 and every other metro code other metro, 99999 not metro; no 38300 Pittsburgh row in the five files"},
        "floor_area_bands_sqft": SIZE_BANDS,
        "floor_area_note": "AHS UNITSIZE is the home's floor area as reported by the respondent; the top band (4,000 sq ft or more) is closed at 6,000 sq ft for interpolation, which no ADU size limit reaches.",
        "county_geography_pa": county_geography(),
        **s,
    }
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
