"""Downtown rents of recently built apartments, for the office-conversion lever (P1 lever 7; E-092, D-128).

What:   Median gross rent of renter homes in buildings built 2010-2019 and 2020 or later (ACS 2020-2024 5-year, table
        B25111 "Median Gross Rent by Year Structure Built") for the census tracts of downtown Pittsburgh and Center
        City Philadelphia, from the Census Bureau's keyless table-based summary file (public domain). Writes
        validation/downtown_rents.json (tract medians and the spread across tracts).
Why:    Converted downtown homes rent like new downtown apartments, not like the citywide average (Paul, 2026-10-17).
        Commercial rent surveys are not used.
Method: Reads the national B25111 file, keeps the listed tracts, drops suppressed cells (negative annotation codes).
        Gross rent includes utilities paid by the tenant. Converted buildings keep their original year built in the
        ACS, so the new-vintage medians describe new construction, not conversions.
Usage:  uv run python -m pipeline.downtown_rents [--dat PATH]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import urllib.request
from datetime import date
from pathlib import Path

from pipeline.http import user_agent

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/downtown_rents.json"
URL = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-b25111.dat"
TRACTS = {
    "pittsburgh": {"label": "Downtown Pittsburgh: Allegheny County tracts 201 (Golden Triangle) and 203 (adjacent, east)",
                   "geoids": ["42003020100", "42003020300"]},
    "philadelphia": {"label": "Center City Philadelphia: Philadelphia County tracts 1 to 12",
                     "geoids": ["42101000101", "42101000102", "42101000200", "42101000300", "42101000401", "42101000402", "42101000500",
                                "42101000600", "42101000700", "42101000801", "42101000802", "42101000901", "42101000902", "42101001001",
                                "42101001002", "42101001101", "42101001102", "42101001201", "42101001202"]},
}
COLS = {"all": "B25111_E001", "built_2020_later": "B25111_E002", "built_2010_2019": "B25111_E003"}


def parse(raw: bytes) -> dict[str, dict[str, int | None]]:
    """Tract GEOID (11 digits) -> medians by vintage (None where suppressed), for the listed tracts only."""
    lines = raw.decode("utf-8").splitlines()
    header = lines[0].split("|")
    idx = {k: header.index(c) for k, c in COLS.items()}
    want = {g for m in TRACTS.values() for g in m["geoids"]}
    out: dict[str, dict[str, int | None]] = {}
    for line in lines[1:]:
        cells = line.split("|")
        geo = cells[0].replace("1400000US", "")
        if geo not in want:
            continue
        out[geo] = {k: (int(cells[i]) if int(cells[i]) > 0 else None) for k, i in idx.items()}
    return out


def summarise(tracts: dict[str, dict[str, int | None]]) -> dict:
    out = {}
    for key, m in TRACTS.items():
        new = sorted(v for g in m["geoids"] if g in tracts for k in ("built_2010_2019", "built_2020_later") if (v := tracts[g][k]))
        q = statistics.quantiles(new, n=10, method="inclusive") if len(new) >= 4 else None
        out[key] = {"label": m["label"], "tracts": {g: tracts.get(g) for g in m["geoids"]},
                    "new_vintage_medians": new, "n": len(new), "min": min(new) if new else None, "max": max(new) if new else None,
                    "median": statistics.median(new) if new else None,
                    "p10": round(q[0]) if q else None, "p90": round(q[-1]) if q else None}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dat", help="a saved copy of the B25111 file (default: download from census.gov)")
    a = ap.parse_args()
    if a.dat:
        raw = Path(a.dat).read_bytes()
    else:
        req = urllib.request.Request(URL, headers={"User-Agent": user_agent()})
        with urllib.request.urlopen(req, timeout=300) as r:  # noqa: S310 (fixed https URL)
            raw = r.read()
    doc = {
        "what": "Median gross rent by year structure built (ACS 2020-2024 5-year, B25111), downtown Pittsburgh and Center City Philadelphia tracts (E-092)",
        "source": "U.S. Census Bureau, American Community Survey 5-year table-based summary file; public domain",
        "url": URL, "sha256": hashlib.sha256(raw).hexdigest(), "retrieved": date.today().isoformat(),
        "note": "Monthly gross rent (contract rent plus tenant-paid utilities), 2024 dollars at the latest. Medians of renter homes in buildings built 2010-2019 and 2020 or later; "
                "suppressed cells dropped. Spread across tract-vintage medians feeds oc_rent_month_<market>.",
        "markets": summarise(parse(raw)),
    }
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    for k, m in doc["markets"].items():
        print(k, m["n"], m["min"], m["p10"], m["median"], m["p90"], m["max"])


if __name__ == "__main__":
    main()
