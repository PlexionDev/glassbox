"""The funnel's bill runs (D-424): outputs/funnel_geo/runs/<bill>/ from the lever grid's official runs.

What:   pipeline/funnel_geo.py reads outputs/funnel_geo/runs/<bill>/ (run_42.json, its ledger dump and the
        eligible-lot dump eligibility_42.json). These are the lever grid's official runs of the three bills, made with
        --ledger-dump and GLASSBOX_ELIGIBILITY_DUMP (app/scripts/lever-grid.ts --ledger --eligibility), so they are
        copied from outputs/levers/official_<bill>/ instead of being run a second time. Refuses when a source is missing,
        and checks that each copied run file carries its grid key.
Why:    D-406 made these folders by hand; the freeze regeneration (pipeline/freeze_regenerate.py) needs a step that remakes
        them from the runs it has just made.
Usage:  uv run --frozen python -m pipeline.funnel_runs
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEVERS = ROOT / "outputs/levers"
OUT = ROOT / "outputs/funnel_geo/runs"
BILLS = {"hb2185": "official_hb2185", "hb2186": "official_hb2186", "sb1346": "official_sb1346"}
WITH_ELIGIBILITY = set(BILLS)


def main() -> int:
    for bill, grid_id in BILLS.items():
        src = LEVERS / grid_id
        need = ["run_42.json", "ledger"] + (["eligibility_42.json"] if bill in WITH_ELIGIBILITY else [])
        missing = [n for n in need if not (src / n).exists()]
        if missing:
            raise SystemExit(f"funnel_runs: {src.relative_to(ROOT)} lacks {', '.join(missing)} (make the grid with --ledger --eligibility)")
        key = (json.loads((src / "run_42.json").read_text()).get("lever_settings") or {}).get("grid_key")
        if key != grid_id:
            raise SystemExit(f"funnel_runs: {src.relative_to(ROOT)}/run_42.json carries grid key {key!r}, not {grid_id}")
        dst = OUT / bill
        shutil.rmtree(dst, ignore_errors=True)
        dst.mkdir(parents=True)
        for n in need:
            (shutil.copytree if (src / n).is_dir() else shutil.copy2)(src / n, dst / n)
        print(f"funnel_runs: {dst.relative_to(ROOT)} from {src.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
