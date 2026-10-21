"""ADU base mismatch diagnosis (D-252; docs/P2-CONTRACTS.md bug fix candidate). DIAGNOSIS ONLY: changes no model code,
production output, golden or experiment result; writes only --out.

What:   The ADU calibration measures California's level per single-family detached home (ACS B25024) but every county
        applies it per eligible lot with room (lotsWithRoom = eligible lots x room share / California's room share,
        model/src/benchmarks.ts). Two code fixes are possible; this sizes both from the production runs' eligible-lot
        blocks (p50 values):
          (1) calibrate on lots with room (the base the counties use): every result x S_CA, where S_CA = sum of detached
              homes / sum of lots with room over California's tuning counties;
          (2) apply on detached homes (the base the calibration uses): each county x detached / lots with room; a
              state total x sum detached / sum lots with room.
        Weights are homes only: the calibration also weights by the share that pencils and the home-value factor, which
        the run files do not carry per county, so the sizes are approximate.
Data:   development data only: masked states refused; counties in any locked family dropped before any value is used;
        California's ADU hold-out counties (D-051) left out of the calibration set; no California ADU permit row read
        (D-082).
Runs:   node cli/run.ts --state <fips> --sensitivity skip --allow-rail-only-tod (the TOD table does not enter eligible lots).
Usage:  uv run --frozen python tools/p2_adu_base_diagnose.py --runs <dir with run_<fips>.json> --out validation/p2_adu_base/diagnosis.json
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MASKED = {s["fips"] for s in json.loads((ROOT / "validation/no_inspection.json").read_text())["states"]}
LOCK = json.loads((ROOT / "validation/locked_test_set.json").read_text())
LOCKED = {g for v in LOCK["locked"].values() for g in v if isinstance(g, str)}
HOLDOUT = set(LOCK["locked"].get("adu_uptake", []))  # county NAMES (cli/run.ts excludes them by name, D-051)


def rows(run_path: Path, calibration: bool = False) -> list[tuple[str, float, float]]:
    """(geoid, detached homes, lots with room) per county. Elsewhere: counties in any locked family dropped. The
    California calibration set: every county but the ADU hold-outs (by name, as cli/run.ts does); production also
    needs ADU permit rows for a county, which this tool does not read (D-082), so a county with none is included."""
    e = json.loads(run_path.read_text())["eligible_lots"]
    ref = e["reference_lot_room"]["adu_reference_california"]
    keep = (lambda c: c["name"].removesuffix(" County") not in HOLDOUT) if calibration else (lambda c: c["geoid"] not in LOCKED)
    return [(c["geoid"], c["acs_detached"], c["eligible_lots"]["p50"] * c["lot_room_share"]["p50"] / ref)
            for c in e["counties"] if keep(c) and c.get("acs_detached") and c.get("lot_room_share") and c.get("eligible_lots")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    runs = sorted(Path(a.runs).glob("run_*.json"))
    states = [p.stem.split("_")[1] for p in runs]
    if MASKED & set(states):
        raise SystemExit("masked state run given (D-157)")
    if "06" not in states:
        raise SystemExit("the California run is needed for the calibration set")
    ca = rows(Path(a.runs) / "run_06.json", calibration=True)
    s_ca = sum(r[1] for r in ca) / sum(r[2] for r in ca)
    by_state, ratios = {}, []
    run_ids = {}
    for p, s in zip(runs, states):
        run_ids[s] = json.loads(p.read_text())["run_id"]
        rr = rows(p)
        by_state[s] = round(sum(r[1] for r in rr) / sum(r[2] for r in rr), 3)
        ratios += [r[1] / r[2] for r in rr]
    q = sorted(ratios)
    out = {
        "decision": "D-252", "what": __doc__.split("Data:")[0].strip(),
        "states": states, "run_ids": run_ids, "california_calibration_counties": len(ca),
        "fix1_calibrate_on_lots_with_room": {"factor_on_every_result": round(s_ca, 3),
            "reading": "S_CA > 1: California's tuning counties have fewer lots with room than detached homes, so today's level is too low for the base it is applied to; every ADU result is understated by about this factor"},
        "fix2_apply_on_detached_homes": {"state_total_factor": by_state,
            "county_factor": {"n": len(q), "p10": round(q[len(q) // 10], 3), "p50": round(statistics.median(q), 3), "p90": round(q[9 * len(q) // 10], 3)},
            "reading": "above 1 where large, older or denser counties have less room than detached homes (state totals understated); the median county is slightly below 1"},
        "caveat": "homes-only weights (the calibration also weights by the share that pencils and the value factor, which leans toward dense coastal counties with less room, so S_CA is likely larger, not smaller); ratios of p50 eligible lots and room shares, not the p50 of their product; California counties with no ADU permit rows are included",
    }
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
