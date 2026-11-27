"""Part A downloads (registration §7, approved D-297; D-319): the sources marked `parta_only` in pipeline/sources.yaml.

What:   Every file goes through pipeline.http.download: the terms and robots guard (pipeline/source_access.py: terms
        basis, robots, AI-agent rule, Crawl-delay), bandwidth protection and the release archive with SHA-256; the
        project User-Agent only, no email address in any header. A refused or failed file is reported and skipped;
        nothing is substituted and no refusal is worked around (an ArcGIS Online robots 403 among them).
Not here: count and statistics queries (pipeline/parta/counts.py), the NFHL flood query (pipeline/parta/flood.py),
        and the sources that stayed out (validation/parta/terms_review.json).
Run:    uv run --frozen python -m pipeline.parta.fetch [--only SOURCE_ID]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline import bandwidth, http
from pipeline.source_access import AccessRefused

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
ACS = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/"
STF3A = "https://www2.census.gov/census_1990/"
AHS = "https://www2.census.gov/programs-surveys/ahs/"
AHS_FILES = {2015: "AHS%202015%20National%20PUF%20v3.1%20Flat%20CSV.zip", 2017: "AHS%202017%20National%20PUF%20v3.1%20Flat%20CSV.zip",
             2019: "AHS%202019%20National%20PUF%20v1.1%20Flat%20CSV.zip", 2021: "AHS%202021%20National%20PUF%20v1.0%20Flat%20CSV.zip",
             2023: "AHS%202023%20National%20PUF%20v1.0%20Flat%20CSV.zip"}
# STF3A segments: 00 geography (with area and urbanized area), 27 H001 and H005, 29 H023 to H025 (tables.dbf).
STF3A_DISCS = ("CD90_3A_48", "CD90_3A_49", "CD90_3A_50")
STF3A_FILES = ("stf3stru.dbf", "tables.dbf", "readme", "stf300pa.dbf", "stf327pa.dbf", "stf329pa.dbf")


def planned() -> list[tuple[str, str, Path]]:
    out = [("parta_acs_tables", f"{ACS}acsdt5y2024-{t}.dat", RAW / "parta_acs_tables" / f"acsdt5y2024-{t}.dat")
           for t in ("b25024", "b25127", "b25034", "b25001", "b01003")]
    out += [("parta_census_1990_stf3a", f"{STF3A}{d}/{f}", RAW / "parta_census_1990_stf3a" / d / f) for d in STF3A_DISCS for f in STF3A_FILES]
    out.append(("parta_census_1990_ua", "https://www2.census.gov/geo/tiger/PREVGENZ/ua/ua99_d90_shp.zip", RAW / "parta_census_1990_ua" / "ua99_d90_shp.zip"))
    out += [("parta_ahs_puf", f"{AHS}{y}/{f}", RAW / "parta_ahs_puf" / f"ahs{y}_national_flat_csv.zip") for y, f in AHS_FILES.items()]
    # D-440: the 2023 value labels package, whose codes pipeline/adu_lot_stock.py reads (UNITSIZE, FOUNDTYPE, GARAGE, LOTSIZE)
    out.append(("parta_ahs_puf", f"{AHS}2023/AHS%202023%20Value%20Labels%20Package.zip", RAW / "parta_ahs_puf" / "ahs2023_value_labels.zip"))
    out.append(("parta_cbsa_2013", "https://www2.census.gov/programs-surveys/popest/datasets/2010-2015/metro/totals/cbsa-est2015-alldata.csv",
                RAW / "parta_cbsa_2013" / "cbsa-est2015-alldata.csv"))
    out.append(("parta_pa_farmland_easements", "https://www.pasda.psu.edu/download/weconservepa/FarmEasements202610.zip",
                RAW / "parta_pa_farmland_easements" / "FarmEasements202610.zip"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    a = ap.parse_args()
    bad = []
    for sid, url, dest in planned():
        if a.only and sid != a.only:
            continue
        try:
            with bandwidth.source(sid):
                rec = http.download(url, dest, timeout_s=900)
            print(f"{sid}: {dest.name} {rec['bytes']:,} bytes sha256 {rec['sha256'][:12]}", flush=True)
        except (AccessRefused, RuntimeError, OSError) as e:
            bad.append((sid, dest.name, str(e)))
            print(f"{sid}: {dest.name} NOT FETCHED: {e}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
