"""Builder economics rebuild R2 and R3: the approved downloads (docs/BUILDER-ECONOMICS-R1.md section 3.3; D-293, D-295).

What:   The sources marked `builder_econ_only` in pipeline/sources.yaml, for the rebuilt layer's development origins (PA
        2025, Minneapolis 2018, Austin 2022) and its builder-type parameters. Every request goes through
        pipeline.http.download: the terms and robots guard (pipeline/source_access.py, AI-agent rule and Crawl-delay
        included), bandwidth protection and the release archive with SHA-256. No email address is sent in any header.
        A refused or missing file stops that file and is reported; nothing is substituted.
Not here: HUD LIHTC (download item 11): the eGIS host's robots.txt answered HTTP 403 on 2026-10-26, so the guard refuses
        it; the layer reads the extract E-116 archived through the guard (pipeline/builder_econ_inputs.py, SHA-256
        checked against validation/lihtc_expansion.json).
Run:    uv run --frozen python -m pipeline.builder_econ_fetch [--only SOURCE_ID]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline import bandwidth, http
from pipeline.source_access import AccessRefused

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
ACS = "https://www2.census.gov/programs-surveys/acs/summary_file/"
PUMS = "https://www2.census.gov/programs-surveys/acs/data/pums/"
ECN = "https://www2.census.gov/programs-surveys/economic-census/data/"
NES = "https://www2.census.gov/programs-surveys/nonemployer-statistics/datasets/"
RHFS = "https://www2.census.gov/programs-surveys/rhfs/data/public-use-files/"
HMDA = "https://ffiec.cfpb.gov/v2/data-browser-api/view/csv"
MN17 = f"{ACS}2017/data/5_year_seq_by_state/Minnesota/All_Geographies_Not_Tracts_Block_Groups/"


def planned() -> list[tuple[str, str, str]]:
    """(source id, url, file name) for every file."""
    out = [("builder_econ_acs", f"{ACS}2024/table-based-SF/data/5YRData/acsdt5y2024-{t}.dat", f"acsdt5y2024-{t}.dat") for t in ("b25111", "b25127")]
    out += [("builder_econ_acs", f"{ACS}2021/table-based-SF/data/5YRData/acsdt5y2021-{t}.dat", f"acsdt5y2021-{t}.dat") for t in ("b25111", "b25107", "b25127")]
    out.append(("builder_econ_acs", f"{ACS}2021/table-based-SF/documentation/ACS20215YR_Table_Shells.txt", "ACS20215YR_Table_Shells.txt"))
    out.append(("builder_econ_acs", f"{ACS}2017/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt", "2017_ACS_5yr_Seq_Table_Number_Lookup.txt"))
    out += [("builder_econ_acs", f"{MN17}{f}", f) for f in ("g20175mn.csv", "20175mn0109000.zip", "20175mn0112000.zip")]
    out += [("builder_econ_pums", f"{PUMS}2017/5-Year/csv_hmn.zip", "2017_csv_hmn.zip"),
            ("builder_econ_pums", f"{PUMS}2021/5-Year/csv_htx.zip", "2021_csv_htx.zip"),
            ("builder_econ_pums", "https://www2.census.gov/geo/docs/maps-data/data/rel/2010_Census_Tract_to_2010_PUMA.txt", "2010_Census_Tract_to_2010_PUMA.txt")]
    out += [("census_econ_census_construction", f"{ECN}{y}/sector23/EC{y % 100}23BASIC.zip", f"EC{y % 100}23BASIC.zip") for y in (2017, 2022)]
    out += [("census_nonemployer_county", f"{NES}{y}/historical-datasets/nonemp{y % 100:02d}co.zip", f"nonemp{y % 100:02d}co.zip") for y in (2016, 2020, 2022)]
    out += [("census_rhfs_puf", f"{RHFS}{p}", p.replace("/", "_")) for p in
            ("2015/rhfspuf2015final_10162026.csv", "2015/2015-RHFS-Codebook-Version-3-1.pdf", "2021/rhfspuf2021_v1_1.csv", "2021/Codebook-Version-1.pdf")]
    out += [("cfpb_hmda_public", f"{HMDA}?states=PA&years={y}&total_units=2,3,4&loan_purposes=1", f"hmda_pa_{y}_2_4_purchase.csv") for y in range(2018, 2025)]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    a = ap.parse_args()
    refused = []
    for sid, url, name in planned():
        if a.only and sid != a.only:
            continue
        try:
            with bandwidth.source(sid):
                rec = http.download(url, RAW / sid / name, timeout_s=900)
            print(f"{sid}: {name} {rec['bytes']:,} bytes sha256 {rec['sha256'][:12]}", flush=True)
        except (AccessRefused, RuntimeError, OSError) as e:
            refused.append((sid, name, str(e)))
            print(f"{sid}: {name} NOT FETCHED: {e}", flush=True)
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
