"""New manufactured-home shipments to each state, for the manufactured-housing lever (P1 lever 5; E-087, D-123).

What:   Annual shipments of new HUD-code manufactured homes to each state, 2021-2025 (full years), and their mean,
        from the Census Bureau's Manufactured Housing Survey table "Annual Totals of Shipments to States" (data from
        the Institute for Building Technology & Safety, published by the Census Bureau; a US government work, public
        domain). Writes validation/manufactured_shipments.json (state totals only).
Why:    Building permits (Census BPS) do not cover manufactured homes, so the lever's chassis channel needs its own
        base: the homes shipped to the state each year. The lever holds that base flat at the 2021-2025 mean and
        splits it among counties by each county's share of the state's mobile homes (ACS B25024).
Method: Reads the table's state rows (the sheet's first column holds state names; the second row of year labels gives
        the columns). "Destination Pending" and the total row are dropped. 2026 is year-to-date and is not used.
Usage:  uv run python -m pipeline.mh_shipments [--xlsx PATH]   (without --xlsx the table is downloaded from census.gov)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from datetime import date
from io import BytesIO
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/manufactured_shipments.json"
URL = "https://www2.census.gov/programs-surveys/mhs/tables/time-series/annual_shipmentstostates.xlsx"
YEARS = [2021, 2022, 2023, 2024, 2025]
FIPS = {
    "Alabama": "01", "Alaska": "02", "Arizona": "04", "Arkansas": "05", "California": "06", "Colorado": "08",
    "Connecticut": "09", "Delaware": "10", "District of Columbia": "11", "Florida": "12", "Georgia": "13",
    "Hawaii": "15", "Idaho": "16", "Illinois": "17", "Indiana": "18", "Iowa": "19", "Kansas": "20", "Kentucky": "21",
    "Louisiana": "22", "Maine": "23", "Maryland": "24", "Massachusetts": "25", "Michigan": "26", "Minnesota": "27",
    "Mississippi": "28", "Missouri": "29", "Montana": "30", "Nebraska": "31", "Nevada": "32", "New Hampshire": "33",
    "New Jersey": "34", "New Mexico": "35", "New York": "36", "North Carolina": "37", "North Dakota": "38",
    "Ohio": "39", "Oklahoma": "40", "Oregon": "41", "Pennsylvania": "42", "Rhode Island": "44",
    "South Carolina": "45", "South Dakota": "46", "Tennessee": "47", "Texas": "48", "Utah": "49", "Vermont": "50",
    "Virginia": "51", "Washington": "53", "West Virginia": "54", "Wisconsin": "55", "Wyoming": "56",
}


def parse(raw: bytes, years: list[int] = YEARS) -> dict[str, dict]:
    """State FIPS -> {name, shipments {year: n}, mean}. Raises if the layout changed, a state other than DC is missing,
    or a cell holds text other than a blank or a dash. `years` defaults to 2021-2025 (the mean is over those years;
    other years, read by pipeline/mh_placements.py for E-088, carry no mean)."""
    ws = openpyxl.load_workbook(BytesIO(raw), data_only=True, read_only=True).worksheets[0]
    header: list | None = None
    out: dict[str, dict] = {}
    for row in ws.iter_rows(values_only=True):
        cells = list(row)
        first = str(cells[0]).strip() if cells and cells[0] is not None else ""
        if first == "State":
            header = [str(c).strip() if c is not None else "" for c in cells]
            continue
        if header is None or first not in FIPS:
            continue
        values = {}
        for y in years:
            col = header.index(str(y))
            v = cells[col]
            if v is None or (isinstance(v, str) and v.strip() in ("", "-")):
                v = 0  # a blank or dash cell: no shipments that year
            elif not isinstance(v, (int, float)):
                raise SystemExit(f"{first} {y}: unexpected cell {v!r} (a suppression mark would bias the mean)")
            values[str(y)] = int(v)
        out[FIPS[first]] = {"name": first, "shipments": values,
                            **({"mean_2021_2025": round(sum(values.values()) / len(YEARS), 1)} if years == YEARS else {})}
    missing = sorted(set(FIPS) - {"District of Columbia"} - {s["name"] for s in out.values()})
    if header is None or missing:
        raise SystemExit(f"unexpected table layout: header found {header is not None}, missing states {missing}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--xlsx", help="a saved copy of the table (default: download from census.gov)")
    a = ap.parse_args()
    if a.xlsx:
        raw = Path(a.xlsx).read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=60) as r:  # noqa: S310 (fixed https URL)
            raw = r.read()
    states = parse(raw)
    doc = {
        "what": "New manufactured-home shipments to each state, 2021-2025, and their mean (P1 lever 5, E-087)",
        "source": "U.S. Census Bureau, Manufactured Housing Survey, 'Annual Totals of Shipments to States: 1994 - 2026' "
                  "(source line: Institute for Building Technology & Safety); US government work, public domain",
        "url": URL,
        "sha256_xlsx": hashlib.sha256(raw).hexdigest(),
        "retrieved": date.today().isoformat(),
        "years": YEARS,
        "note": "2026 is year-to-date in the source and is not used. Building permits (Census BPS) do not count "
                "manufactured homes.",
        "states": dict(sorted(states.items())),
    }
    OUT.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(states)} states")


if __name__ == "__main__":
    main()
