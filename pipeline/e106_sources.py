"""D-283 (Paul, 2026-10-24): one re-acquisition attempt of E-106's out-of-state place inputs, through the source guard.

What:   cli/adu-transfer.ts reads place-level ADU files from GLASSBOX_ADU_TRANSFER_DIR (Oregon DLCD HB 4006
        permitted-and-produced reports for cities of 10,000+; New Hampshire town annual reports), collected by hand in
        2026-10 and never committed while their terms were reviewed. Their URLs were not recorded. This module makes one
        attempt per documented source: each site's terms page first, then the official page that publishes the
        data, through pipeline.http (project User-Agent, robots and terms guard, release archive). Records URLs, status
        and SHA-256 in validation/experiments/e106/input_sources.json; extracted text goes to outputs/e106_inputs/.
        No retry at another host, no third-party mirror, no outcome read.
Usage:  uv run --frozen python -m pipeline.e106_sources
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from pipeline import bandwidth, source_access
from pipeline import donor_exclusion_sources as D

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/experiments/e106/input_sources.json"
SOURCES = {
    "oregon_dlcd_hb4006": {
        "hosts": ["www.oregon.gov"],
        "terms": ["https://www.oregon.gov/pages/terms-and-conditions.aspx"],
        "docs": {"DLCD housing production reporting (HB 4006 / HB 2001 permitted and produced units)": "https://www.oregon.gov/lcd/housing/pages/reporting.aspx"},
    },
}
NOT_ATTEMPTED = {
    "new_hampshire_town_reports": "the documented source is each town's annual report (dozens of municipal sites); the towns and URLs used in 2026-10 were not recorded, and no statewide official dataset of ADU permits by town exists (the state's land-use survey counts ordinances, not permits), so there is no single source to attempt",
}


def main() -> int:
    D.TEXT = ROOT / "outputs/e106_inputs"
    D.TEXT.mkdir(parents=True, exist_ok=True)
    rec = {"decision": "D-283", "fetched_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "sources": {}, "not_attempted": NOT_ATTEMPTED}
    with bandwidth.source("e106_sources"):
        for name, c in SOURCES.items():
            r: dict = {"terms_attempts": [], "docs": {}}
            try:
                source_access.register_gated(c["hosts"], f"{name}: official page publishing E-106 inputs (D-283; terms page read first; robots checked by the guard)")
                D._city(c, r, name)
            except source_access.AccessRefused as e:
                r["refused"] = str(e)
            except Exception as e:  # noqa: BLE001
                r["error"] = f"{type(e).__name__}: {e}"
            rec["sources"][name] = r
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps({k: {kk: (vv if kk != "docs" else {l: d.get("status", d.get("refused")) for l, d in vv.items()}) for kk, vv in v.items()} for k, v in rec["sources"].items()}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
