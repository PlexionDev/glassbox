"""Knowledge base D, place data (D-291): the few new files, fetched once through pipeline.http.

What:   The sources marked `kb_only` in pipeline/sources.yaml: further ACS 2020-2024 5-year tables and the table shells
        (census_acs5_kb), Vintage 2025 sub-county population estimates (census_popest_subcounty) and the TIGER/Line
        2024 district files (census_tiger_sld_2024), for one state. Every request goes through pipeline.http.open_url:
        the terms and robots guard (pipeline/source_access.py, AI-agent rule included), bandwidth protection and the
        release archive. A refused or missing file stops the run; nothing is substituted.
Run:    uv run --frozen python -m pipeline.kb_place_data_fetch [--state 42]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pipeline import bandwidth, http

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
ACS = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/"
NEW_ACS_TABLES = ("b01003", "b01002", "b11001", "b25010", "b19001", "b19025", "b25119", "b25070", "b25071", "b25088",
                  "b25091")


def planned(st: str) -> list[tuple[str, str, str]]:
    """(source id, url, file name) for every new file."""
    out = [("census_acs5_kb", f"{ACS}data/5YRData/acsdt5y2024-{t}.dat", f"acsdt5y2024-{t}.dat") for t in NEW_ACS_TABLES]
    out.append(("census_acs5_kb", f"{ACS}documentation/ACS20245YR_Table_Shells.txt", "ACS20245YR_Table_Shells.txt"))
    out.append(("census_popest_subcounty",
                f"https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/cities/totals/sub-est2025_{st}.csv",
                f"sub-est2025_{st}.csv"))
    for ch in ("sldu", "sldl"):
        out.append(("census_tiger_sld_2024", f"https://www2.census.gov/geo/tiger/TIGER2024/{ch.upper()}/tl_2024_{st}_{ch}.zip",
                    f"tl_2024_{st}_{ch}.zip"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="42")
    a = ap.parse_args()
    for sid, url, name in planned(a.state):
        with bandwidth.source(sid):
            rec = http.download(url, RAW / sid / name, timeout_s=600)
        print(f"{sid}: {name} {rec['bytes']:,} bytes sha256 {rec['sha256'][:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
