"""Builder-type split of single-family starts (D-240; Paul, 2026-10-20).

What:   Reads Census's "New Privately-Owned Housing Units Started, by Intent and Design" (Survey of Construction, annual
        sheets by region; data/frozen/census_soc/starts_quarterly_cust.xlsx, fetched through the source guard, SHA-256 in
        data/frozen/manifest.json) and writes validation/turbo/builder_split.json: for each region and year, single-family
        starts built for sale (for-sale builders), contractor-built and owner-built (owner-commissioned homes), and the
        remainder, built for rent (rental investors), with their shares.
Note:   One vintage: Census's current file, revised as published; earlier vintages of the table are not kept by Census on
        this page, so as-published vintages are not available here.
Usage:  uv run python tools/turbo_builder_split.py
"""

from __future__ import annotations

import hashlib
import json
import warnings
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/frozen/census_soc/starts_quarterly_cust.xlsx"
OUT = ROOT / "validation/turbo/builder_split.json"
REGIONS = {"US Annual": "US", "NE Annual": "Northeast", "MW Annual": "Midwest", "SO Annual": "South", "WE Annual": "West"}


def num(x):
    return float(x) if isinstance(x, (int, float)) else None


def build() -> dict:
    warnings.simplefilter("ignore")
    wb = openpyxl.load_workbook(SRC, read_only=True)
    out, dropped, clamped = {}, {}, {}
    for sheet, region in REGIONS.items():
        rows = {}
        allrows = list(wb[sheet].iter_rows(values_only=True))
        head = next((r for r in allrows if r and r[1] == "Total" and r[2] == "Built for sale"), None)
        if not head or head[4] != "Contractor built" or head[5] != "Owner built":
            raise SystemExit(f"{sheet}: unexpected column headers {head and head[:6]}: Census changed the table layout")
        for r in allrows:
            if not isinstance(r[0], int):
                continue
            total, sale, contractor, owner = num(r[1]), num(r[2]), num(r[4]), num(r[5])
            if None in (total, sale, contractor, owner) or not total:
                dropped.setdefault(region, []).append(r[0])
                continue
            raw = total - sale - contractor - owner
            if raw < 0:
                clamped.setdefault(region, []).append(r[0])
            rent = max(0.0, raw)
            rows[str(r[0])] = {"sf_starts_thousands": total, "built_for_sale": sale, "contractor_built": contractor, "owner_built": owner,
                               "built_for_rent_residual": round(rent, 1),
                               "share_for_sale_builder": round(sale / total, 4), "share_owner_commissioned": round((contractor + owner) / total, 4),
                               "share_rental_investor": round(rent / total, 4)}
        out[region] = rows
    return {"years_without_all_four_figures": dropped, "years_with_a_negative_residual_set_to_zero": clamped,
            "residual_uncertainty": "inputs are rounded to thousands, so the built-for-rent residual carries about ±2 thousand units of rounding error",
            "last_year": {r: max(v) for r, v in out.items() if v},"decision": "D-240", "source": "U.S. Census Bureau and HUD, Survey of Construction: New Privately-Owned Housing Units Started, by Intent and Design (annual, by region)",
            "url": "https://www.census.gov/construction/nrc/xls/starts_quarterly_cust.xlsx", "file": str(SRC.relative_to(ROOT)),
            "file_sha256": hashlib.sha256(SRC.read_bytes()).hexdigest(),
            "definitions": "built for sale = for-sale builders; contractor-built + owner-built = owner-commissioned homes on the owner's land; built for rent = single-family total minus the three published intents (rounding means detail may not add)",
            "vintage": "Census's current file as fetched on 2026-10-20 (U.S. local date), revised as published; Census replaces this file at each release and keeps no earlier vintage on its page", "regions": out}


def main() -> int:
    OUT.write_text(json.dumps(build(), indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
