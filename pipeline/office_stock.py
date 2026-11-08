"""Office aggregates behind the office-conversion lever (P1 lever 7; E-091, E-092, D-128): the removal record.

What:   Writes validation/office_stock.json, which now records only what was removed. It makes no request.
Why:    The lever once read two sets of office aggregates, and both are removed because their terms never cleared:
          - the Allegheny County office parcel counts read from WPRDC (E-091, D-127), removed by D-334: WPRDC's data-use
            agreement is a click-through with an indemnity (D-299); they were a scale check only;
          - the Center City Philadelphia office floor area and sale prices per sq ft, aggregate SQL on the City of
            Philadelphia's OPA property table through phl.carto.com (E-092), removed by D-342 (2026-11-07): the City of
            Philadelphia License incorporates the City's Terms of Use, which prohibit commercial use and republication
            without the City's prior written permission (docs/TERMS-HUNT-2026-11.md section 3). They set
            oc_stock_base_gsf_philadelphia and oc_acq_psf_philadelphia, so the Center City Philadelphia market is no
            longer estimated (cli/run.ts OC_WITHDRAWN) and Pittsburgh's acquisition range no longer borrows its lower end
            from Philadelphia's sales.
        The query code is removed too, so no request to either host can be made from here. County office inventories
        are commercial data (not used).
Usage:  uv run python -m pipeline.office_stock
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/office_stock.json"

DOC = {
    "what": "Office aggregates behind the office-conversion lever (E-091, E-092): removal record only; no aggregate is kept",
    "removed_d334": "The Allegheny County office parcel counts (downtown Pittsburgh wards 1 and 2 and county-wide, E-091) read "
                    "through WPRDC are removed (D-334, Paul 2026-11-07): WPRDC's data-use agreement is a click-through with an "
                    "indemnity (D-299), so its terms never cleared. They were a scale check only; no lever value was computed from them.",
    "removed_d342": "The Center City Philadelphia office aggregates (E-092: floor area of office buildings over 20,000 sq ft in ZIP "
                    "19102, 19103, 19106 and 19107, and sale prices per sq ft since 2022), read by aggregate SQL from the City of "
                    "Philadelphia's OPA property table through phl.carto.com, are removed (D-342, 2026-11-07): the City of Philadelphia "
                    "License incorporates the City's Terms of Use, which prohibit commercial use without the City's prior written "
                    "permission, so they fail the contest rule (docs/TERMS-HUNT-2026-11.md section 3). They set "
                    "oc_stock_base_gsf_philadelphia and oc_acq_psf_philadelphia; the Center City Philadelphia market is no longer "
                    "estimated, and Pittsburgh's acquisition range no longer takes its lower end from Philadelphia's sales.",
    "markets_estimated": ["downtown Pittsburgh"],
}


def main() -> None:
    OUT.write_text(json.dumps(DOC, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
